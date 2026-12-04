"""Envío de alertas por Telegram. Si no hay token configurado, solo se registran en el tablero."""
import logging

import httpx

from .config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHATS

log = logging.getLogger("siged.alertas")


def enviar_telegram(rol: str, mensaje: str) -> bool:
    chat = TELEGRAM_CHATS.get(rol) or TELEGRAM_CHATS.get("coordinacion")
    if not TELEGRAM_BOT_TOKEN or not chat:
        log.info("[alerta sin Telegram] %s: %s", rol, mensaje)
        return False
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": chat, "text": mensaje},
            timeout=10,
        )
        return r.status_code == 200
    except httpx.HTTPError as e:
        log.warning("No se pudo enviar la alerta por Telegram: %s", e)
        return False
