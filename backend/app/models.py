"""Tablas de la base de datos de SIGED."""
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def ahora() -> datetime:
    return datetime.now()


class Paciente(Base):
    """Paciente (hospitalizado o de cirugía ambulatoria).
    En el prototipo se usan nombres y sexo ficticios solo para la demostración.
    En el piloto real no se guardan nombres ni documentos (solo código anónimo).
    """
    __tablename__ = "pacientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)  # ej. P-0001
    nombre: Mapped[str] = mapped_column(String(80), default="")   # ficticio (solo demo)
    sexo: Mapped[str] = mapped_column(String(1), default="M")     # M / F (solo demo)
    edad: Mapped[int] = mapped_column(Integer)
    diagnostico_cie10: Mapped[str] = mapped_column(String(10))
    grupo_diagnostico: Mapped[str] = mapped_column(String(40))
    severidad: Mapped[int] = mapped_column(Integer)  # 1 leve - 4 extrema
    tipo_ingreso: Mapped[str] = mapped_column(String(20))  # urgencias, programado, remision, uci
    procedimiento_quirurgico: Mapped[int] = mapped_column(Integer, default=0)  # 0/1
    ingreso: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    egreso: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Predicción de la IA (días totales de estancia)
    estancia_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    estancia_p80: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Lo que registra el médico en la evolución diaria
    evolucion: Mapped[str] = mapped_column(String(30), default="sin_registro")
    fecha_egreso_medico: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Ruta que sigue el paciente dentro de la clínica (ver recorrido.py)
    ruta: Mapped[str] = mapped_column(String(30), default="hospitalizacion")
    # Trabajo en paralelo: facturación adelanta la cuenta antes del alta médica
    prefactura_inicio: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    prefactura_lista: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Manilla(Base):
    """Manilla o tarjeta RFID/NFC física. Se vincula a un paciente en su primera lectura y, cuando
    ese paciente sale de la clínica, queda libre para el siguiente."""
    __tablename__ = "manillas"

    uid: Mapped[str] = mapped_column(String(64), primary_key=True)  # número de serie del chip
    paciente_id: Mapped[int] = mapped_column(ForeignKey("pacientes.id"))


class Cama(Base):
    __tablename__ = "camas"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)  # ej. H-301
    area: Mapped[str] = mapped_column(String(60))
    estado: Mapped[str] = mapped_column(String(30), default="DISPONIBLE")
    estado_desde: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    paciente_id: Mapped[int | None] = mapped_column(ForeignKey("pacientes.id"), nullable=True)
    reserva_id: Mapped[int | None] = mapped_column(ForeignKey("reservas.id"), nullable=True)

    paciente: Mapped[Paciente | None] = relationship(foreign_keys=[paciente_id])


class EventoCama(Base):
    """Trazabilidad: cada cambio de estado con hora, persona y rol."""
    __tablename__ = "eventos_cama"

    id: Mapped[int] = mapped_column(primary_key=True)
    cama_id: Mapped[int] = mapped_column(ForeignKey("camas.id"))
    estado_anterior: Mapped[str] = mapped_column(String(30))
    estado_nuevo: Mapped[str] = mapped_column(String(30))
    usuario: Mapped[str] = mapped_column(String(60))
    rol: Mapped[str] = mapped_column(String(30))
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class EventoPaciente(Base):
    """Trazabilidad del paciente: cada punto del recorrido, con hora y fuente del registro."""
    __tablename__ = "eventos_paciente"

    id: Mapped[int] = mapped_column(primary_key=True)
    paciente_id: Mapped[int] = mapped_column(ForeignKey("pacientes.id"))
    punto: Mapped[str] = mapped_column(String(30))        # ej. PORTERIA, QUIROFANO
    fuente: Mapped[str] = mapped_column(String(20))       # rfid, ble, hl7, manual
    lector: Mapped[str | None] = mapped_column(String(60), nullable=True)  # antena o mensaje que lo generó
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Alerta(Base):
    __tablename__ = "alertas"

    id: Mapped[int] = mapped_column(primary_key=True)
    cama_id: Mapped[int] = mapped_column(ForeignKey("camas.id"))
    estado: Mapped[str] = mapped_column(String(30))
    rol_responsable: Mapped[str] = mapped_column(String(30))
    mensaje: Mapped[str] = mapped_column(Text)
    creada: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    resuelta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Trazabilidad de la notificación: quién la vio y cuándo, y si se escaló a Coordinación
    vista: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    vista_por: Mapped[str | None] = mapped_column(String(60), nullable=True)
    escalada: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Llamada(Base):
    """Llamada al encargado de un área por una alerta: qué respondió y la causa reconocida."""
    __tablename__ = "llamadas"

    id: Mapped[int] = mapped_column(primary_key=True)
    alerta_id: Mapped[int] = mapped_column(ForeignKey("alertas.id"))
    estado_cama: Mapped[str] = mapped_column(String(30))     # paso atrasado, ej. ALTA_MEDICA
    usuario: Mapped[str] = mapped_column(String(60))         # quién pidió la llamada
    inicio: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)   # vacío: no respondió
    respuesta: Mapped[str | None] = mapped_column(Text, nullable=True)
    causa: Mapped[str | None] = mapped_column(String(30), nullable=True)    # clave en llamadas.CAUSAS


class Ajuste(Base):
    """Ajustes que se cambian desde el tablero."""
    __tablename__ = "ajustes"

    clave: Mapped[str] = mapped_column(String(40), primary_key=True)
    valor: Mapped[int] = mapped_column(Integer)


class PreguntaPendiente(Base):
    """El encargado no contestó o no podía hablar: responde desde las alertas de SIGED."""
    __tablename__ = "preguntas_pendientes"

    llamada_id: Mapped[int] = mapped_column(ForeignKey("llamadas.id"), primary_key=True)
    alerta_id: Mapped[int] = mapped_column(ForeignKey("alertas.id"))
    rol: Mapped[str] = mapped_column(String(30))
    creada: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class ChatTelegram(Base):
    """Telegram que conectó cada cuenta."""
    __tablename__ = "chats_telegram"

    cuenta_id: Mapped[int] = mapped_column(ForeignKey("cuentas.id"), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(30))


class SolicitudTelegram(Base):
    """Llamada que pasó a Telegram porque el encargado no podía hablar."""
    __tablename__ = "solicitudes_telegram"

    llamada_id: Mapped[int] = mapped_column(ForeignKey("llamadas.id"), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(30))
    mensaje_id: Mapped[int] = mapped_column(Integer)   # para saber a qué pregunta responde


class Reserva(Base):
    """Reserva tipo hotel para un paciente que va a llegar: cirugía programada, traslado de UCI,
    remisión o ingreso desde urgencias. Puede reservar solo la cama o el quirófano y la cama."""
    __tablename__ = "reservas"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20))  # cirugia, uci, remision, urgencias
    referencia: Mapped[str] = mapped_column(String(60))  # número de la solicitud (se genera solo)
    recurso: Mapped[str] = mapped_column(String(20), default="cama")  # cama, quirofano_cama
    paciente_nombre: Mapped[str] = mapped_column(String(80), default="")      # ficticio en la demo
    paciente_documento: Mapped[str] = mapped_column(String(30), default="")   # documento o código
    medico: Mapped[str] = mapped_column(String(80), default="")               # médico responsable
    especialidad: Mapped[str] = mapped_column(String(60), default="")
    fecha_requerida: Mapped[datetime] = mapped_column(DateTime)
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente, asignada, atendida
    cama_id: Mapped[int | None] = mapped_column(
        ForeignKey("camas.id", name="reservas_cama_id_fkey", use_alter=True),
        nullable=True,
    )
    creada: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Cuenta(Base):
    """Persona que inicia sesión en SIGED. Su rol define qué ve y qué puede registrar."""
    __tablename__ = "cuentas"

    id: Mapped[int] = mapped_column(primary_key=True)
    correo: Mapped[str] = mapped_column(String(60), unique=True)  # en minúsculas
    nombre: Mapped[str] = mapped_column(String(80))
    rol: Mapped[str] = mapped_column(String(30))
    clave_hash: Mapped[str] = mapped_column(String(200))
    activa: Mapped[bool] = mapped_column(default=True)


class Sesion(Base):
    __tablename__ = "sesiones"

    huella: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 del token de la cookie
    cuenta_id: Mapped[int] = mapped_column(ForeignKey("cuentas.id"))
    expira: Mapped[datetime] = mapped_column(DateTime)
