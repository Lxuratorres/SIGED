"""Catálogos de la demostración: tipos de reserva y médicos ficticios.
En el piloto, la lista de médicos se lee del HIS de la clínica."""

TIPOS_RESERVA = {
    "cirugia": "Cirugía programada",
    "uci": "Traslado desde UCI",
    "remision": "Remisión de otra institución",
    "urgencias": "Ingreso desde Urgencias",
}
PREFIJO_RESERVA = {"cirugia": "CX", "uci": "UCI", "remision": "REF", "urgencias": "URG"}

RECURSOS = {"cama": "Solo cama", "quirofano_cama": "Quirófano + cama"}

# Médicos ficticios (no corresponden a personas reales)
MEDICOS = [
    {"nombre": "Dra. Elena Restrepo", "especialidad": "Ortopedia"},
    {"nombre": "Dr. Andrés Villalba", "especialidad": "Cirugía general"},
    {"nombre": "Dr. Tomás Barrios", "especialidad": "Urología"},
    {"nombre": "Dra. Lucía Montes", "especialidad": "Medicina interna"},
    {"nombre": "Dr. Ricardo Pineda", "especialidad": "Neumología"},
    {"nombre": "Dra. Paola Cárdenas", "especialidad": "Ginecología y obstetricia"},
    {"nombre": "Dr. Hernán Salcedo", "especialidad": "Cardiología"},
    {"nombre": "Dra. Mónica Arrieta", "especialidad": "Medicina de urgencias"},
]
