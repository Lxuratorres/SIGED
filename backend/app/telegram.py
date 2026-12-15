"""Bot de Telegram: si el encargado no puede hablar, recibe la pregunta por escrito y responde cuando
tenga tiempo. SIGED consulta los mensajes nuevos, así que no necesita una dirección pública.

Cada persona conecta su Telegram desde su propia sesión de SIGED (enlace de un solo uso). El mensaje
lleva la cama y la tarea pendiente, nunca datos del paciente.
"""
import asyncio
import logging
import secrets
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import llamadas
from .auth import cuenta_actual
from .config import TELEGRAM_BOT_TOKEN
from .db import SessionLocal, get_db
from .models import ChatTelegram, Cuenta, Llamada, SolicitudTelegram

log = logging.getLogger("siged.telegram")
logging.getLogger("httpx").setLevel(logging.WARNING)   # sus registros mostrarían el token del bot

ENLACE_SEG = 15 * 60
_enlaces: dict[str, tuple[int, float]] = {}   # código de un solo uso -> (cuenta, vence)


class ErrorTelegram(Exception):
    pass


def _url(metodo: str) -> str:
    return f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{metodo}"


def api(metodo: str, **datos):
    if not TELEGRAM_BOT_TOKEN:
        raise ErrorTelegram("El bot de Telegram no está configurado (falta TELEGRAM_BOT_TOKEN)")
    try:
        r = httpx.post(_url(metodo), json=datos, timeout=10).json()
    except (httpx.HTTPError, ValueError):
        raise ErrorTelegram("No hay conexión con Telegram") from None
    if not r.get("ok"):
        raise ErrorTelegram(f"Telegram rechazó el mensaje: {r.get('description', 'sin detalle')}")
    return r["result"]


def preguntar(db: Session, llamada: Llamada, pregunta: str, rol: str) -> None:
    """Envía la pregunta al Telegram del encargado y deja la llamada en espera de su respuesta."""
    if llamada.fin:
        raise ErrorTelegram("Esta llamada ya terminó")
    if db.get(SolicitudTelegram, llamada.id):
        return
    if not TELEGRAM_BOT_TOKEN:
        raise ErrorTelegram("El bot de Telegram no está configurado (falta TELEGRAM_BOT_TOKEN)")
    chat = db.scalar(select(ChatTelegram).join(Cuenta, Cuenta.id == ChatTelegram.cuenta_id)
                     .where(Cuenta.rol == rol, Cuenta.activa))
    if not chat:
        raise ErrorTelegram("El encargado todavía no ha conectado su Telegram")
    m = api("sendMessage", chat_id=chat.chat_id, reply_markup={"force_reply": True},
            text=f"{pregunta}\n\nResponde a este mensaje cuando tengas tiempo.")
    db.add(SolicitudTelegram(llamada_id=llamada.id, chat_id=chat.chat_id, mensaje_id=m["message_id"]))
    db.commit()


def recibir(db: Session, mensaje: dict) -> None:
    """Procesa un mensaje que llegó al bot: conexión de una cuenta o respuesta a una pregunta."""
    chat, texto = str(mensaje["chat"]["id"]), (mensaje.get("text") or "").strip()
    if mensaje["chat"].get("type") != "private":
        return
    if texto.startswith("/start"):
        cuenta_id, vence = _enlaces.pop(texto[6:].strip(), (None, 0))
        if not cuenta_id or vence < time.time():
            api("sendMessage", chat_id=chat, text="Para conectarte, abre SIGED, toca la campana y elige Conectar mi Telegram.")
            return
        fila = db.get(ChatTelegram, cuenta_id) or ChatTelegram(cuenta_id=cuenta_id)
        fila.chat_id = chat
        db.add(fila)
        db.commit()
        api("sendMessage", chat_id=chat, text="Listo, tu Telegram quedó conectado con SIGED.")
        return

    # Solo se aceptan respuestas del mismo chat al que se le preguntó
    pendientes = list(db.scalars(select(SolicitudTelegram).join(Llamada, Llamada.id == SolicitudTelegram.llamada_id)
                                 .where(SolicitudTelegram.chat_id == chat, Llamada.fin.is_(None))))
    citado = (mensaje.get("reply_to_message") or {}).get("message_id")
    elegida = next((s for s in pendientes if s.mensaje_id == citado), None)
    if not elegida and not citado and len(pendientes) == 1:
        elegida = pendientes[0]
    if not elegida:
        aviso = ("Tienes varias preguntas pendientes. Mantén presionada la que quieres contestar y elige Responder."
                 if pendientes else "No tienes preguntas pendientes.")
        api("sendMessage", chat_id=chat, text=aviso)
        return
    if len(texto) < 2:
        api("sendMessage", chat_id=chat, text="Por ahora solo puedo leer texto. Escríbeme qué sucedió.")
        return
    r = llamadas.responder(db, db.get(Llamada, elegida.llamada_id), texto[:1000])
    api("sendMessage", chat_id=chat, text=f"{r['despedida']}\n\nCausa: {r['causa']}\nRecomendación: {r['recomendacion']}")


async def escuchar() -> None:
    """Consulta los mensajes nuevos del bot mientras SIGED está encendido."""
    if not TELEGRAM_BOT_TOKEN:
        return
    siguiente = 0
    async with httpx.AsyncClient(timeout=35) as cliente:
        while True:
            try:
                r = (await cliente.get(_url("getUpdates"), params={"timeout": 25, "offset": siguiente})).json()
                if not r.get("ok"):
                    log.warning("Telegram: %s", r.get("description"))
                    await asyncio.sleep(10)
                    continue
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(5)
                continue
            for u in r["result"]:
                siguiente = u["update_id"] + 1
                if "message" in u:
                    await asyncio.to_thread(_procesar, u["message"])


def _procesar(mensaje: dict) -> None:
    with SessionLocal() as db:
        try:
            recibir(db, mensaje)
        except (ErrorTelegram, ValueError) as e:
            log.warning("Telegram: %s", e)
        except Exception:
            log.exception("No se pudo procesar un mensaje de Telegram")


router = APIRouter(prefix="/api/telegram", tags=["Telegram"])


@router.get("", summary="Si hay bot configurado y si mi cuenta está conectada")
def estado(cuenta: Cuenta = Depends(cuenta_actual), db: Session = Depends(get_db)):
    return {"configurado": bool(TELEGRAM_BOT_TOKEN), "conectado": db.get(ChatTelegram, cuenta.id) is not None}


@router.post("/enlace", summary="Enlace de un solo uso para conectar mi Telegram")
def enlace(cuenta: Cuenta = Depends(cuenta_actual)):
    try:
        bot = api("getMe")["username"]
    except ErrorTelegram as e:
        raise HTTPException(503, str(e))
    codigo = secrets.token_urlsafe(16)
    _enlaces[codigo] = (cuenta.id, time.time() + ENLACE_SEG)
    return {"url": f"https://t.me/{bot}?start={codigo}"}
