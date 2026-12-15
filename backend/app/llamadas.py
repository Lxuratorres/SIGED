"""Llamada al encargado de un área cuando hay un atraso: qué se le dice, cómo se clasifica la causa
que cuenta y qué se recomienda.

En esta versión la llamada es simulada y la causa se reconoce por palabras clave. Para la llamada
telefónica real solo cambia quién hace la pregunta y trae la respuesta en texto: el resto es igual.
La llamada menciona la cama y la tarea pendiente, nunca al paciente.
"""
import re
import unicodedata
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import DEMO_TIME_FACTOR
from .estados import NOMBRES, SLA
from .models import Ajuste, Alerta, Cama, Cuenta, Llamada, PreguntaPendiente

# clave -> (causa, palabras que la delatan por su comienzo, sin tildes, recomendación)
CAUSAS = {
    "autorizacion": ("Autorización de la EPS pendiente", ["eps", "autoriz", "asegurador"],
                     "Pedir la autorización a la EPS desde que el egreso es probable, antes del alta médica."),
    "documentos": ("Documentos o firmas incompletos", ["document", "firma", "epicrisis", "soporte", "papel", "historia", "formula"],
                   "Revisar los documentos y las firmas el día anterior al egreso probable."),
    "personal": ("Falta de personal en el turno", ["personal", "turno", "ocupad", "gente", "auxiliar"],
                 "Reforzar el turno en las horas con más egresos, según el pronóstico de 24 horas."),
    "transporte": ("Familia o transporte sin llegar", ["famili", "transporte", "ambulancia", "acompanante", "recog"],
                   "Avisar a la familia y programar el transporte desde que el egreso es probable."),
    "insumos": ("Insumos o lencería sin llegar", ["insumo", "lenceria", "sabana", "material", "colchon"],
                "Dejar un juego de insumos y lencería listo por cada egreso probable del día."),
    "sistema": ("Falla del sistema", ["sistema", "hosvital", "internet", "impresora", "caid", "plataforma"],
                "Reportar la falla a TI y usar el registro manual mientras se soluciona."),
    "reparacion": ("Daño en la habitación", ["dano", "danad", "repar", "arregl", "fuga", "averia"],
                   "Revisar la habitación antes del egreso y programar la reparación con tiempo."),
}
OTRA = ("Otra causa", [], "Revisar el caso con el encargado del área: todavía no hay una recomendación para esta causa.")


def clasificar(respuesta: str) -> str:
    """Causa con más coincidencias en la respuesta; 'otra' si no se reconoce ninguna."""
    texto = unicodedata.normalize("NFD", respuesta.lower())
    palabras = re.findall(r"[a-z]+", "".join(c for c in texto if not unicodedata.combining(c)))
    puntos = {clave: sum(p.startswith(i) for p in palabras for i in inicios)
              for clave, (_, inicios, _) in CAUSAS.items()}
    mejor = max(puntos, key=puntos.get)
    return mejor if puntos[mejor] else "otra"


_NO_PUEDE = re.compile(r"\bno (te |le )?puedo (hablar|atender|contestar|responder)|\b(ahora|ahorita) no puedo"
                       r"|\bestoy (muy )?ocupad|\bllam(ame|eme|ar|a|e) (mas tarde|despues|luego)")


def no_puede_hablar(texto: str) -> bool:
    plano = unicodedata.normalize("NFD", texto.lower())
    return bool(_NO_PUEDE.search("".join(c for c in plano if not unicodedata.combining(c))))


def _tiempo_hablado(minutos: float) -> str:
    h, m = divmod(int(minutos), 60)
    partes = ([f"{h} hora{'s' * (h != 1)}"] if h else []) + ([f"{m} minuto{'s' * (m != 1)}"] if m or not h else [])
    return " y ".join(partes)


def pregunta(db: Session, alerta: Alerta) -> str:
    cama = db.get(Cama, alerta.cama_id)
    minutos = (datetime.now() - cama.estado_desde).total_seconds() / 60 * DEMO_TIME_FACTOR
    return (f"Hola, soy el asistente virtual de SIGED. La cama {cama.codigo} lleva {_tiempo_hablado(minutos)} "
            f"en {NOMBRES[alerta.estado]}. Está pendiente {SLA[alerta.estado]['tarea']}. ¿Qué está pasando?")


def intentos(db: Session) -> int:
    """Veces que se llama al encargado antes de escribirle por Telegram. Por defecto, una."""
    ajuste = db.get(Ajuste, "intentos_llamada")
    return ajuste.valor if ajuste else 1


def cambiar_intentos(db: Session, valor: int) -> int:
    db.merge(Ajuste(clave="intentos_llamada", valor=valor))
    db.commit()
    return valor


def iniciar(db: Session, alerta: Alerta, usuario: str) -> dict:
    if alerta.resuelta:
        raise ValueError("Esta alerta ya se resolvió")
    encargado = db.scalar(select(Cuenta).where(Cuenta.rol == alerta.rol_responsable, Cuenta.activa))
    llamada = Llamada(alerta_id=alerta.id, estado_cama=alerta.estado, usuario=usuario)
    db.add(llamada)
    db.commit()
    return {
        "id": llamada.id, "pregunta": pregunta(db, alerta),
        "encargado": encargado.nombre if encargado else "", "rol": alerta.rol_responsable,
        "intentos": intentos(db),
    }


def responder(db: Session, llamada: Llamada, respuesta: str) -> dict:
    if llamada.fin:
        raise ValueError("Esta llamada ya terminó")
    llamada.respuesta, llamada.causa, llamada.fin = respuesta.strip(), clasificar(respuesta), datetime.now()
    db.execute(delete(PreguntaPendiente).where(PreguntaPendiente.alerta_id == llamada.alerta_id))
    db.commit()
    return {**info(llamada), "despedida": "Gracias, queda registrado."}


def info(llamada: Llamada) -> dict:
    causa, _, recomendacion = CAUSAS.get(llamada.causa, OTRA)
    return {"respuesta": llamada.respuesta, "causa": causa, "recomendacion": recomendacion,
            "fecha": llamada.fin.isoformat(timespec="minutes")}


def ultima(db: Session, alerta: Alerta) -> dict | None:
    """Lo último que contó el encargado sobre esta alerta."""
    llamada = db.scalar(select(Llamada).where(Llamada.alerta_id == alerta.id, Llamada.fin.is_not(None))
                        .order_by(Llamada.id.desc()))
    return info(llamada) if llamada else None


def dejar_pendiente(db: Session, llamada: Llamada, alerta: Alerta) -> None:
    """Deja la pregunta en las alertas del área. Reemplaza otra pregunta anterior de la misma alerta."""
    if llamada.fin:
        raise ValueError("Esta llamada ya terminó")
    db.execute(delete(PreguntaPendiente).where(PreguntaPendiente.alerta_id == alerta.id))
    db.add(PreguntaPendiente(llamada_id=llamada.id, alerta_id=alerta.id, rol=alerta.rol_responsable))
    db.commit()


def esperando(db: Session, alerta: Alerta) -> bool:
    return db.scalar(select(PreguntaPendiente).where(PreguntaPendiente.alerta_id == alerta.id)) is not None


def pendientes(db: Session, rol: str) -> list[dict]:
    """Preguntas que el área tiene por responder."""
    filas = []
    for p in db.scalars(select(PreguntaPendiente).where(PreguntaPendiente.rol == rol).order_by(PreguntaPendiente.creada)):
        alerta = db.get(Alerta, p.alerta_id)
        filas.append({"id": p.llamada_id, "cama": db.get(Cama, alerta.cama_id).codigo, "estado": NOMBRES[alerta.estado],
                      "tarea": SLA[alerta.estado]["tarea"], "creada": p.creada.isoformat(timespec="minutes")})
    return filas


def resumen(db: Session) -> list[dict]:
    """Causas más repetidas en cada paso, con su recomendación: lo que SIGED aprende de las llamadas."""
    grupos: dict[tuple[str, str], int] = {}
    for ll in db.scalars(select(Llamada).where(Llamada.fin.is_not(None))):
        clave = (ll.estado_cama, ll.causa)
        grupos[clave] = grupos.get(clave, 0) + 1
    filas = []
    for (estado, clave), veces in sorted(grupos.items(), key=lambda g: -g[1]):
        causa, _, recomendacion = CAUSAS.get(clave, OTRA)
        filas.append({"paso": NOMBRES[estado], "causa": causa, "veces": veces, "recomendacion": recomendacion})
    return filas
