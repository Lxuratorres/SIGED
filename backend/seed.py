"""Carga datos de demostración: 20 camas de un piso de hospitalización, pacientes de cirugía
ambulatoria en recorrido y un historial de egresos para calcular los cuellos de botella.

Uso:  python seed.py          (borra y vuelve a crear la base de datos)
Todos los pacientes son ficticios. Los nombres y sexos son solo para la demostración.
"""
import random
from datetime import datetime, timedelta

from app import prediccion
from app.auth import crear_cuentas_demo
from app.config import DEMO_TIME_FACTOR
from app.db import Base, SessionLocal, engine
from app.models import Cama, EventoCama, EventoPaciente, Paciente, Reserva
from app.catalogos import MEDICOS
from app.nombres_demo import nombre_ficticio, sexo_para
from app.recorrido import FUENTE_TIPICA, RUTAS, lector_de
from app.servicios import MENSAJE_HL7
from ml.datos_sinteticos import CODIGOS_EJEMPLO, grupo_desde_cie10

random.seed(3)
AREA = "Hospitalización – Piso 3"

# (estado, horas en ese estado, días hospitalizado)
PLAN = (
    [("OCUPADA", 0, d) for d in (0.3, 0.8, 1.2, 1.9, 2.4, 3.1, 3.6, 4.2, 5.0, 6.5, 0.5, 2.0)]
    + [("EGRESO_PROBABLE", 3, 4.0), ("EGRESO_PROBABLE", 1, 5.5)]
    + [("ALTA_MEDICA", 2.5, 3.0)]   # supera el máximo de 2 h -> genera alerta a facturación
    + [("FACTURADA", 0.5, 2.0)]
    + [("LIMPIEZA", 0.4, None)]
    + [("ALISTAMIENTO", 0.2, None)]
    + [("DISPONIBLE", 1, None), ("DISPONIBLE", 3, None)]
)


def paciente_aleatorio(n: int, dias: float) -> Paciente:
    letra = random.choice(list(CODIGOS_EJEMPLO))
    cie10 = random.choice(CODIGOS_EJEMPLO[letra])
    grupo = grupo_desde_cie10(cie10)
    sexo = sexo_para(grupo)
    # Un diagnóstico obstétrico corresponde a una mujer en edad fértil
    edad = random.randint(18, 42) if grupo == "Obstétrico" else random.randint(18, 90)
    datos = dict(
        edad=edad,
        severidad=random.choice([1, 2, 2, 3, 4]),
        tipo_ingreso=random.choice(["urgencias", "urgencias", "programado", "remision", "uci"]),
        procedimiento_quirurgico=random.choice([0, 0, 1]),
        sexo=sexo,
        nombre=nombre_ficticio(n, sexo),
    )
    p50, p80 = prediccion.predecir_total(
        datos["edad"], grupo, datos["severidad"],
        datos["tipo_ingreso"], datos["procedimiento_quirurgico"],
    )
    return Paciente(
        codigo=f"P-{n:04d}", diagnostico_cie10=cie10, grupo_diagnostico=grupo,
        ingreso=datetime.now() - timedelta(days=dias), estancia_p50=p50, estancia_p80=p80, **datos,
    )


def agregar_historial(db, cama_id: int, inicio: datetime):
    """Un egreso pasado completo, con los tiempos típicos de hoy (línea base de ~8 h del alta a cama lista).
    Los tiempos se guardan en la escala de la demostración (DEMO_TIME_FACTOR)."""
    pasos = [
        ("OCUPADA", "ALTA_MEDICA", "medico", 0),
        ("ALTA_MEDICA", "FACTURADA", "facturacion", 3.5),
        ("FACTURADA", "PACIENTE_SALIO", "enfermeria", 1.5),
        ("PACIENTE_SALIO", "LIMPIEZA", "servicios_generales", 1.5),
        ("LIMPIEZA", "ALISTAMIENTO", "servicios_generales", 1.0),
        ("ALISTAMIENTO", "DISPONIBLE", "mantenimiento", 0.5),
    ]
    t = inicio
    for anterior, nuevo, rol, horas in pasos:
        t = t + timedelta(hours=horas * random.uniform(0.7, 1.3) / DEMO_TIME_FACTOR)
        db.add(EventoCama(
            cama_id=cama_id, estado_anterior=anterior, estado_nuevo=nuevo,
            usuario="historico", rol=rol, fecha=t, nota="Egreso histórico (demostración)",
        ))


# Minutos típicos que el paciente pasa en cada punto antes de llegar al siguiente (línea base de ejemplo)
BASE_RECORRIDO = {
    "hospitalizacion": {
        "PORTERIA": 8, "ADMISION": 25, "HABITACION": 3 * 1440, "ALTA_MEDICA": 205, "FACTURACION": 85,
    },
    "cirugia_ambulatoria": {
        "PORTERIA": 9, "ADMISION": 42, "PREQUIRURGICO": 50, "QUIROFANO": 70,
        "RECUPERACION": 105, "ALTA_MEDICA": 80, "FACTURACION": 40,
    },
}


def evento_paciente(paciente_id: int, punto: str, fecha: datetime) -> EventoPaciente:
    fuente = FUENTE_TIPICA[punto]
    lector = lector_de(punto) if fuente in ("rfid", "ble") else MENSAJE_HL7.get(punto)
    return EventoPaciente(paciente_id=paciente_id, punto=punto, fuente=fuente, lector=lector, fecha=fecha)


# Egreso de hoy: los pasos que la cama ya recorrió hoy hasta llegar a su estado actual.
# Con ellos el tablero de cuellos de botella calcula el tiempo de cama perdido hoy.
ORDEN_EGRESO = ["OCUPADA", "ALTA_MEDICA", "FACTURADA", "PACIENTE_SALIO", "LIMPIEZA", "ALISTAMIENTO", "DISPONIBLE"]
HORAS_HOY = {"ALTA_MEDICA": 3.2, "FACTURADA": 1.3, "PACIENTE_SALIO": 0.9, "LIMPIEZA": 1.1, "ALISTAMIENTO": 0.6}
ROL_PASO = {"ALTA_MEDICA": "medico", "FACTURADA": "facturacion", "PACIENTE_SALIO": "enfermeria",
            "LIMPIEZA": "servicios_generales", "ALISTAMIENTO": "servicios_generales", "DISPONIBLE": "mantenimiento"}


def egreso_de_hoy(db, cama_id: int, estado: str, hasta: datetime):
    k = ORDEN_EGRESO.index(estado)
    fecha = hasta
    eventos = []
    for j in range(k, 0, -1):
        nuevo = ORDEN_EGRESO[j]
        eventos.append(EventoCama(cama_id=cama_id, estado_anterior=ORDEN_EGRESO[j - 1], estado_nuevo=nuevo,
                                  usuario=f"demo.{ROL_PASO[nuevo]}", rol=ROL_PASO[nuevo], fecha=fecha,
                                  nota="Egreso de hoy (demostración)"))
        anterior = ORDEN_EGRESO[j - 1]
        if anterior in HORAS_HOY:
            fecha = fecha - timedelta(hours=HORAS_HOY[anterior] / DEMO_TIME_FACTOR)
    db.add_all(reversed(eventos))


def paciente_simple(db, n: int, ruta: str) -> Paciente:
    sexo = random.choice(["M", "F"])
    p = Paciente(
        codigo=f"P-{n:04d}",
        nombre=nombre_ficticio(n, sexo),
        sexo=sexo,
        edad=random.randint(18, 85),
        diagnostico_cie10="K40.9",
        grupo_diagnostico="Digestivo",
        severidad=1,
        tipo_ingreso="programado",
        procedimiento_quirurgico=1,
        ruta=ruta,
    )
    db.add(p)
    db.flush()
    return p


def recorrido(db, paciente: Paciente, hasta: str, fin: datetime, minutos_en_ultimo: float = 0):
    """Crea los eventos del recorrido hasta el punto 'hasta', de modo que el último quede en 'fin'."""
    puntos = RUTAS[paciente.ruta]
    puntos = puntos[:puntos.index(hasta) + 1]
    base = BASE_RECORRIDO[paciente.ruta]
    t = fin - timedelta(minutes=minutos_en_ultimo / DEMO_TIME_FACTOR)
    fechas = [t]
    for punto in reversed(puntos[:-1]):
        t = t - timedelta(minutes=base[punto] * random.uniform(0.75, 1.25) / DEMO_TIME_FACTOR)
        fechas.append(t)
    for punto, fecha in zip(puntos, reversed(fechas)):
        db.add(evento_paciente(paciente.id, punto, fecha))
    if hasta == "SALIDA":
        paciente.egreso = fin


def main():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ahora = datetime.now()
    with SessionLocal() as db:
        n = 0
        for i, (estado, horas, dias) in enumerate(PLAN, start=1):
            cama = Cama(
                codigo=f"H-3{i:02d}", area=AREA, estado=estado,
                estado_desde=ahora - timedelta(hours=horas / DEMO_TIME_FACTOR),
            )
            if dias is not None and estado in ("OCUPADA", "EGRESO_PROBABLE", "ALTA_MEDICA", "FACTURADA"):
                n += 1
                p = paciente_aleatorio(n, dias)
                if estado == "EGRESO_PROBABLE":
                    p.evolucion = "alta_probable_24_48"
                db.add(p)
                db.flush()
                cama.paciente_id = p.id
                # Recorrido del paciente hasta donde va: portería, admisión, cama y pasos del alta
                db.add(evento_paciente(p.id, "PORTERIA", p.ingreso - timedelta(minutes=33 / DEMO_TIME_FACTOR)))
                db.add(evento_paciente(p.id, "ADMISION", p.ingreso - timedelta(minutes=25 / DEMO_TIME_FACTOR)))
                db.add(evento_paciente(p.id, "HABITACION", p.ingreso))
                if estado == "ALTA_MEDICA":
                    db.add(evento_paciente(p.id, "ALTA_MEDICA", cama.estado_desde))
                elif estado == "FACTURADA":
                    db.add(evento_paciente(p.id, "ALTA_MEDICA", cama.estado_desde - timedelta(hours=3.2 / DEMO_TIME_FACTOR)))
                    db.add(evento_paciente(p.id, "FACTURACION", cama.estado_desde))
            db.add(cama)
            db.flush()
            # Dos egresos pasados por cama: con ellos se calculan los cuellos de botella
            antes = (dias or 0) * 24
            for horas_atras in (antes + 30, antes + 78):
                agregar_historial(
                    db, cama.id,
                    ahora - timedelta(hours=horas_atras * random.uniform(0.9, 1.1) / DEMO_TIME_FACTOR),
                )
            if estado in ("FACTURADA", "LIMPIEZA", "ALISTAMIENTO", "DISPONIBLE"):
                egreso_de_hoy(db, cama.id, estado, cama.estado_desde)
            else:
                db.add(EventoCama(
                    cama_id=cama.id, estado_anterior="DISPONIBLE", estado_nuevo=estado,
                    usuario="carga.inicial", rol="coordinacion", fecha=cama.estado_desde,
                    nota="Estado inicial de la demostración",
                ))
        crear_cuentas_demo(db)
        manana = (ahora + timedelta(days=1)).replace(hour=7, minute=0, second=0, microsecond=0)
        # Reservas de pacientes que van a llegar (nombres, documentos y médicos ficticios)
        medico = {m["especialidad"]: m["nombre"] for m in MEDICOS}
        reservas = [
            ("cirugia", "quirofano_cama", "Ortopedia", manana, "M"),
            ("cirugia", "quirofano_cama", "Cirugía general", manana + timedelta(hours=2), "F"),
            ("cirugia", "quirofano_cama", "Urología", manana + timedelta(days=1), "M"),
            ("uci", "cama", "Medicina interna", ahora + timedelta(hours=6), "F"),
            ("remision", "cama", "Neumología", ahora + timedelta(hours=20), "M"),
        ]
        prefijo = {"cirugia": "CX", "uci": "UCI", "remision": "REF"}
        for i, (tipo, recurso, especialidad, fecha, sexo) in enumerate(reservas, start=1):
            db.add(Reserva(tipo=tipo, recurso=recurso, referencia=f"{prefijo[tipo]}-{fecha.year}-{i:04d}",
                           paciente_nombre=nombre_ficticio(200 + i * 3, sexo),
                           paciente_documento=f"CC {1047480000 + i * 7919}",
                           medico=medico[especialidad], especialidad=especialidad, fecha_requerida=fecha))
        # Pacientes de cirugía ambulatoria que están ahora en la clínica (uno lleva demasiado en admisión)
        for punto, minutos in (("PORTERIA", 4), ("ADMISION", 55), ("PREQUIRURGICO", 20), ("RECUPERACION", 40)):
            n += 1
            recorrido(db, paciente_simple(db, n, "cirugia_ambulatoria"), punto, ahora, minutos)
        activos = n
        # Recorridos completos de días anteriores: línea base para los cuellos de botella
        for ruta, cantidad in (("cirugia_ambulatoria", 10), ("hospitalizacion", 8)):
            for _ in range(cantidad):
                n += 1
                fin = ahora - timedelta(hours=random.uniform(20, 120) / DEMO_TIME_FACTOR)
                recorrido(db, paciente_simple(db, n, ruta), "SALIDA", fin)
        db.commit()
    print(
        f"Datos de demostración cargados: {len(PLAN)} camas, {activos} pacientes en la clínica, "
        f"{n - activos} recorridos históricos y 5 reservas"
    )


if __name__ == "__main__":
    main()
