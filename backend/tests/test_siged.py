"""Pruebas automáticas de SIGED. Ejecutar desde la carpeta backend:  pytest -q"""
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_siged.db"

import pytest
from fastapi.testclient import TestClient

from app import prediccion
from app.estados import TransicionInvalida, validar_transicion
from app.main import app
import seed


@pytest.fixture(scope="module")
def cliente():
    seed.main()
    with TestClient(app) as c:
        yield c
    if os.path.exists("test_siged.db"):
        os.remove("test_siged.db")


def test_transicion_valida_y_rol():
    validar_transicion("ALTA_MEDICA", "FACTURADA", "facturacion")
    with pytest.raises(TransicionInvalida):
        validar_transicion("ALTA_MEDICA", "DISPONIBLE", "coordinacion")  # se salta pasos
    with pytest.raises(TransicionInvalida):
        validar_transicion("ALTA_MEDICA", "FACTURADA", "enfermeria")  # rol equivocado


def test_prediccion_en_rango():
    p50, p80 = prediccion.predecir_total(70, "Cardiovascular", 3, "urgencias", 0)
    assert 1 < p50 < p80 < 30
    r50, r80 = prediccion.ajustar(p50, p80, dias_transcurridos=p50 + 2, evolucion="estable")
    assert r50 >= 0.5 and r80 > r50  # si ya superó la mediana, el estimado se corre
    assert prediccion.ajustar(p50, p80, 1, "alta_probable_24_48") == (1.0, 2.0)
    assert prediccion.prob_egreso_antes(1.0, 2.0, 24) == 0.5


def test_ciclo_completo_de_una_cama(cliente):
    camas = cliente.get("/api/camas").json()
    cama = next(c for c in camas if c["estado"] == "ALTA_MEDICA")
    pasos = [("FACTURADA", "facturacion"), ("PACIENTE_SALIO", "enfermeria"),
             ("LIMPIEZA", "servicios_generales"), ("ALISTAMIENTO", "mantenimiento"),
             ("DISPONIBLE", "mantenimiento")]
    for estado, rol in pasos:
        r = cliente.post(f"/api/camas/{cama['id']}/estado", json={"usuario": "prueba", "rol": rol, "estado_nuevo": estado})
        assert r.status_code == 200, r.text
    hist = cliente.get(f"/api/camas/{cama['id']}/historial").json()
    assert hist[0]["a"] == "Disponible" and hist[0]["rol"] == "mantenimiento"


def test_alerta_sla(cliente):
    cliente.post("/api/alertas/revisar")
    # La cama en Alta médica del seed ya fue liberada en la prueba anterior y su alerta se cerró
    alertas = cliente.get("/api/alertas?abiertas=false").json()
    assert any(a["responsable"] == "facturacion" for a in alertas)


def test_ingreso_reserva_y_pronostico(cliente):
    disponible = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "DISPONIBLE")
    r = cliente.post(f"/api/camas/{disponible['id']}/ingreso", json={
        "usuario": "adm.perez", "rol": "admisiones", "edad": 64, "diagnostico_cie10": "J18.9",
        "severidad": 2, "tipo_ingreso": "urgencias", "procedimiento_quirurgico": 0})
    assert r.status_code == 200 and r.json()["prediccion"]["restantes_p80"] > 0
    reserva = cliente.get("/api/reservas").json()[0]
    assert cliente.post(f"/api/reservas/{reserva['id']}/asignar",
                        json={"usuario": "coord", "rol": "coordinacion"}).status_code == 200
    p24, p48 = cliente.get("/api/pronostico").json()
    assert p48["liberaciones_esperadas"] >= p24["liberaciones_esperadas"]


def test_fhir_encounter(cliente):
    cama = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "DISPONIBLE")
    enc = {"resourceType": "Encounter", "status": "in-progress",
           "priority": {"coding": [{"code": "EMER"}]},
           "reasonCode": [{"coding": [{"system": "http://hl7.org/fhir/sid/icd-10", "code": "I50.9"}]}],
           "location": [{"location": {"display": cama["codigo"]}}],
           "extension": [{"url": "https://siged.local/fhir/edad", "valueInteger": 77}]}
    r = cliente.post("/api/fhir/Encounter", json=enc)
    assert r.status_code == 200, r.text
    assert r.json()["cama"] == cama["codigo"]


# ---------------------------------------------------------------- Recorrido, captura automática y cuellos

def hl7(tipo: str, paciente: str, ubicacion: str = "", clase: str = "O") -> str:
    return "\r".join([
        f"MSH|^~\\&|HOSVITAL|MEDIHELP|SIGED|MEDIHELP|20261212080000||{tipo}|MSG0001|P|2.5",
        f"PID|1||{paciente}^^^MEDIHELP",
        f"PV1|1|{clase}|{ubicacion}",
    ])


def test_recorrido_de_cirugia_ambulatoria(cliente):
    r = cliente.post("/api/simulador/llegada", json={}).json()
    codigo = r["paciente"]["codigo"]
    assert r["punto_actual"] == "Llegada a portería" and r["pasos"][0]["fuente"] == "rfid"
    assert cliente.post("/api/hl7/v2", content=hl7("ADT^A04", codigo)).json()["punto"] == "ADMISION"
    for lector in ("BLE-PREQX-01", "BLE-QX-02", "BLE-QX-02", "BLE-REC-01"):  # una lectura repetida no duplica
        assert cliente.post("/api/lecturas", json={"tag": codigo, "lector": lector}).status_code == 200
    # Una antena de hospitalización no hace parte de esta ruta
    assert cliente.post("/api/lecturas", json={"tag": codigo, "lector": "BLE-HOSP-P3"}).status_code == 409
    assert cliente.post("/api/hl7/v2", content=hl7("ADT^A16", codigo)).status_code == 200
    assert cliente.post("/api/hl7/v2", content=hl7("DFT^P03", codigo)).status_code == 200
    fin = cliente.post("/api/lecturas", json={"tag": codigo, "lector": "RFID-PORTERIA-02"}).json()
    assert fin["terminado"] and all(p["estado"] == "hecho" for p in fin["pasos"])
    assert [p["punto"] for p in fin["pasos"]][3] == "QUIROFANO"


def test_el_his_y_las_antenas_mueven_la_cama(cliente):
    cama = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "OCUPADA")
    codigo = cama["paciente"]["codigo"]
    estado = lambda: next(c for c in cliente.get("/api/camas").json() if c["id"] == cama["id"])["estado"]
    cliente.post("/api/hl7/v2", content=hl7("ADT^A16", codigo, clase="I"))
    assert estado() == "ALTA_MEDICA"
    cliente.post("/api/hl7/v2", content=hl7("DFT^P03", codigo, clase="I"))
    assert estado() == "FACTURADA"
    cliente.post("/api/lecturas", json={"tag": codigo, "lector": "RFID-PORTERIA-02"})
    assert estado() == "PACIENTE_SALIO"
    hist = cliente.get(f"/api/camas/{cama['id']}/historial").json()
    assert hist[0]["rol"] == "sistema" and hist[0]["usuario"] == "auto.rfid"


def test_mensaje_hl7_invalido(cliente):
    assert cliente.post("/api/hl7/v2", content="esto no es HL7").status_code == 400
    assert cliente.post("/api/hl7/v2", content=hl7("ADT^A16", "P-9999")).status_code == 404


def test_trabajo_en_paralelo(cliente):
    cama = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "EGRESO_PROBABLE")
    pid = cama["paciente"]["id"]
    quien = {"usuario": "fact.gomez", "rol": "facturacion"}
    assert cliente.post(f"/api/pacientes/{pid}/prefactura",
                        json={"usuario": "enf", "rol": "enfermeria", "accion": "iniciar"}).status_code == 409
    assert cliente.post(f"/api/pacientes/{pid}/prefactura", json={**quien, "accion": "lista"}).status_code == 409
    assert cliente.post(f"/api/pacientes/{pid}/prefactura", json={**quien, "accion": "iniciar"}).status_code == 200
    assert cliente.post(f"/api/pacientes/{pid}/prefactura", json={**quien, "accion": "lista"}).json()["lista"]
    # Cuando el médico da el alta, la cuenta ya está lista: la cama no espera a facturación
    r = cliente.post(f"/api/camas/{cama['id']}/estado",
                     json={"usuario": "dr.ruiz", "rol": "medico", "estado_nuevo": "ALTA_MEDICA"})
    assert r.status_code == 200 and r.json()["estado"] == "FACTURADA"


def test_cuellos_de_botella(cliente):
    d = cliente.get("/api/cuellos").json()
    cuellos = [p for p in d["cama"]["pasos"] if p["cuello"]]
    assert len(cuellos) == 1 and cuellos[0]["clave"] == "ALTA_MEDICA"  # en los datos de ejemplo: facturación
    assert cuellos[0]["promedio_min"] > cuellos[0]["maximo_min"]
    assert set(d["recorrido"]) == {"hospitalizacion", "cirugia_ambulatoria"}
    assert all(p["casos"] > 0 for p in d["recorrido"]["cirugia_ambulatoria"]["pasos"])


def test_notificaciones_por_rol_y_vista(cliente):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import Alerta, Cama
    from app import servicios
    with SessionLocal() as db:
        cama = db.query(Cama).first()
        alerta = Alerta(cama_id=cama.id, estado="LIMPIEZA", rol_responsable="servicios_generales",
                        mensaje="SIGED - prueba", creada=datetime.now() - timedelta(days=1))
        db.add(alerta); db.commit(); aid = alerta.id
        servicios.escalar_alertas(db); db.commit()
    propias = cliente.get("/api/notificaciones?rol=servicios_generales").json()
    assert any(n["id"] == aid for n in propias)
    assert all(n["id"] != aid for n in cliente.get("/api/notificaciones?rol=facturacion").json())
    # sin atender por más del tiempo de escalamiento: también le llega a Coordinación
    assert any(n["id"] == aid and n["escalada"] for n in cliente.get("/api/notificaciones?rol=coordinacion").json())
    r = cliente.post(f"/api/alertas/{aid}/vista", json={"usuario": "prueba", "rol": "servicios_generales"})
    assert r.status_code == 200 and r.json()["vista_por"] == "prueba"


def test_reserva_con_paciente_medico_y_cama_elegida(cliente):
    cat = cliente.get("/api/reservas/catalogos").json()
    assert "quirofano_cama" in cat["recursos"] and cat["medicos"]
    r = cliente.post("/api/reservas", json={
        "tipo": "cirugia", "recurso": "quirofano_cama", "paciente_nombre": "Paciente Prueba",
        "paciente_documento": "CC 123456", "medico": cat["medicos"][0]["nombre"],
        "especialidad": cat["medicos"][0]["especialidad"], "fecha_requerida": "2026-12-20T07:00"})
    assert r.status_code == 200 and r.json()["referencia"].startswith("CX-2026-")
    reserva = next(x for x in cliente.get("/api/reservas").json() if x["id"] == r.json()["id"])
    assert reserva["recurso_nombre"] == "Quirófano + cama" and reserva["medico"]
    ocupada = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "OCUPADA")
    assert cliente.post(f"/api/reservas/{reserva['id']}/asignar",
                        json={"usuario": "coord", "rol": "coordinacion", "cama_id": ocupada["id"]}).status_code == 409
    camas = cliente.get("/api/camas").json()
    libre = next((c for c in camas if c["estado"] == "DISPONIBLE"), None)
    if libre is None:  # las pruebas anteriores ya usaron las camas libres: se termina un alistamiento
        libre = next(c for c in camas if c["estado"] == "ALISTAMIENTO")
        assert cliente.post(f"/api/camas/{libre['id']}/estado", json={
            "usuario": "mant", "rol": "mantenimiento", "estado_nuevo": "DISPONIBLE"}).status_code == 200
    asignada = cliente.post(f"/api/reservas/{reserva['id']}/asignar",
                            json={"usuario": "coord", "rol": "coordinacion", "cama_id": libre["id"]})
    assert asignada.status_code == 200 and asignada.json()["cama"] == libre["codigo"]


def test_tablero_cuellos(cliente):
    resumen = cliente.get("/api/cuellos").json()["resumen"]
    assert len(resumen["top"]) <= 3
    assert all(p["semaforo"] in ("verde", "amarillo", "rojo") for p in resumen["top"])
    excesos = [p["exceso_min"] for p in resumen["top"]]
    assert excesos == sorted(excesos, reverse=True)
    assert isinstance(resumen["minutos_perdidos_hoy"], int) and resumen["minutos_perdidos_hoy"] >= 0
