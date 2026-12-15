"""Inicio de sesión de SIGED: cuentas por rol, contraseñas con hash y sesiones en cookie HttpOnly.

El rol sale siempre de la sesión: el servidor no acepta el que envíe el navegador.
"""
import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import CLAVE_DEMO, COOKIE_SEGURA, CUENTAS_DEMO, SESION_HORAS
from .db import get_db
from .esquemas import Credenciales
from .models import Cuenta, Sesion, ahora

COOKIE = "siged_sesion"
ITERACIONES = 600_000

# Una cuenta ficticia por cada rol (correo, nombre, rol). Solo para la demostración.
CUENTAS = [
    ("coordinacion@siged.demo", "Carolina Mejía", "coordinacion"),
    ("medico@siged.demo", "Andrés Ruiz", "medico"),
    ("enfermeria@siged.demo", "Paula Martínez", "enfermeria"),
    ("facturacion@siged.demo", "Diego Gómez", "facturacion"),
    ("servicios@siged.demo", "Marta Julio", "servicios_generales"),
    ("mantenimiento@siged.demo", "Óscar Torres", "mantenimiento"),
    ("admisiones@siged.demo", "Natalia Pérez", "admisiones"),
]


def cifrar_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    resumen = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, ITERACIONES)
    return f"{ITERACIONES}${sal.hex()}${resumen.hex()}"


def clave_correcta(clave: str, guardada: str) -> bool:
    iteraciones, sal, resumen = guardada.split("$")
    calculado = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), int(iteraciones))
    return hmac.compare_digest(calculado.hex(), resumen)


# Se compara contra este hash cuando el correo no existe, para que la respuesta tarde lo mismo
_HASH_FALSO = cifrar_clave(secrets.token_hex(16))


def _huella(token: str) -> str:
    """En la base solo queda la huella del token: quien lea la tabla no puede usar las sesiones."""
    return hashlib.sha256(token.encode()).hexdigest()


def crear_cuentas_demo(db: Session) -> None:
    if not CUENTAS_DEMO:
        return
    for correo, nombre, rol in CUENTAS:
        db.add(Cuenta(correo=correo, nombre=nombre, rol=rol, clave_hash=cifrar_clave(CLAVE_DEMO)))


def cuenta_actual(siged_sesion: str | None = Cookie(None), db: Session = Depends(get_db)) -> Cuenta:
    """Dependencia: la persona que inició sesión, o 401."""
    if siged_sesion:
        sesion = db.get(Sesion, _huella(siged_sesion))
        if sesion and sesion.expira > ahora():
            cuenta = db.get(Cuenta, sesion.cuenta_id)
            if cuenta and cuenta.activa:
                return cuenta
    raise HTTPException(401, "Inicia sesión para continuar")


def solo(*roles: str):
    """Dependencia: exige que la persona tenga uno de estos roles."""
    def revisar(cuenta: Cuenta = Depends(cuenta_actual)) -> Cuenta:
        if cuenta.rol not in roles:
            raise HTTPException(403, "Tu rol no puede hacer esta acción")
        return cuenta
    return revisar


def _cuenta_json(c: Cuenta) -> dict:
    return {"usuario": c.correo, "nombre": c.nombre, "rol": c.rol}


router = APIRouter(prefix="/api/auth", tags=["Inicio de sesión"])


@router.post("/login", summary="Iniciar sesión con correo y contraseña")
def login(datos: Credenciales, respuesta: Response, db: Session = Depends(get_db)):
    cuenta = db.scalar(select(Cuenta).where(Cuenta.correo == datos.correo.strip().lower()))
    correcta = clave_correcta(datos.clave, cuenta.clave_hash if cuenta else _HASH_FALSO)
    if not cuenta or not correcta or not cuenta.activa:
        raise HTTPException(401, "El correo o la contraseña no coinciden")
    token = secrets.token_urlsafe(32)
    db.execute(delete(Sesion).where(Sesion.expira <= ahora()))
    db.add(Sesion(huella=_huella(token), cuenta_id=cuenta.id, expira=ahora() + timedelta(hours=SESION_HORAS)))
    db.commit()
    respuesta.set_cookie(COOKIE, token, max_age=SESION_HORAS * 3600, httponly=True, samesite="lax",
                         secure=COOKIE_SEGURA)
    return _cuenta_json(cuenta)


@router.get("/yo", summary="Quién tiene la sesión abierta")
def yo(cuenta: Cuenta = Depends(cuenta_actual)):
    return _cuenta_json(cuenta)


@router.post("/salir", summary="Cerrar sesión")
def salir(respuesta: Response, siged_sesion: str | None = Cookie(None), db: Session = Depends(get_db)):
    if siged_sesion:
        db.execute(delete(Sesion).where(Sesion.huella == _huella(siged_sesion)))
        db.commit()
    respuesta.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/cuentas-demo", summary="Correos de demostración (vacío si CUENTAS_DEMO=0)")
def cuentas_demo():
    return [{"correo": correo, "rol": rol} for correo, _, rol in CUENTAS] if CUENTAS_DEMO else []
