"""Lógica de negocio de SIGED: cambios de estado, admisión, SLA, pronóstico, reservas e indicadores."""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import prediccion
from .alertas import enviar_telegram
from .config import DEMO_TIME_FACTOR
from .estados import NOMBRES, SLA, validar_transicion
from .models import Alerta, Cama, EventoCama, Paciente, Reserva

ESTADOS_LIBERANDO = {"ALTA_MEDICA", "FACTURADA", "PACIENTE_SALIO", "LIMPIEZA", "ALISTAMIENTO"}


def _registrar(db: Session, cama: Cama, nuevo: str, usuario: str, rol: str, nota: str | None):
    db.add(EventoCama(cama_id=cama.id, estado_anterior=cama.estado, estado_nuevo=nuevo,
                      usuario=usuario, rol=rol, nota=nota))
    # Al salir de un estado, se cierran sus alertas abiertas
    for a in db.scalars(select(Alerta).where(Alerta.cama_id == cama.id, Alerta.resuelta.is_(None))):
        a.resuelta = datetime.now()
    cama.estado = nuevo
    cama.estado_desde = datetime.now()


def transicionar(db: Session, cama: Cama, nuevo: str, usuario: str, rol: str, nota: str | None = None) -> Cama:
    validar_transicion(cama.estado, nuevo, rol)
    if nuevo == "PACIENTE_SALIO" and cama.paciente:
        cama.paciente.egreso = datetime.now()
        cama.paciente_id = None
    if nuevo == "DISPONIBLE" and cama.reserva_id:
        reserva = db.get(Reserva, cama.reserva_id)
        if reserva and cama.estado == "RESERVADA":  # se libera la reserva: vuelve a pendiente
            reserva.estado, reserva.cama_id = "pendiente", None
        cama.reserva_id = None
    _registrar(db, cama, nuevo, usuario, rol, nota)
    db.commit()
    return cama


def admitir(db: Session, cama: Cama, datos: dict, usuario: str, rol: str) -> Paciente:
    from ml.datos_sinteticos import grupo_desde_cie10

    grupo = grupo_desde_cie10(datos["diagnostico_cie10"])
    p50, p80 = prediccion.predecir_total(datos["edad"], grupo, datos["severidad"],
                                         datos["tipo_ingreso"], datos["procedimiento_quirurgico"])
    total = db.scalar(select(Paciente.id).order_by(Paciente.id.desc())) or 0
    paciente = Paciente(codigo=f"P-{total + 1:04d}", grupo_diagnostico=grupo,
                        estancia_p50=p50, estancia_p80=p80, **datos)
    db.add(paciente)
    db.flush()
    validar_transicion(cama.estado, "OCUPADA", rol)
    if cama.reserva_id:
        reserva = db.get(Reserva, cama.reserva_id)
        if reserva:
            reserva.estado = "atendida"
        cama.reserva_id = None
    cama.paciente_id = paciente.id
    _registrar(db, cama, "OCUPADA", usuario, rol, f"Ingreso {paciente.codigo}")
    db.commit()
    return paciente


def registrar_evolucion(db: Session, paciente: Paciente, evolucion: str, fecha_medico: datetime | None):
    paciente.evolucion = evolucion
    paciente.fecha_egreso_medico = fecha_medico
    db.commit()
    return paciente


def info_prediccion(p: Paciente) -> dict:
    info = prediccion.fechas(p.ingreso, p.estancia_p50, p.estancia_p80, p.evolucion)
    info.update({"estancia_total_p50": p.estancia_p50, "estancia_total_p80": p.estancia_p80,
                 "evolucion": p.evolucion,
                 "fecha_egreso_medico": p.fecha_egreso_medico.isoformat(timespec="minutes")
                 if p.fecha_egreso_medico else None})
    return info


def minutos_en_estado(cama: Cama, ahora: datetime | None = None) -> float:
    ahora = ahora or datetime.now()
    return (ahora - cama.estado_desde).total_seconds() / 60 * DEMO_TIME_FACTOR


def revisar_sla(db: Session) -> list[Alerta]:
    """Crea una alerta por cada cama que superó el tiempo máximo de su estado."""
    nuevas = []
    for cama in db.scalars(select(Cama).where(Cama.estado.in_(list(SLA)))):
        regla = SLA[cama.estado]
        transcurrido = minutos_en_estado(cama)
        if transcurrido <= regla["minutos"]:
            continue
        ya = db.scalar(select(Alerta).where(Alerta.cama_id == cama.id, Alerta.estado == cama.estado,
                                            Alerta.resuelta.is_(None)))
        if ya:
            continue
        msg = (f"SIGED - Cama {cama.codigo}: lleva {int(transcurrido)} min en '{NOMBRES[cama.estado]}' "
               f"(máximo {regla['minutos']} min). Pendiente: {regla['tarea']}.")
        alerta = Alerta(cama_id=cama.id, estado=cama.estado, rol_responsable=regla["responsable"], mensaje=msg)
        db.add(alerta)
        nuevas.append(alerta)
        enviar_telegram(regla["responsable"], msg)
    db.commit()
    return nuevas


def pronostico(db: Session, horas: int) -> dict:
    """Camas esperadas libres en 'horas' frente a la demanda reservada en ese periodo."""
    ahora = datetime.now()
    limite = ahora + timedelta(hours=horas)
    camas = list(db.scalars(select(Cama)))
    disponibles_hoy = sum(1 for c in camas if c.estado == "DISPONIBLE")
    detalle, esperadas = [], 0.0
    for c in camas:
        if c.estado in ESTADOS_LIBERANDO:
            prob = 1.0
        elif c.estado in ("OCUPADA", "EGRESO_PROBABLE") and c.paciente:
            info = prediccion.fechas(c.paciente.ingreso, c.paciente.estancia_p50,
                                     c.paciente.estancia_p80, c.paciente.evolucion, ahora)
            prob = prediccion.prob_egreso_antes(info["restantes_p50"], info["restantes_p80"], horas)
            if c.paciente.fecha_egreso_medico and c.paciente.fecha_egreso_medico <= limite:
                prob = max(prob, 0.9)
        else:
            continue
        esperadas += prob
        if prob >= 0.5:
            detalle.append({"cama": c.codigo, "estado": c.estado, "probabilidad": round(prob, 2)})
    demanda = list(db.scalars(select(Reserva).where(Reserva.estado == "pendiente",
                                                    Reserva.fecha_requerida <= limite)))
    oferta = disponibles_hoy + esperadas
    return {
        "horas": horas,
        "disponibles_ahora": disponibles_hoy,
        "liberaciones_esperadas": round(esperadas, 1),
        "demanda_reservada": len(demanda),
        "demanda_por_tipo": {t: sum(1 for r in demanda if r.tipo == t) for t in ("cirugia", "uci", "remision")},
        "balance": round(oferta - len(demanda), 1),
        "camas_probables": sorted(detalle, key=lambda d: -d["probabilidad"]),
    }


def asignar_reserva(db: Session, reserva: Reserva, usuario: str, rol: str) -> Reserva:
    """Asigna la primera cama disponible y la deja en estado Reservada."""
    cama = db.scalar(select(Cama).where(Cama.estado == "DISPONIBLE").order_by(Cama.codigo))
    if not cama:
        raise ValueError("No hay camas disponibles. Revise el pronóstico de liberación.")
    validar_transicion(cama.estado, "RESERVADA", rol)
    cama.reserva_id = reserva.id
    reserva.cama_id = cama.id
    reserva.estado = "asignada"
    _registrar(db, cama, "RESERVADA", usuario, rol, f"Reserva {reserva.tipo} {reserva.referencia}")
    db.commit()
    return reserva


def indicadores(db: Session) -> dict:
    camas = list(db.scalars(select(Cama)))
    eventos = list(db.scalars(select(EventoCama).order_by(EventoCama.cama_id, EventoCama.fecha)))

    def promedio_horas(desde: str, hasta: str) -> float | None:
        tiempos, inicio = [], {}
        for e in eventos:
            if e.estado_nuevo == desde:
                inicio[e.cama_id] = e.fecha
            elif e.estado_nuevo == hasta and e.cama_id in inicio:
                tiempos.append((e.fecha - inicio.pop(e.cama_id)).total_seconds() / 3600)
        return round(sum(tiempos) / len(tiempos), 2) if tiempos else None

    ocupadas = sum(1 for c in camas if c.estado not in ("DISPONIBLE", "RESERVADA"))
    return {
        "total_camas": len(camas),
        "ocupacion_pct": round(100 * ocupadas / len(camas), 1) if camas else 0,
        "camas_por_estado": {e: sum(1 for c in camas if c.estado == e) for e in NOMBRES},
        "horas_alta_a_disponible": promedio_horas("ALTA_MEDICA", "DISPONIBLE"),
        "horas_salida_a_disponible": promedio_horas("PACIENTE_SALIO", "DISPONIBLE"),
        "alertas_abiertas": len(list(db.scalars(select(Alerta).where(Alerta.resuelta.is_(None))))),
        "egresos_registrados": sum(1 for e in eventos if e.estado_nuevo == "PACIENTE_SALIO"),
        "modelo": prediccion.metricas(),
    }
