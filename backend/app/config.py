"""Configuración de SIGED leída desde variables de entorno (.env)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./siged.db")

# Notificaciones propias de SIGED: si una alerta no se atiende en estos minutos,
# también se avisa a Coordinación de hospitalización (escalamiento).
ESCALAMIENTO_MINUTOS = int(os.getenv("ESCALAMIENTO_MINUTOS", "30"))

# Factor de tiempo para la demo: 1 = tiempo real. 60 = cada minuto de SLA dura 1 segundo.
DEMO_TIME_FACTOR = float(os.getenv("DEMO_TIME_FACTOR", "1"))

# Cada cuántos segundos se revisan los tiempos máximos (SLA)
SLA_CHECK_SECONDS = int(os.getenv("SLA_CHECK_SECONDS", "15"))

MODEL_PATH = os.getenv("MODEL_PATH", os.path.join(os.path.dirname(__file__), "..", "ml", "modelo_estancia.joblib"))

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
