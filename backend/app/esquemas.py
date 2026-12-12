from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Rol = Literal["admisiones", "medico", "enfermeria", "facturacion", "servicios_generales",
              "mantenimiento", "coordinacion"]


class Usuario(BaseModel):
    usuario: str = Field(examples=["enf.martinez"])
    rol: Rol


class CambioEstado(Usuario):
    estado_nuevo: str = Field(examples=["FACTURADA"])
    nota: str | None = None


class Ingreso(Usuario):
    edad: int = Field(ge=0, le=120)
    diagnostico_cie10: str = Field(examples=["J18.9"])
    severidad: int = Field(ge=1, le=4)
    tipo_ingreso: Literal["urgencias", "programado", "remision", "uci"]
    procedimiento_quirurgico: int = Field(0, ge=0, le=1)


class Evolucion(BaseModel):
    usuario: str
    evolucion: Literal["estable", "alta_probable_24_48", "complicado"]
    fecha_egreso_medico: datetime | None = None


class NuevaReserva(BaseModel):
    tipo: Literal["cirugia", "uci", "remision"]
    referencia: str = Field(examples=["CX-2026-0457"])
    especialidad: str = ""
    fecha_requerida: datetime


class Lectura(BaseModel):
    """Lectura automática de una antena RFID o BLE: qué manilla pasó por qué lector."""
    tag: str = Field(examples=["P-0015"], description="Código de la manilla del paciente")
    lector: str = Field(examples=["RFID-PORTERIA-01"])


class Prefactura(Usuario):
    accion: Literal["iniciar", "lista"]


class SimularPaso(BaseModel):
    paciente_id: int | None = None


class SimularLlegada(BaseModel):
    ruta: Literal["cirugia_ambulatoria"] = "cirugia_ambulatoria"
