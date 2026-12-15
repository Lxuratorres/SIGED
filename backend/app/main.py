"""API de SIGED – Sistema Inteligente de Gestión de Camas.

Documentación interactiva en http://localhost:8000/docs
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import llamadas, servicios, speko, telegram
from .auth import cuenta_actual, router as auth_router, solo
from .config import CORS_ORIGINS, SLA_CHECK_SECONDS
from .db import Base, SessionLocal, engine, get_db
from .catalogos import MEDICOS, PREFIJO_RESERVA, RECURSOS, TIPOS_RESERVA
from .esquemas import (AjusteLlamadas, AsignarReserva, CambioEstado, Evolucion, Ingreso, Lectura, NuevaReserva, Prefactura,
                       RespuestaLlamada, SimularLlegada, SimularPaso)
from .estados import NOMBRES, SLA, TRANSICIONES, ROL_QUE_REGISTRA, TransicionInvalida
from .fhir import router as fhir_router
from .hl7v2 import router as hl7_router
from .models import Alerta, Cama, Cuenta, EventoCama, Llamada, Paciente, PreguntaPendiente, Reserva
from .recorrido import LECTORES, NOMBRES_FUENTE, NOMBRES_RUTA, PUNTOS, RUTAS, SLA_PUNTO

logging.basicConfig(level=logging.INFO)


async def vigilar_sla():
    """Revisa en segundo plano los tiempos máximos y genera alertas."""
    while True:
        with SessionLocal() as db:
            servicios.revisar_sla(db)
        await asyncio.sleep(SLA_CHECK_SECONDS)


@asynccontextmanager
async def ciclo_vida(app: FastAPI):
    Base.metadata.create_all(engine)
    tareas = [asyncio.create_task(vigilar_sla()), asyncio.create_task(telegram.escuchar())]
    yield
    for t in tareas:
        t.cancel()


app = FastAPI(title="SIGED API", version="0.2.0", lifespan=ciclo_vida,
              description="Trazabilidad del paciente y gestión de camas – prototipo para Clínica Medihelp")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(fhir_router, prefix="/api")
app.include_router(hl7_router, prefix="/api")
app.include_router(auth_router)
app.include_router(telegram.router)

# Todo lo que usa el tablero exige haber iniciado sesión. Quedan fuera la salud del servicio y las
# entradas automáticas (antenas, HL7 y FHIR), que envían equipos y no personas.
tablero = APIRouter(dependencies=[Depends(cuenta_actual)])


def _cama(db: Session, cama_id: int) -> Cama:
    cama = db.get(Cama, cama_id)
    if not cama:
        raise HTTPException(404, "Cama no encontrada")
    return cama


def _cama_json(c: Cama) -> dict:
    sla = SLA.get(c.estado)
    return {
        "id": c.id, "codigo": c.codigo, "area": c.area, "estado": c.estado,
        "estado_nombre": NOMBRES[c.estado],
        "estado_desde": c.estado_desde.isoformat(timespec="minutes"),
        "minutos_en_estado": round(servicios.minutos_en_estado(c)),
        "sla_minutos": sla["minutos"] if sla else None,
        "siguientes": [{"estado": e, "nombre": NOMBRES[e], "roles": ROL_QUE_REGISTRA[e]}
                       for e in TRANSICIONES[c.estado]],
        "paciente": None if not c.paciente else {
            "id": c.paciente.id,
            "codigo": c.paciente.codigo,
            "nombre": c.paciente.nombre or "",
            "sexo": c.paciente.sexo or "",
            "edad": c.paciente.edad,
            "diagnostico_cie10": c.paciente.diagnostico_cie10,
            "grupo_diagnostico": c.paciente.grupo_diagnostico,
            "severidad": c.paciente.severidad,
            "tipo_ingreso": c.paciente.tipo_ingreso,
            "prediccion": servicios.info_prediccion(c.paciente),
            "prefactura": servicios.info_prefactura(c.paciente),
        },
        "reserva_id": c.reserva_id,
    }


@app.get("/api/salud", tags=["General"])
def salud():
    return {"estado": "ok"}


@tablero.get("/api/estados", tags=["General"], summary="Estados, transiciones y tiempos máximos")
def estados():
    return {"nombres": NOMBRES, "transiciones": TRANSICIONES, "roles": ROL_QUE_REGISTRA, "sla": SLA}


@tablero.get("/api/camas", tags=["Camas"])
def listar_camas(db: Session = Depends(get_db)):
    return [_cama_json(c) for c in db.scalars(select(Cama).order_by(Cama.codigo))]


@tablero.post("/api/camas/{cama_id}/estado", tags=["Camas"], summary="Cambiar el estado de una cama (un toque)")
def cambiar_estado(cama_id: int, cambio: CambioEstado, cuenta: Cuenta = Depends(cuenta_actual),
                   db: Session = Depends(get_db)):
    cama = _cama(db, cama_id)
    try:
        servicios.transicionar(db, cama, cambio.estado_nuevo, cuenta.correo, cuenta.rol, cambio.nota)
    except TransicionInvalida as e:
        raise HTTPException(409, str(e))
    return _cama_json(cama)


@tablero.get("/api/camas/{cama_id}/historial", tags=["Camas"], summary="Trazabilidad de la cama")
def historial(cama_id: int, db: Session = Depends(get_db)):
    _cama(db, cama_id)
    eventos = db.scalars(select(EventoCama).where(EventoCama.cama_id == cama_id).order_by(EventoCama.fecha.desc()))
    return [{"fecha": e.fecha.isoformat(timespec="seconds"), "de": NOMBRES.get(e.estado_anterior, e.estado_anterior),
             "a": NOMBRES[e.estado_nuevo], "usuario": e.usuario, "rol": e.rol, "nota": e.nota} for e in eventos]


@tablero.post("/api/camas/{cama_id}/ingreso", tags=["Pacientes"], summary="Admitir un paciente y predecir su estancia")
def ingresar(cama_id: int, datos: Ingreso, cuenta: Cuenta = Depends(cuenta_actual),
             db: Session = Depends(get_db)):
    cama = _cama(db, cama_id)
    try:
        p = servicios.admitir(db, cama, datos.model_dump(), cuenta.correo, cuenta.rol)
    except TransicionInvalida as e:
        raise HTTPException(409, str(e))
    return {"paciente": p.codigo, "prediccion": servicios.info_prediccion(p)}


@tablero.post("/api/pacientes/{paciente_id}/evolucion", tags=["Pacientes"],
              summary="Evolución diaria del médico: actualiza la predicción", dependencies=[Depends(solo("medico"))])
def evolucion(paciente_id: int, ev: Evolucion, db: Session = Depends(get_db)):
    p = db.get(Paciente, paciente_id)
    if not p:
        raise HTTPException(404, "Paciente no encontrado")
    servicios.registrar_evolucion(db, p, ev.evolucion, ev.fecha_egreso_medico)
    return servicios.info_prediccion(p)


@tablero.get("/api/pronostico", tags=["Pronóstico"], summary="Camas que se liberan vs. demanda (24 y 48 h)")
def pronostico(db: Session = Depends(get_db)):
    return [servicios.pronostico(db, 24), servicios.pronostico(db, 48)]


@tablero.get("/api/reservas", tags=["Reservas"])
def listar_reservas(db: Session = Depends(get_db)):
    reservas = db.scalars(select(Reserva).order_by(Reserva.fecha_requerida))
    return [{"id": r.id, "tipo": r.tipo, "tipo_nombre": TIPOS_RESERVA.get(r.tipo, r.tipo),
             "referencia": r.referencia, "recurso": r.recurso, "recurso_nombre": RECURSOS.get(r.recurso, r.recurso),
             "paciente_nombre": r.paciente_nombre, "paciente_documento": r.paciente_documento,
             "medico": r.medico, "especialidad": r.especialidad,
             "fecha_requerida": r.fecha_requerida.isoformat(timespec="minutes"), "estado": r.estado,
             "cama": db.get(Cama, r.cama_id).codigo if r.cama_id else None} for r in reservas]


@tablero.get("/api/reservas/catalogos", tags=["Reservas"], summary="Tipos de reserva, qué se reserva y médicos")
def catalogos_reservas():
    return {"tipos": TIPOS_RESERVA, "recursos": RECURSOS, "medicos": MEDICOS}


@tablero.post("/api/reservas", tags=["Reservas"], dependencies=[Depends(solo("coordinacion", "admisiones"))])
def crear_reserva(r: NuevaReserva, db: Session = Depends(get_db)):
    datos = r.model_dump()
    if not datos["referencia"].strip():
        total = db.scalar(select(Reserva.id).order_by(Reserva.id.desc())) or 0
        datos["referencia"] = f"{PREFIJO_RESERVA[r.tipo]}-{r.fecha_requerida.year}-{total + 1:04d}"
    reserva = Reserva(**datos)
    db.add(reserva)
    db.commit()
    return {"id": reserva.id, "referencia": reserva.referencia}


@tablero.post("/api/reservas/{reserva_id}/asignar", tags=["Reservas"], summary="Asignar una cama disponible")
def asignar(reserva_id: int, u: AsignarReserva, cuenta: Cuenta = Depends(cuenta_actual),
            db: Session = Depends(get_db)):
    reserva = db.get(Reserva, reserva_id)
    if not reserva or reserva.estado != "pendiente":
        raise HTTPException(404, "Reserva no encontrada o ya asignada")
    try:
        servicios.asignar_reserva(db, reserva, cuenta.correo, cuenta.rol, u.cama_id)
    except (ValueError, TransicionInvalida) as e:
        raise HTTPException(409, str(e))
    return {"reserva": reserva.id, "cama": db.get(Cama, reserva.cama_id).codigo}


def _alerta_json(db: Session, a: Alerta) -> dict:
    return {"id": a.id, "cama": db.get(Cama, a.cama_id).codigo, "estado": NOMBRES[a.estado],
            "responsable": a.rol_responsable, "mensaje": a.mensaje,
            "creada": a.creada.isoformat(timespec="minutes"),
            "resuelta": a.resuelta.isoformat(timespec="minutes") if a.resuelta else None,
            "vista": a.vista.isoformat(timespec="minutes") if a.vista else None,
            "vista_por": a.vista_por,
            "escalada": a.escalada is not None,
            "llamada": llamadas.ultima(db, a), "espera_respuesta": llamadas.esperando(db, a)}


@tablero.get("/api/alertas", tags=["Alertas"])
def listar_alertas(abiertas: bool = True, db: Session = Depends(get_db)):
    q = select(Alerta).order_by(Alerta.creada.desc())
    if abiertas:
        q = q.where(Alerta.resuelta.is_(None))
    return [_alerta_json(db, a) for a in db.scalars(q)]


@tablero.get("/api/notificaciones", tags=["Alertas"], summary="Notificaciones abiertas para tu rol")
def notificaciones(cuenta: Cuenta = Depends(cuenta_actual), db: Session = Depends(get_db)):
    """Cada área recibe solo sus alertas. Coordinación recibe además las que nadie atendió a tiempo."""
    q = select(Alerta).where(Alerta.resuelta.is_(None)).order_by(Alerta.creada.desc())
    alertas = [a for a in db.scalars(q)
               if a.rol_responsable == cuenta.rol or (cuenta.rol == "coordinacion" and a.escalada is not None)]
    return [_alerta_json(db, a) for a in alertas]


@tablero.post("/api/alertas/{alerta_id}/vista", tags=["Alertas"], summary="Registrar que el responsable vio la alerta")
def alerta_vista(alerta_id: int, cuenta: Cuenta = Depends(cuenta_actual), db: Session = Depends(get_db)):
    alerta = db.get(Alerta, alerta_id)
    if not alerta:
        raise HTTPException(404, "Alerta no encontrada")
    return _alerta_json(db, servicios.marcar_vista(db, alerta, cuenta.correo))


@tablero.post("/api/alertas/{alerta_id}/llamada", tags=["Llamadas"], summary="Llamar al encargado del área: simulada, o real al celular configurado")
def llamar(alerta_id: int, real: bool = False, cuenta: Cuenta = Depends(solo("coordinacion")), db: Session = Depends(get_db)):
    alerta = db.get(Alerta, alerta_id)
    if not alerta:
        raise HTTPException(404, "Alerta no encontrada")
    try:
        if real and not speko.configurado():
            raise ValueError("Falta configurar SPEKO_API_KEY y SPEKO_TELEFONO")
        datos = llamadas.iniciar(db, alerta, cuenta.correo)
        if real:
            speko.llamar(datos["id"], datos["pregunta"], datos["intentos"])
        return datos
    except (ValueError, speko.ErrorSpeko) as e:
        raise HTTPException(409, str(e))


@tablero.get("/api/llamadas/{llamada_id}/seguimiento", tags=["Llamadas"], summary="Cómo va la llamada real",
             dependencies=[Depends(solo("coordinacion"))])
def seguimiento(llamada_id: int):
    s = speko.estado(llamada_id)
    if not s:
        raise HTTPException(404, "Esa llamada no está en curso")
    return s


@tablero.post("/api/llamadas/{llamada_id}/colgar", tags=["Llamadas"], dependencies=[Depends(solo("coordinacion"))])
def colgar(llamada_id: int):
    speko.colgar(llamada_id)
    return {"ok": True}


@tablero.post("/api/llamadas/{llamada_id}/respuesta", tags=["Llamadas"], summary="Guarda lo que contó el encargado",
              dependencies=[Depends(solo("coordinacion"))])
def responder_llamada(llamada_id: int, r: RespuestaLlamada, db: Session = Depends(get_db)):
    llamada = db.get(Llamada, llamada_id)
    if not llamada:
        raise HTTPException(404, "Llamada no encontrada")
    try:
        return llamadas.responder(db, llamada, r.respuesta)
    except ValueError as e:
        raise HTTPException(409, str(e))


@tablero.post("/api/llamadas/{llamada_id}/pendiente", tags=["Llamadas"],
              summary="No contestó o no puede hablar: la pregunta queda en las alertas de su área",
              dependencies=[Depends(solo("coordinacion"))])
def dejar_pendiente(llamada_id: int, db: Session = Depends(get_db)):
    llamada = db.get(Llamada, llamada_id)
    if not llamada:
        raise HTTPException(404, "Llamada no encontrada")
    try:
        llamadas.dejar_pendiente(db, llamada, db.get(Alerta, llamada.alerta_id))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"despedida": "Está bien. Le dejo la pregunta en las alertas de SIGED para que responda cuando tenga tiempo."}


@tablero.get("/api/preguntas", tags=["Llamadas"], summary="Preguntas que mi área tiene por responder")
def preguntas(cuenta: Cuenta = Depends(cuenta_actual), db: Session = Depends(get_db)):
    return llamadas.pendientes(db, cuenta.rol)


@tablero.post("/api/preguntas/{llamada_id}/respuesta", tags=["Llamadas"], summary="Responder desde las alertas")
def responder_pregunta(llamada_id: int, r: RespuestaLlamada, cuenta: Cuenta = Depends(cuenta_actual),
                       db: Session = Depends(get_db)):
    pendiente = db.get(PreguntaPendiente, llamada_id)
    if not pendiente:
        raise HTTPException(404, "Esa pregunta ya se respondió")
    if pendiente.rol != cuenta.rol:
        raise HTTPException(403, "Esta pregunta es para otra área")
    return llamadas.responder(db, db.get(Llamada, llamada_id), r.respuesta)


@tablero.get("/api/llamadas/ajustes", tags=["Llamadas"], summary="Cuántas veces llamar antes de pasar a Telegram")
def ver_ajustes_llamadas(db: Session = Depends(get_db)):
    return {"intentos": llamadas.intentos(db), "celular": speko.SPEKO_TELEFONO[-4:] if speko.configurado() else None}


@tablero.post("/api/llamadas/ajustes", tags=["Llamadas"], dependencies=[Depends(solo("coordinacion"))])
def cambiar_ajustes_llamadas(a: AjusteLlamadas, db: Session = Depends(get_db)):
    return {"intentos": llamadas.cambiar_intentos(db, a.intentos)}


@tablero.get("/api/llamadas/causas", tags=["Llamadas"], summary="Causas más repetidas y su recomendación")
def causas_llamadas(db: Session = Depends(get_db)):
    return llamadas.resumen(db)


@tablero.post("/api/alertas/revisar", tags=["Alertas"], summary="Forzar revisión de tiempos máximos")
def revisar(db: Session = Depends(get_db)):
    return {"nuevas": len(servicios.revisar_sla(db))}


@tablero.get("/api/indicadores", tags=["Indicadores"])
def indicadores(db: Session = Depends(get_db)):
    return servicios.indicadores(db)


# ------------------------------------------------------------------ Recorrido del paciente

def _paciente(db: Session, paciente_id: int) -> Paciente:
    p = db.get(Paciente, paciente_id)
    if not p:
        raise HTTPException(404, "Paciente no encontrado")
    return p


@tablero.get("/api/recorrido/config", tags=["Recorrido del paciente"], summary="Rutas, puntos, lectores y tiempos máximos")
def config_recorrido():
    return {"puntos": PUNTOS, "rutas": RUTAS, "nombres_ruta": NOMBRES_RUTA, "fuentes": NOMBRES_FUENTE,
            "lectores": {k: {"punto": p, "fuente": f} for k, (p, f) in LECTORES.items()}, "sla": SLA_PUNTO}


@tablero.get("/api/recorridos", tags=["Recorrido del paciente"], summary="Pacientes en recorrido, de portería a la salida")
def recorridos(ruta: str | None = None, db: Session = Depends(get_db)):
    if ruta and ruta not in RUTAS:
        raise HTTPException(400, f"Ruta desconocida: {ruta}")
    return servicios.listar_recorridos(db, ruta)


@tablero.get("/api/pacientes/{paciente_id}/recorrido", tags=["Recorrido del paciente"])
def recorrido(paciente_id: int, db: Session = Depends(get_db)):
    return servicios.recorrido_paciente(db, _paciente(db, paciente_id))


def _lectura_movil(db: Session, l: Lectura, siged_sesion: str | None) -> dict:
    cuenta_actual(siged_sesion, db)   # el escáner lo usa una persona: exige haber iniciado sesión
    try:
        paciente, evento, nuevo, repetida = servicios.escanear(db, l.tag, l.ruta, l.medio)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except (ValueError, TransicionInvalida) as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return {**servicios.recorrido_paciente(db, paciente),
            "registro": {"punto": evento.punto, "nuevo": nuevo, "repetida": repetida}}


@app.post("/api/lecturas", tags=["Recorrido del paciente"], summary="Lectura de una manilla: antena fija (con lector) o escáner móvil (sin lector)")
def lectura(l: Lectura, siged_sesion: str | None = Cookie(None), db: Session = Depends(get_db)):
    if l.lector is None:
        return _lectura_movil(db, l, siged_sesion)
    if l.lector not in LECTORES:
        raise HTTPException(404, f"Lector desconocido: {l.lector}")
    paciente = db.scalar(select(Paciente).where(Paciente.codigo == l.tag))
    if not paciente:
        raise HTTPException(404, f"La manilla {l.tag} no está asociada a un paciente")
    punto, fuente = LECTORES[l.lector]
    try:
        if fuente == "camara":
            evento, repetida = servicios.leer_camara(db, paciente, punto, l.lector)
            return {**servicios.recorrido_paciente(db, paciente),
                    "registro": {"punto": evento.punto, "nuevo": False, "repetida": repetida}}
        servicios.registrar_punto(db, paciente, punto, fuente, l.lector)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return servicios.recorrido_paciente(db, paciente)


@tablero.post("/api/simulador/llegada", tags=["Simulador"], summary="Simula la llegada de un paciente a portería")
def simular_llegada(s: SimularLlegada, db: Session = Depends(get_db)):
    return servicios.recorrido_paciente(db, servicios.simular_llegada(db, s.ruta))


@tablero.post("/api/simulador/siguiente", tags=["Simulador"], summary="Simula la siguiente lectura automática de un paciente")
def simular_siguiente(s: SimularPaso, db: Session = Depends(get_db)):
    try:
        paciente, _ = servicios.simular_siguiente(db, s.paciente_id)
    except (ValueError, TransicionInvalida) as e:
        raise HTTPException(409, str(e))
    return servicios.recorrido_paciente(db, paciente)


@tablero.post("/api/pacientes/{paciente_id}/prefactura", tags=["Pacientes"],
              summary="Trabajo en paralelo: facturación adelanta la cuenta antes del alta")
def prefactura(paciente_id: int, pf: Prefactura, cuenta: Cuenta = Depends(cuenta_actual),
               db: Session = Depends(get_db)):
    p = _paciente(db, paciente_id)
    try:
        servicios.prefactura(db, p, pf.accion, cuenta.correo, cuenta.rol)
    except TransicionInvalida as e:
        raise HTTPException(409, str(e))
    return servicios.info_prefactura(p)


@tablero.get("/api/cuellos", tags=["Indicadores"], summary="Tiempo por paso frente a su máximo y cuello de botella")
def cuellos(db: Session = Depends(get_db)):
    return servicios.cuellos(db)


app.include_router(tablero)
