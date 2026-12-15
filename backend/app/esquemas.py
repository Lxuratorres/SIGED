from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Quién hace cada acción (usuario y rol) sale de la sesión, no del cuerpo de la petición: ver auth.py


class Credenciales(BaseModel):
    correo: str = Field(max_length=60, examples=["enfermeria@siged.demo"])
    clave: str = Field(max_length=128)


class CambioEstado(BaseModel):
    estado_nuevo: str = Field(examples=["FACTURADA"])
    nota: str | None = None


class Ingreso(BaseModel):
    edad: int = Field(ge=0, le=120)
    diagnostico_cie10: str = Field(examples=["J18.9"])
    severidad: int = Field(ge=1, le=4)
    tipo_ingreso: Literal["urgencias", "programado", "remision", "uci"]
    procedimiento_quirurgico: int = Field(0, ge=0, le=1)


class Evolucion(BaseModel):
    evolucion: Literal["estable", "alta_probable_24_48", "complicado"]
    fecha_egreso_medico: datetime | None = None


TipoReserva = Literal["cirugia", "uci", "remision", "urgencias"]


class NuevaReserva(BaseModel):
    tipo: TipoReserva
    recurso: Literal["cama", "quirofano_cama"] = "cama"
    paciente_nombre: str = Field(min_length=3, examples=["María González"])
    paciente_documento: str = Field(min_length=3, examples=["CC 1047482231"])
    medico: str = Field(min_length=3, examples=["Dra. Elena Restrepo"])
    especialidad: str = ""
    fecha_requerida: datetime
    referencia: str = Field("", description="Número de la solicitud; si va vacío, SIGED lo genera")


class AsignarReserva(BaseModel):
    cama_id: int | None = Field(None, description="Cama elegida; si va vacío, se asigna la primera disponible")


class Lectura(BaseModel):
    """Lectura de una manilla. Con 'lector' es una antena fija, que siempre marca su propio punto.
    Sin 'lector' es el escáner móvil: SIGED registra el siguiente punto de la ruta del paciente."""
    tag: str = Field(min_length=4, max_length=64, examples=["P-0015"],
                     description="Código del paciente o número de serie de la manilla o tarjeta NFC")
    lector: str | None = Field(None, examples=["RFID-PORTERIA-01"])
    medio: Literal["nfc", "qr"] = Field("nfc", description="Qué leyó el escáner móvil: la manilla o el QR")
    ruta: Literal["hospitalizacion", "cirugia_ambulatoria"] = Field(
        "cirugia_ambulatoria", description="Ruta del paciente si la manilla es nueva (solo escáner móvil)")


class AjusteLlamadas(BaseModel):
    intentos: int = Field(ge=1, le=5, description="Veces que se llama antes de escribir por Telegram")


class RespuestaLlamada(BaseModel):
    respuesta: str = Field(min_length=2, max_length=1000, pattern=r"\S", examples=["Falta la autorización de la EPS"])


class Prefactura(BaseModel):
    accion: Literal["iniciar", "lista"]


class SimularPaso(BaseModel):
    paciente_id: int | None = None


class SimularLlegada(BaseModel):
    ruta: Literal["cirugia_ambulatoria"] = "cirugia_ambulatoria"
