"""Configuración de SIGED leída desde variables de entorno (.env)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./siged.db")

# Bot de Telegram (opcional). Si no hay token, las alertas solo quedan en el tablero.
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
# Un chat por rol responsable. Ej: TELEGRAM_CHAT_FACTURACION=123456789
TELEGRAM_CHATS = {
    "facturacion": os.getenv("TELEGRAM_CHAT_FACTURACION", ""),
    "enfermeria": os.getenv("TELEGRAM_CHAT_ENFERMERIA", ""),
    "servicios_generales": os.getenv("TELEGRAM_CHAT_SERVICIOS_GENERALES", ""),
    "mantenimiento": os.getenv("TELEGRAM_CHAT_MANTENIMIENTO", ""),
    "coordinacion": os.getenv("TELEGRAM_CHAT_COORDINACION", ""),
}

# Factor de tiempo para la demo: 1 = tiempo real. 60 = cada minuto de SLA dura 1 segundo.
DEMO_TIME_FACTOR = float(os.getenv("DEMO_TIME_FACTOR", "1"))

# Cada cuántos segundos se revisan los tiempos máximos (SLA)
SLA_CHECK_SECONDS = int(os.getenv("SLA_CHECK_SECONDS", "15"))

MODEL_PATH = os.getenv("MODEL_PATH", os.path.join(os.path.dirname(__file__), "..", "ml", "modelo_estancia.joblib"))

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
