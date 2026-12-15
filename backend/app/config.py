"""Configuración de SIGED leída desde variables de entorno (.env)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./siged.db")

# Notificaciones propias de SIGED: si una alerta no se atiende en estos minutos,
# también se avisa a Coordinación de hospitalización (escalamiento).
ESCALAMIENTO_MINUTOS = int(os.getenv("ESCALAMIENTO_MINUTOS", "30"))

# Factor de tiempo para la demo: 1 = tiempo real. 60 = cada minuto de SLA dura 1 segundo.
DEMO_TIME_FACTOR = float(os.getenv("DEMO_TIME_FACTOR", "1"))

# Escáner de manillas: si la misma manilla se lee otra vez antes de estos segundos, se toma como
# la misma lectura y el paciente no avanza (evita saltarse un paso por acercarla dos veces).
ESPERA_RELECTURA_SEG = float(os.getenv("ESPERA_RELECTURA_SEG", "2"))

# Cada cuántos segundos se revisan los tiempos máximos (SLA)
SLA_CHECK_SECONDS = int(os.getenv("SLA_CHECK_SECONDS", "15"))

MODEL_PATH = os.getenv("MODEL_PATH", os.path.join(os.path.dirname(__file__), "..", "ml", "modelo_estancia.joblib"))

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")

# Llamada real al celular con Speko. Sin clave o sin número, solo hay llamada simulada.
SPEKO_API_KEY = os.getenv("SPEKO_API_KEY", "").strip()
SPEKO_TELEFONO = os.getenv("SPEKO_TELEFONO", "").replace(" ", "")   # con indicativo: +573001234567
SPEKO_AGENTE = os.getenv("SPEKO_AGENTE", "agent_755f3c1c7e7e4954").strip()

# Bot de Telegram para responder por escrito cuando no se puede hablar. Vacío: desactivado.
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

# Inicio de sesión: cuentas ficticias (una por rol) para la demostración. En el piloto: CUENTAS_DEMO=0
CUENTAS_DEMO = os.getenv("CUENTAS_DEMO", "1") == "1"
CLAVE_DEMO = os.getenv("CLAVE_DEMO", "Siged2026")
SESION_HORAS = int(os.getenv("SESION_HORAS", "12"))
# 1 cuando SIGED se sirva por HTTPS: la cookie de sesión solo viaja cifrada
COOKIE_SEGURA = os.getenv("COOKIE_SEGURA", "0") == "1"
