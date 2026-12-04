"""Ciclo de vida de la cama: estados, transiciones permitidas, responsables y tiempos máximos (SLA).

Los tiempos máximos son valores de ejemplo: en el piloto se acuerdan con cada área de la clínica.
"""

ESTADOS = [
    "OCUPADA",
    "EGRESO_PROBABLE",
    "ALTA_MEDICA",
    "FACTURADA",
    "PACIENTE_SALIO",
    "LIMPIEZA",
    "ALISTAMIENTO",
    "DISPONIBLE",
    "RESERVADA",
]

NOMBRES = {
    "OCUPADA": "Ocupada",
    "EGRESO_PROBABLE": "Egreso probable",
    "ALTA_MEDICA": "Alta médica",
    "FACTURADA": "Facturada",
    "PACIENTE_SALIO": "Paciente salió",
    "LIMPIEZA": "Limpieza y desinfección",
    "ALISTAMIENTO": "Alistamiento y mantenimiento",
    "DISPONIBLE": "Disponible",
    "RESERVADA": "Reservada",
}

# Desde cada estado, a cuáles se puede pasar
TRANSICIONES = {
    "OCUPADA": ["EGRESO_PROBABLE", "ALTA_MEDICA"],
    "EGRESO_PROBABLE": ["ALTA_MEDICA", "OCUPADA"],
    "ALTA_MEDICA": ["FACTURADA"],
    "FACTURADA": ["PACIENTE_SALIO"],
    "PACIENTE_SALIO": ["LIMPIEZA"],
    "LIMPIEZA": ["ALISTAMIENTO"],
    "ALISTAMIENTO": ["DISPONIBLE"],
    "DISPONIBLE": ["RESERVADA", "OCUPADA"],
    "RESERVADA": ["OCUPADA", "DISPONIBLE"],
}

# Rol que puede hacer pasar la cama A ese estado
ROL_QUE_REGISTRA = {
    "OCUPADA": ["admisiones", "enfermeria", "coordinacion"],
    "EGRESO_PROBABLE": ["medico", "coordinacion"],
    "ALTA_MEDICA": ["medico"],
    "FACTURADA": ["facturacion"],
    "PACIENTE_SALIO": ["enfermeria"],
    "LIMPIEZA": ["servicios_generales"],
    "ALISTAMIENTO": ["servicios_generales", "mantenimiento"],
    "DISPONIBLE": ["servicios_generales", "mantenimiento", "coordinacion"],
    "RESERVADA": ["coordinacion", "admisiones"],
}

# Tiempo máximo (minutos) que una cama puede quedarse en un estado y quién responde si se pasa
SLA = {
    "ALTA_MEDICA": {"minutos": 120, "responsable": "facturacion", "tarea": "facturar la cuenta"},
    "FACTURADA": {"minutos": 60, "responsable": "enfermeria", "tarea": "registrar la salida del paciente"},
    "PACIENTE_SALIO": {"minutos": 30, "responsable": "servicios_generales", "tarea": "iniciar limpieza y desinfección"},
    "LIMPIEZA": {"minutos": 60, "responsable": "servicios_generales", "tarea": "terminar limpieza y desinfección"},
    "ALISTAMIENTO": {"minutos": 45, "responsable": "mantenimiento", "tarea": "terminar alistamiento y mantenimiento"},
}


class TransicionInvalida(ValueError):
    pass


def validar_transicion(estado_actual: str, estado_nuevo: str, rol: str) -> None:
    if estado_nuevo not in ESTADOS:
        raise TransicionInvalida(f"Estado desconocido: {estado_nuevo}")
    if estado_nuevo not in TRANSICIONES.get(estado_actual, []):
        raise TransicionInvalida(
            f"No se puede pasar de '{NOMBRES[estado_actual]}' a '{NOMBRES[estado_nuevo]}'"
        )
    if rol not in ROL_QUE_REGISTRA[estado_nuevo]:
        raise TransicionInvalida(
            f"El rol '{rol}' no puede registrar '{NOMBRES[estado_nuevo]}'. "
            f"Roles permitidos: {', '.join(ROL_QUE_REGISTRA[estado_nuevo])}"
        )
