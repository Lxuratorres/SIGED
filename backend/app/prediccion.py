"""Predicción de estancia y probabilidad de egreso.

La IA da días TOTALES de estancia (P50 y P80). Aquí se ajusta a lo que ya lleva el
paciente y a la evolución que registra el médico. El médico siempre tiene la última palabra.
"""
import os
from datetime import datetime, timedelta

import joblib
import pandas as pd

from .config import MODEL_PATH

_modelo = None


def modelo():
    global _modelo
    if _modelo is None:
        if not os.path.exists(MODEL_PATH):
            # Si no existe, se entrena con datos sintéticos la primera vez
            from ml.entrenar import entrenar
            from ml.datos_sinteticos import generar
            entrenar(generar(), "datos sintéticos")
        _modelo = joblib.load(MODEL_PATH)
    return _modelo


def metricas() -> dict:
    return modelo()["metricas"]


def predecir_total(edad, grupo, severidad, tipo_ingreso, procedimiento) -> tuple[float, float]:
    fila = pd.DataFrame([{
        "edad": edad, "grupo_diagnostico": grupo, "severidad": severidad,
        "tipo_ingreso": tipo_ingreso, "procedimiento_quirurgico": procedimiento,
    }])
    m = modelo()
    p50 = float(m["p50"].predict(fila)[0])
    p80 = float(m["p80"].predict(fila)[0])
    p50 = max(p50, 0.5)
    return round(p50, 1), round(max(p80, p50 + 0.5), 1)


def ajustar(p50: float, p80: float, dias_transcurridos: float, evolucion: str) -> tuple[float, float]:
    """Devuelve días RESTANTES (r50, r80) según lo que ya lleva y la evolución."""
    margen = max(p80 - p50, 0.5)
    r50, r80 = p50 - dias_transcurridos, p80 - dias_transcurridos
    if r50 < 0.5:  # ya superó la mediana: se corre el estimado
        r50 = max(0.5, margen * 0.5)
        r80 = r50 + margen
    if evolucion == "alta_probable_24_48":
        r50, r80 = 1.0, 2.0
    elif evolucion == "complicado":
        r50, r80 = r50 * 1.5, r80 * 1.5
    return round(r50, 1), round(max(r80, r50 + 0.5), 1)


def prob_egreso_antes(r50: float, r80: float, horas: float) -> float:
    """Probabilidad de egreso dentro de 'horas', interpolando entre los cuantiles."""
    d = horas / 24
    puntos = [(0, 0.0), (r50, 0.5), (r80, 0.8), (r80 + 2 * (r80 - r50) + 1, 0.97)]
    for (x0, y0), (x1, y1) in zip(puntos, puntos[1:]):
        if d <= x1:
            return round(y0 + (y1 - y0) * (d - x0) / (x1 - x0), 3)
    return 0.97


def fechas(ingreso: datetime, p50: float, p80: float, evolucion: str, ahora: datetime | None = None):
    ahora = ahora or datetime.now()
    transcurridos = (ahora - ingreso).total_seconds() / 86400
    r50, r80 = ajustar(p50, p80, transcurridos, evolucion)
    return {
        "dias_transcurridos": round(transcurridos, 1),
        "restantes_p50": r50,
        "restantes_p80": r80,
        "egreso_probable": (ahora + timedelta(days=r50)).isoformat(timespec="minutes"),
        "egreso_a_mas_tardar": (ahora + timedelta(days=r80)).isoformat(timespec="minutes"),
    }
