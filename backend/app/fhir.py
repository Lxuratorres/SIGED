"""Integración con el HIS mediante el estándar HL7 FHIR (versión R4).

En el prototipo el HIS se simula: se recibe un recurso FHIR 'Encounter' (hospitalización)
y SIGED admite al paciente en la cama indicada en 'location'. En el piloto, este mismo
conector se apunta al servidor FHIR de la clínica (o a un servidor HAPI FHIR que traduzca
desde el HIS), sin cambiar el resto de la plataforma.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import servicios
from .db import get_db
from .estados import TransicionInvalida
from .models import Cama

router = APIRouter(prefix="/fhir", tags=["Integración HIS (FHIR)"])

TIPOS = {"EMER": "urgencias", "ELECTIVE": "programado", "R": "remision", "ICU": "uci"}


@router.post("/Encounter", summary="Recibe una hospitalización en formato FHIR R4")
def recibir_encounter(encounter: dict, db: Session = Depends(get_db)):
    if encounter.get("resourceType") != "Encounter":
        raise HTTPException(400, "Se esperaba un recurso FHIR de tipo Encounter")
    try:
        cama_cod = encounter["location"][0]["location"]["display"]
        cie10 = encounter["reasonCode"][0]["coding"][0]["code"]
    except (KeyError, IndexError):
        raise HTTPException(400, "El Encounter debe traer location[0].location.display y reasonCode[0].coding[0].code")
    ext = {e["url"].split("/")[-1]: e for e in encounter.get("extension", [])}
    cama = db.scalar(select(Cama).where(Cama.codigo == cama_cod))
    if not cama:
        raise HTTPException(404, f"Cama {cama_cod} no existe")
    datos = {
        "edad": ext.get("edad", {}).get("valueInteger", 50),
        "diagnostico_cie10": cie10,
        "severidad": ext.get("severidad", {}).get("valueInteger", 2),
        "tipo_ingreso": TIPOS.get(encounter.get("priority", {}).get("coding", [{}])[0].get("code", "EMER"), "urgencias"),
        "procedimiento_quirurgico": ext.get("procedimiento-quirurgico", {}).get("valueInteger", 0),
    }
    try:
        p = servicios.admitir(db, cama, datos, usuario="integracion.his", rol="admisiones", fuente="fhir")
    except TransicionInvalida as e:
        raise HTTPException(409, str(e))
    return {"paciente": p.codigo, "cama": cama.codigo, "prediccion": servicios.info_prediccion(p)}
