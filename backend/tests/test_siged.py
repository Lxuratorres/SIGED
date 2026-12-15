"""Pruebas automáticas de SIGED. Ejecutar desde la carpeta backend:  pytest -q"""
import os
import time
from datetime import datetime, timedelta

os.environ["DATABASE_URL"] = "sqlite:///./test_siged.db"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import prediccion
from app.auth import CUENTAS
from app.config import CLAVE_DEMO
from app.db import SessionLocal
from app.estados import TransicionInvalida, validar_transicion
from app import speko, telegram
from app.llamadas import clasificar
from app.main import app
from app.models import Cama
import seed


class ClientePorRol:
    """Envía cada petición con la sesión de una cuenta de demostración: la del 'rol' del cuerpo, o Coordinación."""

    def __init__(self):
        self.sesiones = {}

    def como(self, rol: str) -> TestClient:
        if rol not in self.sesiones:
            c = TestClient(app)
            correo = next(correo for correo, _, r in CUENTAS if r == rol)
            r = c.post("/api/auth/login", json={"correo": correo, "clave": CLAVE_DEMO})
            assert r.status_code == 200 and r.json()["rol"] == rol
            self.sesiones[rol] = c
        return self.sesiones[rol]

    def get(self, ruta, **kw):
        return self.como("coordinacion").get(ruta, **kw)

    def post(self, ruta, **kw):
        return self.como((kw.get("json") or {}).get("rol", "coordinacion")).post(ruta, **kw)


@pytest.fixture(scope="module")
def cliente():
    seed.main()
    with TestClient(app):
        yield ClientePorRol()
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
    propias = cliente.como("servicios_generales").get("/api/notificaciones").json()
    assert any(n["id"] == aid for n in propias)
    assert all(n["id"] != aid for n in cliente.como("facturacion").get("/api/notificaciones").json())
    # sin atender por más del tiempo de escalamiento: también le llega a Coordinación
    assert any(n["id"] == aid and n["escalada"] for n in cliente.como("coordinacion").get("/api/notificaciones").json())
    r = cliente.post(f"/api/alertas/{aid}/vista", json={"usuario": "prueba", "rol": "servicios_generales"})
    assert r.status_code == 200 and r.json()["vista_por"] == "servicios@siged.demo"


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


# ---------------------------------------------------------------- Inicio de sesión

def test_login_de_cada_rol(cliente):
    assert len(CUENTAS) == 7
    for correo, nombre, rol in CUENTAS:
        assert cliente.como(rol).get("/api/auth/yo").json() == {"usuario": correo, "nombre": nombre, "rol": rol}


def test_login_rechaza_datos_incorrectos_y_exige_sesion(cliente):
    c = TestClient(app)
    for correo, clave in (("medico@siged.demo", "otra"), ("nadie@siged.demo", CLAVE_DEMO)):
        r = c.post("/api/auth/login", json={"correo": correo, "clave": clave})
        assert r.status_code == 401 and r.json()["detail"] == "El correo o la contraseña no coinciden"
    for ruta in ("/api/camas", "/api/recorridos", "/api/reservas", "/api/notificaciones", "/api/auth/yo"):
        assert c.get(ruta).status_code == 401
    assert c.get("/api/salud").status_code == 200


def test_el_rol_sale_de_la_sesion_y_no_de_la_peticion(cliente):
    cama = next(c for c in cliente.get("/api/camas").json() if c["estado"] == "OCUPADA")
    # Enfermería no puede dar el alta aunque la petición diga que es médico
    r = cliente.como("enfermeria").post(f"/api/camas/{cama['id']}/estado", json={
        "usuario": "x", "rol": "medico", "estado_nuevo": "ALTA_MEDICA"})
    assert r.status_code == 409
    ruta = f"/api/pacientes/{cama['paciente']['id']}/evolucion"
    assert cliente.como("enfermeria").post(ruta, json={"evolucion": "estable"}).status_code == 403
    assert cliente.como("medico").post(ruta, json={"evolucion": "estable"}).status_code == 200


def test_cerrar_sesion_invalida_el_token(cliente):
    c = TestClient(app)
    c.post("/api/auth/login", json={"correo": " Medico@SIGED.demo ", "clave": CLAVE_DEMO})
    token = c.cookies["siged_sesion"]
    assert c.get("/api/camas").status_code == 200
    c.post("/api/auth/salir")
    assert TestClient(app, cookies={"siged_sesion": token}).get("/api/camas").status_code == 401


# ------------------------------------------------------------------ Escáner móvil

@pytest.fixture
def sin_espera(monkeypatch):
    monkeypatch.setattr("app.servicios.ESPERA_RELECTURA_SEG", 0)


def escanear(cliente, tag, **extra):
    return cliente.post("/api/lecturas", json={"tag": tag, **extra})


def test_escaner_recorre_toda_la_ruta_y_libera_la_tarjeta(cliente, sin_espera):
    uid = "04:a2:1b:ff:10"
    puntos, codigos = [], set()
    for _ in range(8):
        r = escanear(cliente, uid).json()
        puntos.append(r["registro"]["punto"])
        codigos.add(r["paciente"]["codigo"])
    assert puntos == ["PORTERIA", "ADMISION", "PREQUIRURGICO", "QUIROFANO", "RECUPERACION",
                      "ALTA_MEDICA", "FACTURACION", "SALIDA"]
    assert len(codigos) == 1 and r["terminado"]
    # La tarjeta queda libre: la siguiente lectura recibe a otro paciente en Portería
    otro = escanear(cliente, uid).json()
    assert otro["registro"] == {"punto": "PORTERIA", "nuevo": True, "repetida": False}
    assert otro["paciente"]["codigo"] not in codigos
    # El paciente aparece en la pantalla inicial, y su código sirve igual que la tarjeta
    codigo = otro["paciente"]["codigo"]
    assert codigo in [x["paciente"]["codigo"] for x in cliente.get("/api/recorridos").json()]
    assert escanear(cliente, codigo.lower()).json()["registro"]["punto"] == "ADMISION"


def test_escaner_en_hospitalizacion_mueve_la_cama(cliente, sin_espera):
    uid = "TARJETA-HOSP"
    with SessionLocal() as db:   # una cama libre, sin depender de las pruebas anteriores
        cama = db.scalar(select(Cama).where(Cama.paciente_id.is_(None)))
        cama.estado, cama.reserva_id = "DISPONIBLE", None
        db.commit()
    for _ in range(3):
        r = escanear(cliente, uid, ruta="hospitalizacion").json()
    assert r["registro"]["punto"] == "HABITACION" and r["paciente"]["cama"]
    estado = lambda: next(c for c in cliente.get("/api/camas").json() if c["codigo"] == r["paciente"]["cama"])["estado"]
    assert estado() == "OCUPADA"
    vistos = []
    for _ in range(3):
        assert escanear(cliente, uid).status_code == 200
        vistos.append(estado())
    assert vistos == ["ALTA_MEDICA", "FACTURADA", "PACIENTE_SALIO"]


def test_escaner_no_avanza_si_la_manilla_se_lee_dos_veces_seguidas(cliente, monkeypatch):
    monkeypatch.setattr("app.servicios.ESPERA_RELECTURA_SEG", 60)
    assert escanear(cliente, "DOBLE-01").json()["registro"]["nuevo"]
    assert escanear(cliente, "DOBLE-01").json()["registro"] == {"punto": "PORTERIA", "nuevo": False, "repetida": True}


def test_escaner_rechaza_codigo_inexistente_y_exige_sesion(cliente):
    assert escanear(cliente, "P-9999").status_code == 404
    assert TestClient(app).post("/api/lecturas", json={"tag": "SIN-SESION"}).status_code == 401


def test_qr_movil_y_camara_fija(cliente, sin_espera):
    codigo = escanear(cliente, "TARJETA-QR").json()["paciente"]["codigo"]
    r = escanear(cliente, codigo, medio="qr").json()
    assert r["registro"]["punto"] == "ADMISION" and r["ultima_fuente"] == "qr"
    # La cámara fija dice dónde está el paciente; verlo otra vez, o en un punto anterior, no cambia nada
    camara = lambda punto: escanear(cliente, codigo, lector=f"CAM-{punto}")
    assert camara("QUIROFANO").json()["registro"] == {"punto": "QUIROFANO", "nuevo": False, "repetida": False}
    for punto in ("QUIROFANO", "PORTERIA"):
        assert camara(punto).json()["registro"] == {"punto": "QUIROFANO", "nuevo": False, "repetida": True}
    assert camara("HABITACION").status_code == 409   # no es parte de su ruta


# ------------------------------------------------------------------ Llamada al encargado

@pytest.mark.parametrize("respuesta, causa", [
    ("Falta la autorización de la EPS", "autorizacion"),
    ("El médico no ha firmado la epicrisis, falta la firma", "documentos"),
    ("Estoy sola en el turno", "personal"),
    ("La familia no ha venido a recogerlo", "transporte"),
    ("No sé, estoy averiguando", "otra"),
])
def test_clasificar_causa(respuesta, causa):
    assert clasificar(respuesta) == causa


def test_llamada_al_encargado(cliente):
    with SessionLocal() as db:
        cama = db.scalar(select(Cama).order_by(Cama.codigo))
        cama.estado, cama.estado_desde = "ALTA_MEDICA", datetime.now() - timedelta(minutes=150)
        db.commit()
        codigo = cama.codigo
    cliente.post("/api/alertas/revisar")
    buscar = lambda: next(a for a in cliente.get("/api/alertas").json() if a["cama"] == codigo)
    ruta = f"/api/alertas/{buscar()['id']}/llamada"
    assert cliente.como("admisiones").post(ruta).status_code == 403
    ll = cliente.post(ruta).json()
    assert codigo in ll["pregunta"] and "2 horas y 30 minutos" in ll["pregunta"] and "P-0" not in ll["pregunta"]
    assert buscar()["llamada"] is None   # todavía no ha respondido
    r = cliente.post(f"/api/llamadas/{ll['id']}/respuesta", json={"respuesta": "Falta la autorización de la EPS"}).json()
    assert r["causa"] == "Autorización de la EPS pendiente" and "antes del alta" in r["recomendacion"]
    assert cliente.post(f"/api/llamadas/{ll['id']}/respuesta", json={"respuesta": "otra vez"}).status_code == 409
    assert buscar()["llamada"]["causa"] == r["causa"]
    assert cliente.get("/api/llamadas/causas").json()[0]["veces"] == 1


def alerta_facturacion(cliente):
    return next(a for a in cliente.get("/api/alertas").json() if a["responsable"] == "facturacion")


def test_si_no_contesta_responde_desde_las_alertas(cliente):
    alerta = alerta_facturacion(cliente)
    for _ in range(2):   # llamar otra vez no duplica la pregunta
        ll = cliente.post(f"/api/alertas/{alerta['id']}/llamada").json()
        assert cliente.post(f"/api/llamadas/{ll['id']}/pendiente").status_code == 200
    assert alerta_facturacion(cliente)["espera_respuesta"]
    area, otra = cliente.como("facturacion"), cliente.como("enfermeria")
    preguntas = area.get("/api/preguntas").json()
    assert [(p["id"], p["cama"]) for p in preguntas] == [(ll["id"], alerta["cama"])]
    assert otra.get("/api/preguntas").json() == []
    ruta, cuerpo = f"/api/preguntas/{ll['id']}/respuesta", {"respuesta": "El médico no ha firmado la epicrisis"}
    assert otra.post(ruta, json=cuerpo).status_code == 403
    assert area.post(ruta, json=cuerpo).json()["causa"] == "Documentos o firmas incompletos"
    assert area.get("/api/preguntas").json() == [] and area.post(ruta, json=cuerpo).status_code == 404
    final = alerta_facturacion(cliente)
    assert not final["espera_respuesta"] and final["llamada"]["causa"] == "Documentos o firmas incompletos"


class SpekoFalso:
    """Imita la API de Speko: cada elemento de 'guiones' es lo que dice la persona en un intento."""

    def __init__(self, guiones, buzon=False, fin=None, despedida="Gracias, queda registrado."):
        self.guiones, self.buzon, self.marcadas, self.fin, self.despedida = guiones, buzon, [], fin or {}, despedida

    def __call__(self, metodo, ruta, **datos):
        if ruta == "/v1/sessions/phone":
            self.marcadas.append(datos)
            return {"sessionId": "s", "status": "dialing"}
        dicho = self.guiones[len(self.marcadas) - 1]
        return {"ended_at": "x", **self.fin, "report": {"voicemail": {"detected": self.buzon}},
                "transcript": {"entries": [{"source": "agent", "text": "Hola"}] + [{"source": "user", "text": t} for t in dicho]
                                       + [{"source": "agent", "text": self.despedida}] * bool(dicho)}}


@pytest.mark.parametrize("guiones, buzon, intentos, fase, marcadas", [
    ([["Aló", "Falta la autorización de la EPS"]], False, 1, "terminada", 1),
    ([[], ["Falta la firma"]], False, 3, "terminada", 2),
    ([[], []], False, 2, "pendiente", 2),
    ([["Ahora no puedo hablar"]], False, 1, "pendiente", 1),
    ([["Deje su mensaje después del tono"]], True, 1, "pendiente", 1),
])
def test_llamada_real(cliente, monkeypatch, guiones, buzon, intentos, fase, marcadas):
    falso = SpekoFalso(guiones, buzon)
    for nombre, valor in {"api": falso, "SPEKO_API_KEY": "k", "SPEKO_TELEFONO": "+573000000000",
                          "CADA_SEG": 0, "PAUSA_REINTENTO_SEG": 0}.items():
        monkeypatch.setattr(speko, nombre, valor)
    cliente.post("/api/llamadas/ajustes", json={"intentos": intentos})
    ll = cliente.post(f"/api/alertas/{alerta_facturacion(cliente)['id']}/llamada?real=true").json()
    for _ in range(200):
        s = cliente.get(f"/api/llamadas/{ll['id']}/seguimiento").json()
        if s["fase"] not in ("marcando", "en_llamada"):
            break
        time.sleep(0.02)
    assert s["fase"] == fase and len(falso.marcadas) == marcadas
    assert falso.marcadas[0]["firstMessage"] == ll["pregunta"]
    assert alerta_facturacion(cliente)["espera_respuesta"] == (fase == "pendiente")


def test_llamada_real_agente_deja_pendiente(cliente, monkeypatch):
    """Si el agente avisa que deja la pregunta en las alertas, queda pendiente aunque la frase de la persona no se reconozca."""
    falso = SpekoFalso([["Estoy en una reunión"]],
                       despedida="Está bien. Le dejo la pregunta en las alertas de SIGED para que responda cuando tenga tiempo.")
    for nombre, valor in {"api": falso, "SPEKO_API_KEY": "k", "SPEKO_TELEFONO": "+573000000000", "CADA_SEG": 0}.items():
        monkeypatch.setattr(speko, nombre, valor)
    cliente.post("/api/llamadas/ajustes", json={"intentos": 1})
    ll = cliente.post(f"/api/alertas/{alerta_facturacion(cliente)['id']}/llamada?real=true").json()
    for _ in range(200):
        s = cliente.get(f"/api/llamadas/{ll['id']}/seguimiento").json()
        if s["fase"] not in ("marcando", "en_llamada"):
            break
        time.sleep(0.02)
    assert s["fase"] == "pendiente" and "ocupado" not in s
    assert alerta_facturacion(cliente)["espera_respuesta"]


@pytest.mark.parametrize("motivo, fase", [
    ("sip_carrier_rejected", "error"), ("provider_failed", "error"), ("sip_busy", "pendiente"), ("sip_declined", "pendiente"),
])
def test_llamada_real_fallida(cliente, monkeypatch, motivo, fase):
    """Una falla de la línea se muestra como error; no se le atribuye al encargado."""
    falso = SpekoFalso([[]], fin={"status": "failed", "end_reason": motivo})
    for nombre, valor in {"api": falso, "SPEKO_API_KEY": "k", "SPEKO_TELEFONO": "+573000000000", "CADA_SEG": 0}.items():
        monkeypatch.setattr(speko, nombre, valor)
    cliente.post("/api/llamadas/ajustes", json={"intentos": 1})
    ll = cliente.post(f"/api/alertas/{alerta_facturacion(cliente)['id']}/llamada?real=true").json()
    for _ in range(200):
        s = cliente.get(f"/api/llamadas/{ll['id']}/seguimiento").json()
        if s["fase"] not in ("marcando", "en_llamada"):
            break
        time.sleep(0.02)
    assert s["fase"] == fase and bool(s["error"]) == (fase == "error")


def test_llamada_real_sin_configurar(cliente):
    cliente.post("/api/llamadas/ajustes", json={"intentos": 1})
    assert cliente.get("/api/llamadas/ajustes").json()["celular"] is None
    assert cliente.post(f"/api/alertas/{alerta_facturacion(cliente)['id']}/llamada?real=true").status_code == 409


def test_conectar_telegram(cliente, monkeypatch):
    monkeypatch.setattr(telegram, "api", lambda metodo, **d: {"username": "siged_bot", "message_id": 1})
    area = cliente.como("facturacion")
    codigo = area.post("/api/telegram/enlace").json()["url"].split("start=")[1]
    for texto, conectado in (("/start inventado", False), (f"/start {codigo}", True)):
        with SessionLocal() as db:
            telegram.recibir(db, {"chat": {"id": 555, "type": "private"}, "text": texto})
        assert area.get("/api/telegram").json()["conectado"] == conectado


def test_intentos_de_llamada(cliente):
    ruta = "/api/llamadas/ajustes"
    assert cliente.get(ruta).json()["intentos"] == 1
    assert cliente.como("facturacion").post(ruta, json={"intentos": 3}).status_code == 403
    assert cliente.post(ruta, json={"intentos": 0}).status_code == 422
    assert cliente.post(ruta, json={"intentos": 3}).status_code == 200
    alerta = next(a for a in cliente.get("/api/alertas").json() if a["responsable"] == "facturacion")
    assert cliente.post(f"/api/alertas/{alerta['id']}/llamada").json()["intentos"] == 3
