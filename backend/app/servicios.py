"""Lógica de negocio de SIGED: recorrido del paciente, cambios de estado de la cama, tiempos máximos,
cuellos de botella, trabajo en paralelo, pronóstico, reservas e indicadores."""
import re
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import prediccion
from .config import DEMO_TIME_FACTOR, ESCALAMIENTO_MINUTOS, ESPERA_RELECTURA_SEG
from .estados import NOMBRES, SLA, TRANSICIONES, TransicionInvalida, validar_transicion
from .models import Alerta, Cama, EventoCama, EventoPaciente, Manilla, Paciente, Reserva
from .nombres_demo import nombre_ficticio, sexo_para
from .recorrido import (FUENTE_TIPICA, NOMBRES_FUENTE, NOMBRES_RUTA, PUNTOS, RUTAS, SLA_PUNTO,
                        lector_de, siguiente_punto)

ESTADOS_LIBERANDO = {"ALTA_MEDICA", "FACTURADA", "PACIENTE_SALIO", "LIMPIEZA", "ALISTAMIENTO"}


def _registrar(db: Session, cama: Cama, nuevo: str, usuario: str, rol: str, nota: str | None):
    db.add(EventoCama(cama_id=cama.id, estado_anterior=cama.estado, estado_nuevo=nuevo,
                      usuario=usuario, rol=rol, nota=nota))
    # Al salir de un estado, se cierran sus alertas abiertas
    for a in db.scalars(select(Alerta).where(Alerta.cama_id == cama.id, Alerta.resuelta.is_(None))):
        a.resuelta = datetime.now()
    cama.estado = nuevo
    cama.estado_desde = datetime.now()


# Pasos de la cama que también son puntos del recorrido del paciente
PASO_A_PUNTO = {"ALTA_MEDICA": "ALTA_MEDICA", "FACTURADA": "FACTURACION", "PACIENTE_SALIO": "SALIDA"}
# Punto del recorrido -> (estado al que pasa la cama, estados desde los que puede pasar sola)
PUNTO_A_PASO = {
    "ALTA_MEDICA": ("ALTA_MEDICA", {"OCUPADA", "EGRESO_PROBABLE"}),
    "FACTURACION": ("FACTURADA", {"ALTA_MEDICA"}),
    "SALIDA": ("PACIENTE_SALIO", {"FACTURADA"}),
}
MENSAJE_HL7 = {"ADMISION": "ADT^A04", "HABITACION": "ADT^A01", "ALTA_MEDICA": "ADT^A16", "FACTURACION": "DFT^P03"}


def transicionar(db: Session, cama: Cama, nuevo: str, usuario: str, rol: str, nota: str | None = None) -> Cama:
    """Cambio de estado hecho por una persona (se valida el rol)."""
    validar_transicion(cama.estado, nuevo, rol)
    _aplicar(db, cama, nuevo, usuario, rol, nota, fuente="manual")
    db.commit()
    return cama


def _aplicar(db: Session, cama: Cama, nuevo: str, usuario: str, rol: str, nota: str | None,
             fuente: str, lector: str | None = None):
    paciente = cama.paciente
    if paciente and nuevo in PASO_A_PUNTO:
        _evento_paciente(db, paciente, PASO_A_PUNTO[nuevo], fuente, lector)
    if nuevo == "PACIENTE_SALIO" and paciente:
        paciente.egreso = datetime.now()
        cama.paciente_id = None
    if nuevo == "DISPONIBLE" and cama.reserva_id:
        reserva = db.get(Reserva, cama.reserva_id)
        if reserva and cama.estado == "RESERVADA":  # se libera la reserva: vuelve a pendiente
            reserva.estado, reserva.cama_id = "pendiente", None
        cama.reserva_id = None
    _registrar(db, cama, nuevo, usuario, rol, nota)
    # Trabajo en paralelo: si facturación ya dejó la cuenta lista, la cama no espera ese paso
    if nuevo == "ALTA_MEDICA" and paciente and paciente.prefactura_lista:
        _aplicar(db, cama, "FACTURADA", "auto.prefactura", "sistema",
                 "Cuenta adelantada en paralelo: lista antes del alta médica", "manual")


def admitir(db: Session, cama: Cama, datos: dict, usuario: str, rol: str, fuente: str = "manual") -> Paciente:
    from ml.datos_sinteticos import grupo_desde_cie10

    grupo = grupo_desde_cie10(datos["diagnostico_cie10"])
    p50, p80 = prediccion.predecir_total(datos["edad"], grupo, datos["severidad"],
                                         datos["tipo_ingreso"], datos["procedimiento_quirurgico"])
    total = db.scalar(select(Paciente.id).order_by(Paciente.id.desc())) or 0
    sexo = sexo_para(grupo)  # nombre y sexo ficticios, solo para la demostración
    paciente = Paciente(codigo=f"P-{total + 1:04d}", grupo_diagnostico=grupo,
                        nombre=nombre_ficticio(total + 1, sexo), sexo=sexo,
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
    _evento_paciente(db, paciente, "HABITACION", fuente)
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
    escalar_alertas(db)
    db.commit()
    return nuevas


def escalar_alertas(db: Session) -> None:
    """Si una alerta sigue abierta después del tiempo de escalamiento, se avisa también a Coordinación."""
    ahora = datetime.now()
    for a in db.scalars(select(Alerta).where(Alerta.resuelta.is_(None), Alerta.escalada.is_(None))):
        if (ahora - a.creada).total_seconds() / 60 * DEMO_TIME_FACTOR > ESCALAMIENTO_MINUTOS:
            a.escalada = ahora


def marcar_vista(db: Session, alerta: Alerta, usuario: str) -> Alerta:
    if alerta.vista is None:
        alerta.vista, alerta.vista_por = datetime.now(), usuario
        db.commit()
    return alerta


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
        "demanda_por_tipo": {t: sum(1 for r in demanda if r.tipo == t) for t in ("cirugia", "uci", "remision", "urgencias")},
        "balance": round(oferta - len(demanda), 1),
        "camas_probables": sorted(detalle, key=lambda d: -d["probabilidad"]),
    }


def asignar_reserva(db: Session, reserva: Reserva, usuario: str, rol: str, cama_id: int | None = None) -> Reserva:
    """Asigna la cama elegida (o la primera disponible) y la deja en estado Reservada."""
    if cama_id is not None:
        cama = db.get(Cama, cama_id)
        if not cama or cama.estado != "DISPONIBLE":
            raise ValueError("Esa cama ya no está disponible. Elija otra.")
    else:
        cama = db.scalar(select(Cama).where(Cama.estado == "DISPONIBLE").order_by(Cama.codigo))
    if not cama:
        raise ValueError("No hay camas disponibles. Revise el pronóstico de liberación.")
    validar_transicion(cama.estado, "RESERVADA", rol)
    cama.reserva_id = reserva.id
    reserva.cama_id = cama.id
    reserva.estado = "asignada"
    _registrar(db, cama, "RESERVADA", usuario, rol, f"Reserva {reserva.referencia}")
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
        return round(sum(tiempos) / len(tiempos) * DEMO_TIME_FACTOR, 2) if tiempos else None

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


# ------------------------------------------------------------------ Recorrido del paciente

def _evento_paciente(db: Session, paciente: Paciente, punto: str, fuente: str, lector: str | None = None,
                     fecha: datetime | None = None, nota: str | None = None) -> EventoPaciente:
    """Guarda un punto del recorrido. Una antena puede leer la misma manilla varias veces: no se duplica."""
    ultimo = db.scalar(select(EventoPaciente).where(EventoPaciente.paciente_id == paciente.id)
                       .order_by(EventoPaciente.fecha.desc(), EventoPaciente.id.desc()))
    if ultimo and ultimo.punto == punto:
        return ultimo
    evento = EventoPaciente(paciente_id=paciente.id, punto=punto, fuente=fuente, lector=lector,
                            fecha=fecha or datetime.now(), nota=nota)
    db.add(evento)
    db.flush()
    return evento


def cama_de(db: Session, paciente: Paciente) -> Cama | None:
    return db.scalar(select(Cama).where(Cama.paciente_id == paciente.id))


def registrar_punto(db: Session, paciente: Paciente, punto: str, fuente: str, lector: str | None = None,
                    fecha: datetime | None = None) -> EventoPaciente:
    """Registro automático (antena, baliza o mensaje del HIS). Si el punto corresponde a un paso de
    la cama, la cama avanza sola: el personal solo interviene en las excepciones."""
    if punto not in RUTAS[paciente.ruta]:
        raise ValueError(f"'{PUNTOS.get(punto, punto)}' no hace parte de la ruta de {NOMBRES_RUTA[paciente.ruta]}")
    evento = _evento_paciente(db, paciente, punto, fuente, lector, fecha)
    cama = cama_de(db, paciente)
    if cama and punto in PUNTO_A_PASO:
        estado, desde = PUNTO_A_PASO[punto]
        if cama.estado in desde:
            _aplicar(db, cama, estado, f"auto.{fuente}", "sistema",
                     f"Registro automático: {NOMBRES_FUENTE.get(fuente, fuente)}", fuente, lector)
    elif punto == "SALIDA" and not cama:
        paciente.egreso = evento.fecha
    db.commit()
    return evento


def crear_paciente(db: Session, ruta: str, codigo: str | None = None, edad: int = 45, cie10: str = "K40.9",
                   severidad: int = 1, tipo_ingreso: str = "programado", procedimiento: int = 1) -> Paciente:
    """Paciente nuevo que todavía no tiene cama (por ejemplo, de cirugía ambulatoria).
    Nombre y sexo son ficticios solo para la demostración."""
    from ml.datos_sinteticos import grupo_desde_cie10

    total = db.scalar(select(Paciente.id).order_by(Paciente.id.desc())) or 0
    if not codigo:
        codigo = f"P-{total + 1:04d}"
    grupo = grupo_desde_cie10(cie10)
    sexo = sexo_para(grupo)
    paciente = Paciente(
        codigo=codigo, nombre=nombre_ficticio(total + 1, sexo), sexo=sexo, edad=edad,
        diagnostico_cie10=cie10, grupo_diagnostico=grupo,
        severidad=severidad, tipo_ingreso=tipo_ingreso, procedimiento_quirurgico=procedimiento, ruta=ruta,
    )
    db.add(paciente)
    db.flush()
    return paciente


def asignar_cama(db: Session, paciente: Paciente, cama: Cama, fuente: str, lector: str | None = None):
    """El HIS informa que un paciente ya registrado ocupa una cama."""
    if "OCUPADA" not in TRANSICIONES[cama.estado]:
        raise TransicionInvalida(f"La cama {cama.codigo} no está libre ({NOMBRES[cama.estado]})")
    if paciente.estancia_p50 is None:
        paciente.estancia_p50, paciente.estancia_p80 = prediccion.predecir_total(
            paciente.edad, paciente.grupo_diagnostico, paciente.severidad,
            paciente.tipo_ingreso, paciente.procedimiento_quirurgico)
        paciente.ingreso = datetime.now()
    if cama.reserva_id:
        reserva = db.get(Reserva, cama.reserva_id)
        if reserva:
            reserva.estado = "atendida"
        cama.reserva_id = None
    cama.paciente_id = paciente.id
    _registrar(db, cama, "OCUPADA", f"auto.{fuente}", "sistema", f"Ingreso {paciente.codigo}")
    _evento_paciente(db, paciente, "HABITACION", fuente, lector)
    db.commit()


def _minutos(desde: datetime, hasta: datetime) -> float:
    return (hasta - desde).total_seconds() / 60 * DEMO_TIME_FACTOR


def recorrido_paciente(db: Session, paciente: Paciente, eventos: list[EventoPaciente] | None = None) -> dict:
    """Línea de tiempo del paciente: qué puntos ya pasó, dónde está y cuánto lleva ahí."""
    if eventos is None:
        eventos = list(db.scalars(select(EventoPaciente).where(EventoPaciente.paciente_id == paciente.id)
                                  .order_by(EventoPaciente.fecha, EventoPaciente.id)))
    ahora = datetime.now()
    terminado = bool(eventos) and eventos[-1].punto == "SALIDA"
    duracion, registro = {}, {}
    for i, e in enumerate(eventos):
        fin = eventos[i + 1].fecha if i + 1 < len(eventos) else (None if terminado else ahora)
        if fin is None:
            duracion[e.punto] = None
        elif e.punto in SLA_PUNTO:      # esperas del proceso: en la escala de la demostración
            duracion[e.punto] = round(_minutos(e.fecha, fin))
        else:                           # estancia clínica (cirugía, hospitalización): tiempo real
            duracion[e.punto] = round((fin - e.fecha).total_seconds() / 60)
        registro[e.punto] = e
    actual = None if terminado or not eventos else eventos[-1].punto
    pasos = []
    for punto in RUTAS[paciente.ruta]:
        e, regla = registro.get(punto), SLA_PUNTO.get(punto)
        minutos = duracion.get(punto)
        pasos.append({
            "punto": punto, "nombre": PUNTOS[punto],
            "estado": "pendiente" if not e else ("actual" if punto == actual else "hecho"),
            "fecha": e.fecha.isoformat(timespec="seconds") if e else None,
            "fuente": e.fuente if e else None,
            "fuente_nombre": NOMBRES_FUENTE.get(e.fuente, e.fuente) if e else None,
            "lector": e.lector if e else None,
            "minutos": minutos,
            "maximo": regla["minutos"] if regla else None,
            "fuera_de_tiempo": bool(regla and minutos is not None and minutos > regla["minutos"]),
        })
    paso_actual = next((p for p in pasos if p["estado"] == "actual"), None)
    cama = cama_de(db, paciente)
    return {
        "paciente": {
            "id": paciente.id,
            "codigo": paciente.codigo,
            "nombre": getattr(paciente, "nombre", "") or "",
            "sexo": getattr(paciente, "sexo", "") or "",
            "edad": paciente.edad,
            "ruta": paciente.ruta,
            "ruta_nombre": NOMBRES_RUTA[paciente.ruta],
            "cama": cama.codigo if cama else None,
        },
        "terminado": terminado,
        "punto_actual": paso_actual["nombre"] if paso_actual else None,
        "minutos_en_punto": paso_actual["minutos"] if paso_actual else None,
        "maximo": paso_actual["maximo"] if paso_actual else None,
        "fuera_de_tiempo": bool(paso_actual and paso_actual["fuera_de_tiempo"]),
        "ultima_lectura": eventos[-1].fecha.isoformat(timespec="seconds") if eventos else None,
        "ultimo_registro": eventos[-1].id if eventos else None,
        "ultima_fuente": eventos[-1].fuente if eventos else None,
        "pasos": pasos,
    }


def _eventos_por_paciente(db: Session) -> dict[int, list[EventoPaciente]]:
    grupos: dict[int, list[EventoPaciente]] = {}
    for e in db.scalars(select(EventoPaciente).order_by(EventoPaciente.fecha, EventoPaciente.id)):
        grupos.setdefault(e.paciente_id, []).append(e)
    return grupos


def listar_recorridos(db: Session, ruta: str | None = None, terminados: int = 3) -> list[dict]:
    """Pacientes en recorrido (primero los que están fuera de tiempo) y los últimos que salieron."""
    activos, cerrados = [], []
    for paciente_id, eventos in _eventos_por_paciente(db).items():
        paciente = db.get(Paciente, paciente_id)
        if ruta and paciente.ruta != ruta:
            continue
        r = recorrido_paciente(db, paciente, eventos)
        (cerrados if r["terminado"] else activos).append(r)
    activos.sort(key=lambda r: (not r["fuera_de_tiempo"], r["ultima_lectura"]))
    cerrados.sort(key=lambda r: r["ultima_lectura"], reverse=True)
    return activos + cerrados[:terminados]


# ------------------------------------------------------------------ Escáner móvil de manillas

def _ultimo_evento(db: Session, paciente: Paciente) -> EventoPaciente | None:
    return db.scalar(select(EventoPaciente).where(EventoPaciente.paciente_id == paciente.id)
                     .order_by(EventoPaciente.fecha.desc(), EventoPaciente.id.desc()))


def _pasar_a(db: Session, paciente: Paciente, punto: str, fuente: str, lector: str) -> EventoPaciente:
    """Registra el punto; si es Habitación y el paciente no tiene cama, le asigna la primera disponible."""
    if punto == "HABITACION" and not cama_de(db, paciente):
        cama = db.scalar(select(Cama).where(Cama.estado == "DISPONIBLE").order_by(Cama.codigo))
        if not cama:
            raise ValueError(f"{paciente.codigo} no puede pasar a Habitación: no hay camas disponibles")
        asignar_cama(db, paciente, cama, fuente, lector)
    else:
        registrar_punto(db, paciente, punto, fuente, lector)
    return _ultimo_evento(db, paciente)


def leer_camara(db: Session, paciente: Paciente, punto: str, lector: str) -> tuple[EventoPaciente, bool]:
    """Una cámara fija vio el QR del paciente. La cámara lo ve muchas veces, así que solo cuenta si
    el paciente avanzó: verlo en un punto por el que ya pasó no lo devuelve."""
    orden = RUTAS[paciente.ruta]
    if punto not in orden:
        raise ValueError(f"'{PUNTOS[punto]}' no hace parte de la ruta de {NOMBRES_RUTA[paciente.ruta]}")
    ultimo = _ultimo_evento(db, paciente)
    if ultimo and orden.index(punto) <= orden.index(ultimo.punto):
        return ultimo, True
    return _pasar_a(db, paciente, punto, "camara", lector), False


def escanear(db: Session, tag: str, ruta: str, medio: str = "nfc") -> tuple[Paciente, EventoPaciente, bool, bool]:
    """Lee una manilla sin decir dónde: el paciente pasa al siguiente punto de su ruta.

    'tag' puede ser el código del paciente (P-0015) o el número de serie de una tarjeta. Una tarjeta
    desconocida, o cuyo paciente ya salió, recibe a un paciente nuevo en Portería.
    Devuelve (paciente, evento, es_nuevo, es_repetida).
    """
    tag = tag.strip()
    paciente = db.scalar(select(Paciente).where(Paciente.codigo.in_([tag, tag.upper()])))
    manilla, uid = None, tag.upper()
    if not paciente:
        if re.fullmatch(r"P-\d+", uid):   # un código mal escrito no debe crear un paciente
            raise LookupError(f"No hay ningún paciente con el código {uid}")
        manilla = db.get(Manilla, uid)
        paciente = db.get(Paciente, manilla.paciente_id) if manilla else None

    ultimo = _ultimo_evento(db, paciente) if paciente else None
    if ultimo and abs((datetime.now() - ultimo.fecha).total_seconds()) < ESPERA_RELECTURA_SEG:
        return paciente, ultimo, False, True

    punto = siguiente_punto(paciente.ruta, ultimo.punto if ultimo else None) if paciente else None
    nuevo = False
    if not punto:
        if paciente and not manilla:
            raise ValueError(f"El paciente {paciente.codigo} ya salió de la clínica")
        paciente, nuevo = crear_paciente(db, ruta), True
        if manilla:
            manilla.paciente_id = paciente.id
        else:
            db.add(Manilla(uid=uid, paciente_id=paciente.id))
        punto = siguiente_punto(ruta, None)

    return paciente, _pasar_a(db, paciente, punto, medio, f"MOVIL-{punto}"), nuevo, False


# ------------------------------------------------------------------ Simulador de captura automática

def simular_llegada(db: Session, ruta: str = "cirugia_ambulatoria") -> Paciente:
    """Simula que la antena de portería lee la manilla de un paciente nuevo."""
    paciente = crear_paciente(db, ruta)
    registrar_punto(db, paciente, "PORTERIA", "rfid", lector_de("PORTERIA"))
    return paciente


def simular_siguiente(db: Session, paciente_id: int | None = None) -> tuple[Paciente, EventoPaciente]:
    """Simula la siguiente lectura (antena, baliza o mensaje del HIS) de un paciente en recorrido."""
    grupos = _eventos_por_paciente(db)
    if paciente_id is None:
        pendientes = [(ev[-1].fecha, pid) for pid, ev in grupos.items()
                      if siguiente_punto(db.get(Paciente, pid).ruta, ev[-1].punto)]
        if not pendientes:
            raise ValueError("No hay pacientes en recorrido. Simule una llegada a portería.")
        paciente_id = min(pendientes)[1]
    paciente = db.get(Paciente, paciente_id)
    if not paciente or paciente_id not in grupos:
        raise ValueError("Paciente sin recorrido registrado")
    punto = siguiente_punto(paciente.ruta, grupos[paciente_id][-1].punto)
    if not punto:
        raise ValueError(f"El paciente {paciente.codigo} ya salió de la clínica")
    fuente = FUENTE_TIPICA[punto]
    lector = lector_de(punto) if fuente in ("rfid", "ble") else MENSAJE_HL7.get(punto)
    return paciente, registrar_punto(db, paciente, punto, fuente, lector)


# ------------------------------------------------------------------ Trabajo en paralelo

def prefactura(db: Session, paciente: Paciente, accion: str, usuario: str, rol: str) -> Paciente:
    """Facturación adelanta la cuenta con los datos disponibles mientras el médico prepara el alta."""
    if rol != "facturacion":
        raise TransicionInvalida("Solo Facturación puede adelantar la cuenta")
    cama = cama_de(db, paciente)
    if not cama or cama.estado not in ("EGRESO_PROBABLE", "ALTA_MEDICA"):
        raise TransicionInvalida("La cuenta se adelanta cuando el paciente está en 'Egreso probable' o 'Alta médica'")
    ahora = datetime.now()
    if accion == "iniciar":
        paciente.prefactura_inicio = paciente.prefactura_inicio or ahora
    else:
        if not paciente.prefactura_inicio:
            raise TransicionInvalida("Primero se debe iniciar la prefactura")
        paciente.prefactura_lista = ahora
        if cama.estado == "ALTA_MEDICA":
            _aplicar(db, cama, "FACTURADA", usuario, rol, "Cuenta adelantada en paralelo", "manual")
    db.commit()
    return paciente


def info_prefactura(p: Paciente) -> dict:
    return {"inicio": p.prefactura_inicio.isoformat(timespec="minutes") if p.prefactura_inicio else None,
            "lista": p.prefactura_lista.isoformat(timespec="minutes") if p.prefactura_lista else None}


# ------------------------------------------------------------------ Cuellos de botella

PASOS_CAMA = {  # lo que está pendiente mientras la cama permanece en cada estado
    "ALTA_MEDICA": "Facturación de la cuenta",
    "FACTURADA": "Salida del paciente",
    "PACIENTE_SALIO": "Inicio de limpieza",
    "LIMPIEZA": "Limpieza y desinfección",
    "ALISTAMIENTO": "Alistamiento y mantenimiento",
}


def _resumen(orden: list[str], nombres: dict, reglas: dict, tiempos: dict[str, list[float]]) -> list[dict]:
    pasos = []
    for clave in orden:
        datos, regla = tiempos.get(clave, []), reglas[clave]
        promedio = sum(datos) / len(datos) if datos else None
        pasos.append({
            "clave": clave, "nombre": nombres[clave], "responsable": regla["responsable"],
            "maximo_min": regla["minutos"], "casos": len(datos),
            "promedio_min": round(promedio) if promedio is not None else None,
            "fuera_de_tiempo_pct": round(100 * sum(1 for d in datos if d > regla["minutos"]) / len(datos)) if datos else None,
            "casos_fuera": sum(1 for d in datos if d > regla["minutos"]),
            "exceso_min": round(promedio - regla["minutos"]) if promedio is not None else None,
            "cuello": False,
        })
    con_datos = [p for p in pasos if p["exceso_min"] is not None]
    if con_datos:
        peor = max(con_datos, key=lambda p: p["exceso_min"])
        peor["cuello"] = peor["exceso_min"] > 0
    return pasos


def cuellos(db: Session) -> dict:
    """Tiempo promedio de cada paso frente a su tiempo máximo. El cuello de botella es el paso
    que más se pasa, en promedio, de su tiempo máximo."""
    por_estado: dict[str, list[float]] = {}
    anterior = None
    for e in db.scalars(select(EventoCama).order_by(EventoCama.cama_id, EventoCama.fecha, EventoCama.id)):
        if anterior is not None and anterior.cama_id == e.cama_id and anterior.estado_nuevo in SLA:
            por_estado.setdefault(anterior.estado_nuevo, []).append(_minutos(anterior.fecha, e.fecha))
        anterior = e
    cama = _resumen(list(PASOS_CAMA), PASOS_CAMA, SLA, por_estado)
    total = sum(p["promedio_min"] for p in cama if p["promedio_min"] is not None)

    por_ruta: dict[str, dict[str, list[float]]] = {r: {} for r in RUTAS}
    for paciente_id, eventos in _eventos_por_paciente(db).items():
        ruta = db.get(Paciente, paciente_id).ruta
        for a, b in zip(eventos, eventos[1:]):
            if a.punto in SLA_PUNTO:
                por_ruta[ruta].setdefault(a.punto, []).append(_minutos(a.fecha, b.fecha))
    recorrido = {r: {"nombre": NOMBRES_RUTA[r],
                     "pasos": _resumen([p for p in RUTAS[r] if p in SLA_PUNTO], PUNTOS, SLA_PUNTO, por_ruta[r])}
                 for r in RUTAS}
    grupos = [("De alta médica a cama disponible", "camas", cama)]
    # En hospitalización, la espera en alta médica y facturación es el mismo retraso que ya mide la cama:
    # no se cuenta dos veces en el resumen.
    repetidos = {"hospitalizacion": {"ALTA_MEDICA", "FACTURACION"}}
    grupos += [(f"Recorrido · {r['nombre']}", "pacientes",
                [p for p in r["pasos"] if p["clave"] not in repetidos.get(k, set())]) for k, r in recorrido.items()]
    return {"cama": {"pasos": cama, "total_min": total}, "recorrido": recorrido,
            "resumen": _resumen_cuellos(db, grupos)}


def _semaforo(promedio: float, maximo: float) -> str:
    """Verde: dentro del máximo. Amarillo: hasta 50 % por encima. Rojo: más del 50 % por encima."""
    if promedio <= maximo:
        return "verde"
    return "amarillo" if promedio <= maximo * 1.5 else "rojo"


def _resumen_cuellos(db: Session, grupos: list[tuple[str, str, list[dict]]]) -> dict:
    """Lo que se ve primero en el tablero: los 3 pasos que más se pasan de su máximo
    y el tiempo de cama que se está perdiendo hoy por retrasos."""
    candidatos = []
    for grupo, unidad, pasos in grupos:
        for p in pasos:
            if p["exceso_min"] is not None and p["exceso_min"] > 0:
                candidatos.append({**p, "grupo": grupo, "unidad": unidad,
                                   "semaforo": _semaforo(p["promedio_min"], p["maximo_min"])})
    top = sorted(candidatos, key=lambda p: -p["exceso_min"])[:3]

    # Tiempo de cama perdido hoy: lo que cada paso de la cama se pasó de su máximo desde la medianoche,
    # más lo que llevan pasadas las camas que hoy siguen retrasadas.
    ahora = datetime.now()
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    perdido, anterior = 0.0, None
    for e in db.scalars(select(EventoCama).order_by(EventoCama.cama_id, EventoCama.fecha, EventoCama.id)):
        if (anterior is not None and anterior.cama_id == e.cama_id and anterior.estado_nuevo in SLA
                and e.fecha >= hoy):
            perdido += max(0.0, _minutos(anterior.fecha, e.fecha) - SLA[anterior.estado_nuevo]["minutos"])
        anterior = e
    retrasadas = []
    for c in db.scalars(select(Cama).where(Cama.estado.in_(list(SLA)))):
        exceso = minutos_en_estado(c, ahora) - SLA[c.estado]["minutos"]
        if exceso > 0:
            perdido += exceso
            retrasadas.append(c.codigo)
    return {"top": top, "minutos_perdidos_hoy": round(perdido), "camas_retrasadas_ahora": sorted(retrasadas)}
