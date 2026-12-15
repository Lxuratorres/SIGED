"""Llamada telefónica real con Speko (agente de voz con IA).

SIGED pide la llamada, la sigue hasta que termina y guarda lo que dijo el encargado. Todo el
seguimiento ocurre aquí: si se cierra la ventana del tablero, la respuesta igual queda registrada.
"""
import logging
import threading
import time

import httpx

from . import llamadas
from .config import SPEKO_AGENTE, SPEKO_API_KEY, SPEKO_TELEFONO
from .db import SessionLocal
from .models import Alerta, Llamada

log = logging.getLogger("siged.speko")

URL = "https://api.speko.dev"
TIMBRE_SEG = 25           # cuánto timbra antes de contar como no contestada
MAXIMO_SEG = 100          # corte de seguridad de la conversación
CADA_SEG = 1.5
ESPERA_INFORME_SEG = 12   # al colgar, Speko tarda un poco en decir si contestó un buzón
PAUSA_REINTENTO_SEG = 5
NO_CONTESTO = {"sip_no_answer", "sip_busy", "sip_declined"}   # el celular sonó o estaba ocupado: no es una falla
DEJA_PENDIENTE = "en las alertas de siged"   # frase con la que el agente avisa que la persona no puede hablar

_una_a_la_vez = threading.Lock()
_seguimiento: dict[int, dict] = {}   # llamada -> lo que muestra el tablero mientras ocurre


class ErrorSpeko(Exception):
    pass


def configurado() -> bool:
    return bool(SPEKO_API_KEY and SPEKO_TELEFONO)


def api(metodo: str, ruta: str, **datos) -> dict:
    try:
        r = httpx.request(metodo, URL + ruta, json=datos if metodo == "POST" else None, timeout=20,
                          headers={"Authorization": f"Bearer {SPEKO_API_KEY}"})
    except httpx.HTTPError:
        raise ErrorSpeko("No hay conexión con Speko") from None
    try:
        cuerpo = r.json()
    except ValueError:
        cuerpo = {}
    if r.status_code == 401:
        raise ErrorSpeko("Speko no aceptó la clave. Revisa SPEKO_API_KEY")
    if r.is_error:
        detalle = cuerpo.get("error") or cuerpo.get("message") or r.status_code
        if isinstance(detalle, dict):
            detalle = detalle.get("message") or detalle.get("code")
        raise ErrorSpeko(f"Speko rechazó la llamada: {detalle}")
    return cuerpo


def llamar(llamada_id: int, pregunta: str, intentos: int) -> None:
    """Empieza la llamada en segundo plano. Solo puede haber una a la vez."""
    if not _una_a_la_vez.acquire(blocking=False):
        raise ErrorSpeko("Ya hay una llamada en curso")
    _seguimiento[llamada_id] = {"fase": "marcando", "intento": 1, "intentos": intentos, "dialogo": [],
                                "error": None, "resultado": None, "sesion": None, "colgar": False, "ocupado": False}
    threading.Thread(target=_seguir, args=(llamada_id, pregunta, intentos), daemon=True).start()


def estado(llamada_id: int) -> dict | None:
    s = _seguimiento.get(llamada_id)
    return s and {k: v for k, v in s.items() if k not in ("sesion", "colgar", "ocupado")}


def colgar(llamada_id: int) -> None:
    s = _seguimiento.get(llamada_id)
    if s and s["fase"] in ("marcando", "en_llamada"):
        s["colgar"] = True


def _seguir(llamada_id: int, pregunta: str, intentos: int) -> None:
    s = _seguimiento[llamada_id]
    try:
        for intento in range(1, intentos + 1):
            s.update(fase="marcando", intento=intento, dialogo=[])
            texto = _un_intento(s, pregunta)
            if texto or s["colgar"]:
                break
            if intento < intentos:
                time.sleep(PAUSA_REINTENTO_SEG)
        with SessionLocal() as db:
            llamada = db.get(Llamada, llamada_id)
            if texto and not s["ocupado"] and not llamadas.no_puede_hablar(texto):
                s["resultado"] = llamadas.responder(db, llamada, texto[:1000])
                s["fase"] = "terminada"
            elif s["colgar"] and not texto:
                s["fase"] = "cancelada"
            else:
                llamadas.dejar_pendiente(db, llamada, db.get(Alerta, llamada.alerta_id))
                s["fase"] = "pendiente"
    except (ErrorSpeko, ValueError) as e:
        s.update(fase="error", error=str(e))
    except Exception:
        log.exception("Falló el seguimiento de la llamada")
        s.update(fase="error", error="No se pudo completar la llamada")
    finally:
        _una_a_la_vez.release()


def _un_intento(s: dict, pregunta: str) -> str:
    """Marca una vez y espera a que termine. Devuelve lo que dijo la persona; vacío si no contestó."""
    if s["colgar"]:
        return ""
    r = api("POST", "/v1/sessions/phone", to=SPEKO_TELEFONO, agentId=SPEKO_AGENTE, firstMessage=pregunta,
            ringTimeoutSeconds=TIMBRE_SEG, maxDurationSeconds=MAXIMO_SEG)
    if r.get("status") == "dialing-stub":
        raise ErrorSpeko("Tu cuenta de Speko todavía no tiene telefonía activa")
    s["sesion"] = r["sessionId"]
    limite = time.monotonic() + TIMBRE_SEG + MAXIMO_SEG + 60
    fin = None
    pidio_colgar = False
    fallos = 0
    while time.monotonic() < limite:
        time.sleep(CADA_SEG)
        if s["colgar"] and not pidio_colgar:
            pidio_colgar = True
            try:
                api("POST", f"/v1/calls/{s['sesion']}/end")
            except ErrorSpeko as e:
                log.warning("No se pudo colgar: %s", e)
        try:
            c = api("GET", f"/v1/calls/{s['sesion']}")
            fallos = 0
        except ErrorSpeko:
            fallos += 1
            if fallos >= 5:   # un corte breve de internet no debe perder la llamada
                raise
            continue
        turnos = [t for t in (c.get("transcript") or {}).get("entries", [])
                  if t["source"] in ("user", "agent") and t["text"].strip()]
        s["dialogo"] = [{"quien": "encargado" if t["source"] == "user" else "siged", "texto": t["text"]} for t in turnos]
        if turnos:
            s["fase"] = "en_llamada"
        if not c.get("ended_at"):
            continue
        fin = fin or time.monotonic()
        informe = c.get("report")
        if not informe and time.monotonic() - fin < ESPERA_INFORME_SEG:
            continue
        if ((informe or {}).get("voicemail") or {}).get("detected"):
            return ""   # contestó el buzón de voz, no una persona
        dicho = " ".join(t["text"].strip() for t in turnos if t["source"] == "user")
        # el agente decide cuándo la persona no puede hablar: si se lo dijo, SIGED deja la pregunta pendiente
        s["ocupado"] = any(DEJA_PENDIENTE in t["text"].lower() for t in turnos if t["source"] == "agent")
        motivo = c.get("end_reason")
        if c.get("status") == "failed" and not dicho and not s["colgar"] and motivo not in NO_CONTESTO:
            raise ErrorSpeko(f"La llamada no se pudo conectar ({motivo or 'sin detalle'}). Continúa por el navegador")
        return dicho
    raise ErrorSpeko("La llamada tardó demasiado en terminar")
