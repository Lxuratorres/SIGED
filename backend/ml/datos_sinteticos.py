"""Genera hospitalizaciones SINTÉTICAS para entrenar y probar el prototipo.

IMPORTANTE: estos datos son inventados con distribuciones realistas (estancia log-normal
por grupo de diagnóstico, severidad, edad y tipo de ingreso). Sirven para demostrar el
método. En el piloto el modelo se reentrena con datos reales anonimizados de la clínica
(o con el dataset público SPARCS, ver entrenar.py).
"""
import numpy as np
import pandas as pd

# Grupo de diagnóstico por la letra del código CIE-10 y su estancia base en días
GRUPOS = {
    "A": ("Infeccioso", 6.0),
    "C": ("Oncológico", 7.0),
    "G": ("Neurológico", 5.5),
    "I": ("Cardiovascular", 5.0),
    "J": ("Respiratorio", 4.5),
    "K": ("Digestivo", 3.5),
    "N": ("Renal y urinario", 3.5),
    "O": ("Obstétrico", 2.5),
    "S": ("Trauma", 4.0),
}
TIPOS_INGRESO = ["urgencias", "programado", "remision", "uci"]

CODIGOS_EJEMPLO = {
    "A": ["A41.9", "A09.X"],
    "C": ["C18.9", "C34.9"],
    "G": ["G40.9", "G45.9"],
    "I": ["I21.9", "I50.9", "I63.9"],
    "J": ["J18.9", "J44.1"],
    "K": ["K35.8", "K80.2", "K56.6"],
    "N": ["N39.0", "N20.0"],
    "O": ["O80.X", "O82.9"],
    "S": ["S72.0", "S06.0"],
}


def grupo_desde_cie10(codigo: str) -> str:
    letra = (codigo or "X").strip().upper()[0]
    return GRUPOS.get(letra, ("Otro", 4.0))[0]


def generar(n: int = 20000, semilla: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(semilla)
    letras = rng.choice(list(GRUPOS), size=n)
    edad = np.clip(rng.normal(52, 20, n), 1, 98).round()
    severidad = rng.choice([1, 2, 3, 4], size=n, p=[0.35, 0.38, 0.2, 0.07])
    tipo = rng.choice(TIPOS_INGRESO, size=n, p=[0.55, 0.25, 0.12, 0.08])
    procedimiento = rng.binomial(1, 0.35, n)

    base = np.array([GRUPOS[l][1] for l in letras])
    efecto = (
        1
        + 0.22 * (severidad - 1)
        + 0.006 * np.maximum(edad - 50, 0)
        + np.where(tipo == "uci", 0.5, 0)
        + np.where(tipo == "remision", 0.15, 0)
        - np.where(tipo == "programado", 0.2, 0)
        + 0.25 * procedimiento
    )
    mediana = base * efecto
    estancia = rng.lognormal(mean=np.log(mediana), sigma=0.45)
    estancia = np.clip(estancia, 0.5, 60).round(1)

    return pd.DataFrame({
        "edad": edad.astype(int),
        "grupo_diagnostico": [GRUPOS[l][0] for l in letras],
        "severidad": severidad,
        "tipo_ingreso": tipo,
        "procedimiento_quirurgico": procedimiento,
        "estancia_dias": estancia,
    })


if __name__ == "__main__":
    df = generar()
    df.to_csv("hospitalizaciones_sinteticas.csv", index=False)
    print(df.describe(include="all"))
