"""Recorrido del paciente: puntos, rutas, fuentes de registro y tiempos máximos por punto.

La clínica pidió trazabilidad desde que el paciente llega a portería hasta que sale, en cirugía
ambulatoria y en hospitalización, con el registro lo más automático posible. En el prototipo las
antenas y el HIS se simulan; los nombres de lectores y los tiempos máximos son valores de ejemplo
que en el piloto se reemplazan por los reales.
"""

PUNTOS = {
    "PORTERIA": "Llegada a portería",
    "ADMISION": "Admisión",
    "PREQUIRURGICO": "Preparación prequirúrgica",
    "QUIROFANO": "Cirugía",
    "RECUPERACION": "Recuperación",
    "HABITACION": "Hospitalización",
    "ALTA_MEDICA": "Alta médica",
    "FACTURACION": "Facturación",
    "SALIDA": "Salida por portería",
}

RUTAS = {
    "hospitalizacion": ["PORTERIA", "ADMISION", "HABITACION", "ALTA_MEDICA", "FACTURACION", "SALIDA"],
    "cirugia_ambulatoria": ["PORTERIA", "ADMISION", "PREQUIRURGICO", "QUIROFANO", "RECUPERACION",
                            "ALTA_MEDICA", "FACTURACION", "SALIDA"],
}

NOMBRES_RUTA = {"hospitalizacion": "Hospitalización", "cirugia_ambulatoria": "Cirugía ambulatoria"}

# De dónde llega normalmente el registro de cada punto (así lo genera el simulador)
FUENTE_TIPICA = {
    "PORTERIA": "rfid", "ADMISION": "hl7", "PREQUIRURGICO": "ble", "QUIROFANO": "ble",
    "RECUPERACION": "ble", "HABITACION": "hl7", "ALTA_MEDICA": "hl7", "FACTURACION": "hl7", "SALIDA": "rfid",
}

NOMBRES_FUENTE = {"rfid": "Antena RFID", "ble": "Baliza BLE", "hl7": "HIS (HL7 v2)", "fhir": "HIS (FHIR)",
                  "nfc": "Escáner móvil (manilla)", "qr": "Escáner móvil (QR)", "camara": "Cámara (QR)", "manual": "Registro manual"}

# Antenas y balizas: en qué punto está instalada cada una
LECTORES = {
    "RFID-PORTERIA-01": ("PORTERIA", "rfid"),
    "BLE-PREQX-01": ("PREQUIRURGICO", "ble"),
    "BLE-QX-02": ("QUIROFANO", "ble"),
    "BLE-REC-01": ("RECUPERACION", "ble"),
    "BLE-HOSP-P3": ("HABITACION", "ble"),
    "RFID-PORTERIA-02": ("SALIDA", "rfid"),
}

# Cámaras fijas que leen el QR del paciente, como respaldo de la manilla: una por punto
LECTORES.update({f"CAM-{punto}": (punto, "camara") for punto in PUNTOS})

# Tiempo máximo (minutos) que el paciente puede esperar en un punto antes de pasar al siguiente.
# La estancia clínica (cirugía y hospitalización) no se mide como demora.
SLA_PUNTO = {
    "PORTERIA": {"minutos": 10, "responsable": "admisiones"},
    "ADMISION": {"minutos": 30, "responsable": "admisiones"},
    "PREQUIRURGICO": {"minutos": 60, "responsable": "enfermeria"},
    "RECUPERACION": {"minutos": 120, "responsable": "enfermeria"},
    "ALTA_MEDICA": {"minutos": 120, "responsable": "facturacion"},
    "FACTURACION": {"minutos": 60, "responsable": "enfermeria"},
}


def lector_de(punto: str) -> str | None:
    """Lector instalado en un punto (para el simulador)."""
    for nombre, (p, _) in LECTORES.items():
        if p == punto:
            return nombre
    return None


def siguiente_punto(ruta: str, ultimo: str | None) -> str | None:
    puntos = RUTAS[ruta]
    if ultimo is None:
        return puntos[0]
    i = puntos.index(ultimo)
    return puntos[i + 1] if i + 1 < len(puntos) else None
