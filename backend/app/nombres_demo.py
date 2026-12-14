"""Nombres y sexo ficticios, solo para la demostración.
En el piloto real SIGED no guarda nombres ni documentos: el paciente se identifica solo con su código (P-0001)."""
import random

NOMBRES_M = ["Carlos", "Juan", "Andrés", "Luis", "Diego", "Santiago", "Miguel", "Javier",
             "Felipe", "Sebastián", "Daniel", "Alejandro", "Nicolás", "Mateo", "Samuel"]
NOMBRES_F = ["María", "Laura", "Andrea", "Camila", "Valentina", "Isabella", "Sofía", "Mariana",
             "Paula", "Catalina", "Daniela", "Natalia", "Gabriela", "Carolina", "Juliana"]
APELLIDOS = ["Pérez", "Rodríguez", "Gómez", "Martínez", "López", "Ramírez", "Torres", "Herrera",
             "Castro", "Morales", "Vargas", "Ruiz", "Jiménez", "Ortiz", "Díaz"]


def nombre_ficticio(n: int, sexo: str) -> str:
    """Nombre distinto para cada número de paciente (no se repite en los primeros 225 de cada sexo)."""
    lista = NOMBRES_F if sexo == "F" else NOMBRES_M
    i = n - 1
    k = i // len(lista)
    return f"{lista[i % len(lista)]} {APELLIDOS[(7 * i + k) % len(APELLIDOS)]}"


def sexo_para(grupo_diagnostico: str, rng=random) -> str:
    """El sexo debe ser coherente con el diagnóstico: un diagnóstico obstétrico siempre es de una mujer."""
    if grupo_diagnostico == "Obstétrico":
        return "F"
    return rng.choice(["M", "F"])
