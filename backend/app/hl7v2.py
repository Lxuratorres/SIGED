"""Integración con el HIS mediante mensajes HL7 versión 2.

La clínica informó que su HIS (Hosvital v2) trabaja con el estándar HL7. Este conector recibe los
mensajes de admisión, traslado y egreso y los convierte en puntos del recorrido del paciente, sin
que el personal tenga que registrarlos. En el prototipo los mensajes se envían a mano o desde el
simulador; en el piloto llegan desde el motor de integración de la clínica.

Mensajes que entiende:
    ADT^A04  registro del paciente        -> Admisión
    ADT^A01  ingreso a una cama           -> Hospitalización
    ADT^A02  traslado (según PV1-3)       -> Prequirúrgico, Cirugía, Recuperación u Hospitalización
    ADT^A16  egreso pendiente             -> Alta médica
    DFT^P03  cuenta facturada             -> Facturación
    ADT^A03  egreso                       -> Salida
"""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import servicios
from .db import get_db
from .estados import TransicionInvalida
from .models import Cama, Paciente
from .recorrido import PUNTOS

router = APIRouter(prefix="/hl7", tags=["Integración HIS (HL7 v2)"])

EVENTOS = {"A04": "ADMISION", "A01": "HABITACION", "A16": "ALTA_MEDICA", "P03": "FACTURACION", "A03": "SALIDA"}
UNIDADES = {"PREQX": "PREQUIRURGICO", "QX": "QUIROFANO", "REC": "RECUPERACION", "HOSP": "HABITACION"}


def analizar(texto: str) -> dict:
    """Extrae lo que SIGED necesita de un mensaje HL7 v2 (segmentos MSH, EVN, PID y PV1)."""
    seg = {}
    for linea in re.split(r"[\r\n]+", texto.strip()):
        campos = linea.strip().split("|")
        seg.setdefault(campos[0], campos)
    msh = seg.get("MSH")
    if not msh or len(msh) < 10 or "^" not in msh[8]:
        raise ValueError("Mensaje sin segmento MSH válido (se espera el tipo en MSH-9, por ejemplo ADT^A01)")
    campo = lambda s, i: seg[s][i] if s in seg and len(seg[s]) > i else ""
    ubicacion = campo("PV1", 3).split("^")
    marca = campo("EVN", 2) or msh[6]
    try:
        fecha = datetime.strptime(marca[:14], "%Y%m%d%H%M%S") if len(marca) >= 14 else None
    except ValueError:
        fecha = None
    if fecha and fecha > datetime.now():   # un reloj adelantado en el HIS no debe dejar eventos en el futuro
        fecha = None
    return {
        "tipo": msh[8], "evento": msh[8].split("^")[1], "control": msh[9],
        "paciente": campo("PID", 3).split("^")[0],
        "clase": campo("PV1", 2),
        "unidad": ubicacion[0] if ubicacion else "",
        "cama": next((c for c in ubicacion[1:] if c), ""),
        "fecha": fecha,
    }


def _ack(m: dict, codigo: str = "AA") -> str:
    ahora = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"MSH|^~\\&|SIGED|MEDIHELP|HIS|MEDIHELP|{ahora}||ACK^{m['evento']}|{m['control']}|P|2.5\rMSA|{codigo}|{m['control']}"


@router.post("/v2", summary="Recibe un mensaje HL7 v2 del HIS (texto con segmentos separados por salto de línea)")
async def recibir(request: Request, db: Session = Depends(get_db)):
    texto = (await request.body()).decode("utf-8", errors="replace")
    try:
        m = analizar(texto)
    except ValueError as e:
        raise HTTPException(400, str(e))
    punto = UNIDADES.get(m["unidad"]) if m["evento"] == "A02" else EVENTOS.get(m["evento"])
    if not punto:
        raise HTTPException(400, f"SIGED no procesa el mensaje {m['tipo']} con ubicación '{m['unidad']}'")
    if not m["paciente"]:
        raise HTTPException(400, "El mensaje no trae el código del paciente en PID-3")

    paciente = db.scalar(select(Paciente).where(Paciente.codigo == m["paciente"]))
    cama = db.scalar(select(Cama).where(Cama.codigo == m["cama"])) if m["cama"] else None
    try:
        if not paciente:
            if m["evento"] not in ("A04", "A01"):
                raise HTTPException(404, f"Paciente {m['paciente']} no está registrado en SIGED")
            ruta = "hospitalizacion" if m["clase"] == "I" or m["evento"] == "A01" else "cirugia_ambulatoria"
            paciente = servicios.crear_paciente(db, ruta, codigo=m["paciente"])
        if punto == "HABITACION" and cama and not servicios.cama_de(db, paciente):
            servicios.asignar_cama(db, paciente, cama, "hl7", m["tipo"])
        else:
            servicios.registrar_punto(db, paciente, punto, "hl7", m["tipo"], m["fecha"])
    except (ValueError, TransicionInvalida) as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return {"ack": _ack(m), "paciente": paciente.codigo, "punto": punto, "nombre": PUNTOS[punto]}
