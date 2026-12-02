"""
Etiquetas personalizadas de las tareas (paso 1.4, HU22).

Reglas:
  * Son de todo el sistema (decisión del equipo): una etiqueta como
    "Compras + Marketing" sirve para tareas de las dos áreas.
  * Las crean quienes gestionan tareas (admin, jefes y empleados con
    permiso). Las modifica o borra el admin o quien la creó.
  * No puede haber dos con el mismo nombre, aunque cambien mayúsculas o
    acentos ("Urgente" y "urgente" son la misma).
"""
import re

from sqlalchemy import func, select

from app.business import auditoria_service, permisos, validaciones_usuario as v
from app.business.validaciones_usuario import ErrorDeValidacion
from app.data.models import Etiqueta, tarea_etiqueta
from app.extensions import db

# Colores disponibles (el filtro color_bootstrap los traduce para la pantalla).
COLORES = ["gris", "azul", "celeste", "verde", "amarillo", "rojo", "negro"]

# Letras (con acentos y ñ), números, espacios y unos pocos signos útiles
# ("Compras + Marketing", "En espera / proveedor"). Sin < > " ni otros
# caracteres que no aportan a un nombre corto.
_NOMBRE_VALIDO = re.compile(r"[\w áéíóúüñÁÉÍÓÚÜÑ+\-/.&()]+")


def todas() -> list[Etiqueta]:
    return list(db.session.scalars(select(Etiqueta).order_by(Etiqueta.nombre)))


def listar_con_uso() -> list[tuple[Etiqueta, int]]:
    """Cada etiqueta con la cantidad de tareas que la usan."""
    uso = (select(func.count()).select_from(tarea_etiqueta)
           .where(tarea_etiqueta.c.id_etiqueta == Etiqueta.id_etiqueta)
           .scalar_subquery())
    return list(db.session.execute(select(Etiqueta, uso).order_by(Etiqueta.nombre)).tuples())


def por_ids(ids: list[int]) -> list[Etiqueta]:
    """Las etiquetas elegidas en el formulario de tarea. Si alguna no existe
    (la borraron mientras se completaba el formulario), avisa."""
    ids = set(ids or [])
    if not ids:
        return []
    etiquetas = list(db.session.scalars(select(Etiqueta).where(Etiqueta.id_etiqueta.in_(ids))))
    if len(etiquetas) != len(ids):
        raise ErrorDeValidacion("Alguna de las etiquetas elegidas ya no existe. Revisá la selección.")
    return etiquetas


def _validar(nombre: str, color: str, id_propio: int | None = None) -> tuple[str, str]:
    # " ".join(split()) deja un solo espacio entre palabras: "En   espera" -> "En espera".
    nombre = " ".join(v.texto_obligatorio(nombre, "El nombre", 50).split())
    if len(nombre) < 2:
        raise ErrorDeValidacion("El nombre tiene que tener al menos 2 caracteres.")
    if not _NOMBRE_VALIDO.fullmatch(nombre):
        raise ErrorDeValidacion("El nombre solo admite letras, números, espacios y + - / . & ( ).")
    if color not in COLORES:
        raise ErrorDeValidacion("Elegí un color de la lista.")
    # La comparación la hace MySQL: la base usa la intercalación
    # utf8mb4_0900_ai_ci ("ai" = sin distinguir acentos, "ci" = sin distinguir
    # mayúsculas), así que 'urgente' = 'Urgente' = 'URGENTÉ'.
    otra = db.session.scalar(select(Etiqueta).where(Etiqueta.nombre == nombre))
    if otra is not None and otra.id_etiqueta != id_propio:
        raise ErrorDeValidacion(f"Ya existe la etiqueta \"{otra.nombre}\".")
    return nombre, color


def crear(actor, nombre: str, color: str, ip: str | None = None) -> Etiqueta:
    permisos.exigir(permisos.puede_crear_etiquetas(actor))
    nombre, color = _validar(nombre, color)
    etiqueta = Etiqueta(nombre=nombre, color=color, id_usuario_creador=actor.id_usuario)
    db.session.add(etiqueta)
    db.session.flush()
    auditoria_service.registrar("crear", "etiqueta", id_usuario=actor.id_usuario,
                                id_entidad=etiqueta.id_etiqueta, detalle=f"Alta de '{nombre}'", ip=ip)
    db.session.commit()
    return etiqueta


def obtener_para_modificar(actor, id_etiqueta: int) -> Etiqueta | None:
    etiqueta = db.session.get(Etiqueta, id_etiqueta)
    if etiqueta is not None:
        permisos.exigir(permisos.puede_modificar_etiqueta(actor, etiqueta))
    return etiqueta


def modificar(actor, etiqueta: Etiqueta, nombre: str, color: str, ip: str | None = None) -> None:
    permisos.exigir(permisos.puede_modificar_etiqueta(actor, etiqueta))
    nombre, color = _validar(nombre, color, etiqueta.id_etiqueta)
    detalle = f"'{etiqueta.nombre}' → '{nombre}', color {etiqueta.color} → {color}"
    etiqueta.nombre, etiqueta.color = nombre, color
    auditoria_service.registrar("modificar", "etiqueta", id_usuario=actor.id_usuario,
                                id_entidad=etiqueta.id_etiqueta, detalle=detalle, ip=ip)
    db.session.commit()


def eliminar(actor, etiqueta: Etiqueta, ip: str | None = None) -> int:
    """Borra la etiqueta y la quita de las tareas que la tenían.

    Acá sí es un borrado físico (no lógico): una etiqueta es solo una forma
    de clasificar, no tiene historial propio que conservar. La base borra
    sola las filas de tarea_etiqueta (ON DELETE CASCADE en der_v3.sql).
    Devuelve en cuántas tareas estaba.
    """
    permisos.exigir(permisos.puede_modificar_etiqueta(actor, etiqueta))
    en_uso = db.session.scalar(select(func.count()).select_from(tarea_etiqueta)
                               .where(tarea_etiqueta.c.id_etiqueta == etiqueta.id_etiqueta))
    auditoria_service.registrar("eliminar", "etiqueta", id_usuario=actor.id_usuario,
                                id_entidad=etiqueta.id_etiqueta,
                                detalle=f"Baja de '{etiqueta.nombre}' (estaba en {en_uso} tareas)", ip=ip)
    db.session.delete(etiqueta)
    db.session.commit()
    return en_uso
