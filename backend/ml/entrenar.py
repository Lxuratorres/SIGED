"""Entrena el modelo de estancia hospitalaria de SIGED.

Entrena DOS modelos de gradient boosting con pérdida cuantil:
  - P50: la estancia más probable (mediana)
  - P80: el límite "a más tardar" (8 de cada 10 pacientes salen antes)

Uso:
    python ml/entrenar.py                       # con datos sintéticos (por defecto)
    python ml/entrenar.py --sparcs ruta.csv     # con el dataset público SPARCS (Nueva York)
    python ml/entrenar.py --csv ruta.csv        # con datos propios ya en el formato de SIGED

Formato de SIGED (columnas): edad, grupo_diagnostico, severidad, tipo_ingreso,
procedimiento_quirurgico, estancia_dias
"""
import argparse
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

try:
    from datos_sinteticos import generar
except ImportError:  # al importarse como paquete
    from .datos_sinteticos import generar

CATEGORICAS = ["grupo_diagnostico", "tipo_ingreso"]
NUMERICAS = ["edad", "severidad", "procedimiento_quirurgico"]
SALIDA = os.path.join(os.path.dirname(__file__), "modelo_estancia.joblib")


def cargar_sparcs(ruta: str) -> pd.DataFrame:
    """Convierte el CSV público de SPARCS (Hospital Inpatient Discharges, de-identified)
    al formato de SIGED. Verifiquen los nombres de columnas del año que descarguen.
    El grupo de diagnóstico queda como la categoría diagnóstica mayor (APR MDC); para
    usarlo con datos de la clínica hay que mapear CIE-10 a esa misma categoría.
    """
    df = pd.read_csv(ruta, low_memory=False)
    edades = {"0 to 17": 9, "18 to 29": 24, "30 to 49": 40, "50 to 69": 60, "70 or Older": 78}
    tipos = {"Emergency": "urgencias", "Urgent": "urgencias", "Elective": "programado",
             "Trauma": "urgencias", "Newborn": "programado"}
    salida = pd.DataFrame({
        "edad": df["Age Group"].map(edades),
        "grupo_diagnostico": df["APR MDC Description"].astype(str),
        "severidad": pd.to_numeric(df["APR Severity of Illness Code"], errors="coerce"),
        "tipo_ingreso": df["Type of Admission"].map(tipos).fillna("urgencias"),
        "procedimiento_quirurgico": (df["APR Medical Surgical Description"] == "Surgical").astype(int),
        "estancia_dias": pd.to_numeric(df["Length of Stay"].astype(str).str.replace("+", "").str.strip(),
                                       errors="coerce"),
    })
    return salida.dropna()


def construir(cuantil: float) -> Pipeline:
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAS),
        ("num", "passthrough", NUMERICAS),
    ], sparse_threshold=0)
    modelo = HistGradientBoostingRegressor(loss="quantile", quantile=cuantil,
                                           max_iter=300, learning_rate=0.05, random_state=7)
    return Pipeline([("prep", prep), ("modelo", modelo)])


def entrenar(df: pd.DataFrame, fuente: str) -> dict:
    X, y = df[CATEGORICAS + NUMERICAS], df["estancia_dias"]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=7)
    p50, p80 = construir(0.5).fit(X_tr, y_tr), construir(0.8).fit(X_tr, y_tr)

    pred50, pred80 = p50.predict(X_te), p80.predict(X_te)
    metricas = {
        "fuente": fuente,
        "registros_entrenamiento": int(len(X_tr)),
        "error_medio_dias_p50": round(float(np.mean(np.abs(pred50 - y_te))), 2),
        "cobertura_p80": round(float(np.mean(y_te <= pred80)), 3),  # ideal cerca de 0.80
    }
    joblib.dump({"p50": p50, "p80": p80, "metricas": metricas}, SALIDA)
    return metricas


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sparcs", help="CSV de SPARCS")
    ap.add_argument("--csv", help="CSV propio en formato SIGED")
    args = ap.parse_args()
    if args.sparcs:
        datos, fuente = cargar_sparcs(args.sparcs), "SPARCS (datos públicos reales)"
    elif args.csv:
        datos, fuente = pd.read_csv(args.csv), f"CSV propio: {os.path.basename(args.csv)}"
    else:
        datos, fuente = generar(), "datos sintéticos"
    print("Entrenando con", fuente, "-", len(datos), "registros")
    print(entrenar(datos, fuente))
    print("Modelo guardado en", SALIDA)
