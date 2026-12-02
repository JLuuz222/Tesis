"""
Gestión de tareas (Módulo 1).

Paso 1.1: alta de una tarea con su responsable (HU01) y el listado de las
tareas que cada usuario puede ver.
Paso 1.2: detalle, modificación (incluido el cambio de responsable), cambio
de estado con historial (HU03) y comentarios.

Igual que en usuario_service, cada función recibe el "actor" (current_user)
para controlar permisos y dejarlo registrado. Los permisos están en
permisos.py; acá solo se usan.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.business import auditoria_service, estados_tarea, permisos, roles, validaciones_usuario as v
from app.business.validaciones_usuario import ErrorDeValidacion
from app.data.models import (Asignacion, Comentario, Departamento, EstadoTarea, HistorialTarea,
                             Prioridad, Tarea, Usuario)
from app.extensions import db


@dataclass
class DatosTarea:
    """Los datos del formulario de tarea, separados de WTForms (como DatosUsuario)."""
    titulo: str
    id_prioridad: int
    fecha_vencimiento: datetime | None
    id_responsable: int
    descripcion: str | None = None


# --- Catálogos y opciones de los formularios ------------------------------------

def prioridades() -> list[Prioridad]:
    """Baja, Media, Alta (de menor a mayor nivel)."""
    return list(db.session.scalars(select(Prioridad).order_by(Prioridad.nivel)))


def estado_por_nombre(nombre: str) -> EstadoTarea:
    estado = db.session.scalar(select(EstadoTarea).where(EstadoTarea.nombre == nombre))
    if estado is None:
        # Solo pasa si alguien borró o renombró un estado en la base.
        raise RuntimeError(f"Falta el estado '{nombre}' en la tabla estado_tarea.")
    return estado


def responsables_asignables(actor) -> list[Usuario]:
    """Usuarios activos a los que el actor puede asignar una tarea.

    El Administrador, a cualquiera; el Jefe y el empleado con permiso, a
    cualquier persona activa de su área (incluidos ellos mismos).
    """
    consulta = (select(Usuario).join(Usuario.departamento)
                .where(Usuario.activo.is_(True), Departamento.activo.is_(True))
                .order_by(Departamento.nombre, Usuario.apellido, Usuario.nombre))
    if not actor.tiene_rol(roles.ADMINISTRADOR):
        consulta = consulta.where(Usuario.id_departamento == actor.id_departamento)
    return list(db.session.scalars(consulta))


def responsables_del_area(id_departamento: int) -> list[Usuario]:
    """Usuarios activos de un área: candidatos a responsable al modificar una tarea.

    Al modificar, el responsable nuevo tiene que ser de la misma área: pasar
    una tarea a otra área es el "pase entre sectores", que se define más
    adelante.
    """
    return list(db.session.scalars(
        select(Usuario).where(Usuario.activo.is_(True), Usuario.id_departamento == id_departamento)
        .order_by(Usuario.apellido, Usuario.nombre)))


# --- Consultas ------------------------------------------------------------------

def _consulta_visibles(actor):
    """SELECT de las tareas que el actor puede ver (sin las archivadas).

    * Administrador: todas.
    * Jefe o empleado con permiso: las de su área, más las que tenga asignadas
      en otra área.
    * Resto: solo las que tiene asignadas.
    """
    consulta = (select(Tarea)
                .where(Tarea.archivada.is_(False))
                # selectinload trae los responsables de todas las tareas en UNA
                # consulta extra, en vez de una consulta por cada fila.
                .options(selectinload(Tarea.asignacion_activa)))
    if actor.tiene_rol(roles.ADMINISTRADOR):
        return consulta

    # Subconsulta: ids de las tareas cuyo responsable actual es el actor.
    mias = select(Asignacion.id_tarea).where(Asignacion.id_usuario == actor.id_usuario,
                                             Asignacion.activa.is_(True))
    if permisos.gestiona_tareas_del_area(actor, actor.id_departamento):
        return consulta.where(or_(Tarea.id_departamento == actor.id_departamento,
                                  Tarea.id_tarea.in_(mias)))
    return consulta.where(Tarea.id_tarea.in_(mias))


def listar(actor) -> list[Tarea]:
    """Tareas visibles: primero las que siguen abiertas, por vencimiento.

    Los filtros (por estado, empleado, etiqueta) llegan en el paso 1.3.
    """
    consulta = (_consulta_visibles(actor)
                .join(Tarea.estado)
                .order_by(EstadoTarea.es_final, Tarea.fecha_vencimiento))
    return list(db.session.scalars(consulta))


def contar_abiertas_de(usuario) -> int:
    """Cuántas tareas sin terminar tiene asignadas el usuario (para el inicio)."""
    # COUNT en la base: no hace falta traer las tareas para contarlas.
    consulta = (select(func.count(Tarea.id_tarea)).select_from(Tarea).join(Tarea.estado)
                .join(Asignacion, Asignacion.id_tarea == Tarea.id_tarea)
                .where(Asignacion.id_usuario == usuario.id_usuario, Asignacion.activa.is_(True),
                       EstadoTarea.es_final.is_(False), Tarea.archivada.is_(False)))
    return db.session.scalar(consulta)


# --- Validaciones comunes de alta y modificación ---------------------------------

def _validar_campos(datos: DatosTarea) -> dict:
    """Título, descripción y prioridad: iguales en el alta y en la modificación."""
    prioridad = db.session.get(Prioridad, datos.id_prioridad or 0)
    if prioridad is None:
        raise ErrorDeValidacion("Elegí la prioridad.")
    return {
        "titulo": v.texto_obligatorio(datos.titulo, "El título", 200),
        "descripcion": v.texto_opcional(datos.descripcion, "La descripción", 5000),
        "prioridad": prioridad,
    }


def _validar_vencimiento(fecha: datetime | None) -> datetime:
    # HU01, criterio 2: el vencimiento no puede ser anterior al momento actual.
    if fecha is None:
        raise ErrorDeValidacion("Ingresá la fecha y hora de vencimiento.")
    if fecha <= datetime.now():
        raise ErrorDeValidacion("La fecha de vencimiento tiene que ser posterior a este momento.")
    return fecha


def _validar_responsable(id_responsable: int | None) -> Usuario:
    responsable = db.session.get(Usuario, id_responsable or 0)
    if responsable is None:
        raise ErrorDeValidacion("Elegí el responsable de la tarea.")
    if not responsable.activo:
        raise ErrorDeValidacion(f"{responsable.nombre_completo} está dado de baja.")
    return responsable


# --- Alta (HU01) ----------------------------------------------------------------

def crear(actor, datos: DatosTarea, ip: str | None = None) -> Tarea:
    """Crea la tarea en estado Pendiente, con su responsable y su historial.

    Todo se guarda en una sola transacción (un solo commit): la tarea, su
    asignación, el primer registro del historial y la auditoría. Si algo
    falla, no queda una tarea a medias (por ejemplo, sin responsable).
    """
    permisos.exigir(permisos.puede_crear_tareas(actor))
    limpio = _validar_campos(datos)
    vencimiento = _validar_vencimiento(datos.fecha_vencimiento)
    responsable = _validar_responsable(datos.id_responsable)
    # El actor tiene que gestionar las tareas del área del responsable. Si no,
    # es un pedido armado a mano (el desplegable no lo ofrece): 403.
    permisos.exigir(permisos.gestiona_tareas_del_area(actor, responsable.id_departamento))
    pendiente = estado_por_nombre(estados_tarea.PENDIENTE)

    tarea = Tarea(
        **limpio, estado=pendiente, fecha_vencimiento=vencimiento,
        # La tarea pertenece al área de su responsable.
        id_departamento=responsable.id_departamento,
        id_usuario_creador=actor.id_usuario,
    )
    db.session.add(tarea)
    # flush() manda el INSERT sin confirmar la transacción: así MySQL ya le
    # asignó el id_tarea, que necesitamos para la asignación y el historial.
    db.session.flush()

    db.session.add(Asignacion(id_tarea=tarea.id_tarea, id_usuario=responsable.id_usuario,
                              id_usuario_asignador=actor.id_usuario, tipo="manual"))
    db.session.add(HistorialTarea(id_tarea=tarea.id_tarea, id_usuario=actor.id_usuario,
                                  id_estado_anterior=None, id_estado_nuevo=pendiente.id_estado,
                                  descripcion_cambio="Tarea creada"))
    auditoria_service.registrar(
        "crear", "tarea", id_usuario=actor.id_usuario, id_entidad=tarea.id_tarea,
        detalle=f"Alta de '{tarea.titulo}' para {responsable.nombre_completo}", ip=ip)
    db.session.commit()
    return tarea


# --- Detalle ----------------------------------------------------------------------

def obtener_para_ver(actor, id_tarea: int) -> Tarea | None:
    """La tarea, si el actor puede verla (si no, SinPermiso). None si no existe."""
    tarea = db.session.get(Tarea, id_tarea)
    if tarea is None:
        return None
    permisos.exigir(permisos.puede_ver_tarea(actor, tarea))
    return tarea


def puede_modificar(actor, tarea: Tarea) -> bool:
    """Gestiona el área y la tarea no terminó (una terminada primero se reabre)."""
    return (permisos.gestiona_tareas_del_area(actor, tarea.id_departamento)
            and not tarea.estado.es_final)


# --- Modificación -------------------------------------------------------------------

def modificar(actor, tarea: Tarea, datos: DatosTarea, ip: str | None = None) -> Tarea:
    """Cambia título, descripción, prioridad, vencimiento y/o responsable."""
    permisos.exigir(permisos.gestiona_tareas_del_area(actor, tarea.id_departamento))
    if tarea.estado.es_final:
        raise ErrorDeValidacion(
            f"La tarea está {tarea.estado.nombre.lower()}: para modificarla, primero reabrila.")
    limpio = _validar_campos(datos)

    # El vencimiento solo se controla si cambió: una tarea ya vencida se puede
    # modificar (por ejemplo, subirle la prioridad) sin que obligue a moverle
    # la fecha. Si se cambia, la nueva tiene que ser futura.
    # El formulario trabaja con minutos (sin segundos), así que se compara
    # al minuto: si no se tocó la fecha, se conserva la guardada.
    if not _mismo_minuto(datos.fecha_vencimiento, tarea.fecha_vencimiento):
        limpio["fecha_vencimiento"] = _validar_vencimiento(datos.fecha_vencimiento)

    responsable = _validar_responsable(datos.id_responsable)
    if responsable.id_departamento != tarea.id_departamento:
        raise ErrorDeValidacion(
            f"El responsable tiene que ser del área {tarea.departamento.nombre}.")

    # Recién acá, con TODAS las validaciones pasadas, se toca la tarea: si algo
    # fallaba antes, la tarea quedaba exactamente como estaba.
    cambios = [campo for campo, valor in limpio.items() if getattr(tarea, campo) != valor]
    for campo, valor in limpio.items():
        setattr(tarea, campo, valor)

    anterior = tarea.responsable
    if anterior is None or anterior.id_usuario != responsable.id_usuario:
        _reasignar(actor, tarea, responsable)
        cambios.append(f"responsable ({anterior.nombre_completo if anterior else '-'} → "
                       f"{responsable.nombre_completo})")

    auditoria_service.registrar(
        "modificar", "tarea", id_usuario=actor.id_usuario, id_entidad=tarea.id_tarea,
        detalle="Cambió: " + (", ".join(cambios) if cambios else "nada"), ip=ip)
    db.session.commit()
    return tarea


def _mismo_minuto(a: datetime | None, b: datetime | None) -> bool:
    if a is None or b is None:
        return a is b
    return a.replace(second=0, microsecond=0) == b.replace(second=0, microsecond=0)


def _reasignar(actor, tarea: Tarea, nuevo: Usuario) -> None:
    """Cierra la asignación vigente y abre una nueva.

    No se borra ni se pisa la anterior: queda con activa = 0 y su fecha de
    fin, así se conserva quién tuvo la tarea y durante cuánto tiempo.
    """
    ahora = datetime.now()
    if tarea.asignacion_activa is not None:
        tarea.asignacion_activa.activa = False
        tarea.asignacion_activa.fecha_fin = ahora
    db.session.add(Asignacion(id_tarea=tarea.id_tarea, id_usuario=nuevo.id_usuario,
                              id_usuario_asignador=actor.id_usuario, tipo="manual"))
    db.session.flush()
    # asignacion_activa es una relación de solo lectura que ya estaba cargada:
    # expire() hace que la próxima vez se vuelva a leer de la base.
    db.session.expire(tarea, ["asignacion_activa", "asignaciones"])


# --- Cambio de estado (HU03) ----------------------------------------------------------

E = estados_tarea
# A qué estados puede pasar el RESPONSABLE desde cada estado.
_TRANSICIONES_RESPONSABLE = {
    E.PENDIENTE: [E.EN_PROGRESO, E.COMPLETADA],
    E.EN_PROGRESO: [E.PENDIENTE, E.COMPLETADA],
}
# Lo que además pueden hacer quienes gestionan el área: cancelar y reabrir.
_TRANSICIONES_GESTOR = {
    E.PENDIENTE: [E.CANCELADA],
    E.EN_PROGRESO: [E.CANCELADA],
    E.BLOQUEADA: [E.PENDIENTE, E.EN_PROGRESO, E.CANCELADA],
    E.COMPLETADA: [E.PENDIENTE],   # reabrir
    E.CANCELADA: [E.PENDIENTE],    # reabrir
}


def _es_responsable(actor, tarea: Tarea) -> bool:
    return tarea.responsable is not None and tarea.responsable.id_usuario == actor.id_usuario


def _requiere_motivo(anterior: EstadoTarea, nuevo: EstadoTarea) -> bool:
    """Cancelar y reabrir son decisiones que tienen que quedar explicadas."""
    return nuevo.nombre == E.CANCELADA or anterior.es_final


def estados_posibles(actor, tarea: Tarea) -> list[EstadoTarea]:
    """Estados a los que el actor puede pasar la tarea, en el orden del catálogo.

    El responsable usa las transiciones básicas. Quien gestiona el área usa
    esas mismas (puede actualizar el estado en nombre del responsable) más
    cancelar y reabrir.
    """
    actual = tarea.estado.nombre
    nombres = set()
    gestiona = permisos.gestiona_tareas_del_area(actor, tarea.id_departamento)
    if _es_responsable(actor, tarea) or gestiona:
        nombres.update(_TRANSICIONES_RESPONSABLE.get(actual, []))
    if gestiona:
        nombres.update(_TRANSICIONES_GESTOR.get(actual, []))
    if not nombres:
        return []
    return list(db.session.scalars(
        select(EstadoTarea).where(EstadoTarea.nombre.in_(nombres)).order_by(EstadoTarea.orden)))


def cambiar_estado(actor, tarea: Tarea, id_estado: int, comentario: str | None,
                   ip: str | None = None) -> None:
    permisos.exigir(permisos.puede_ver_tarea(actor, tarea))
    anterior = tarea.estado
    nuevo = db.session.get(EstadoTarea, id_estado or 0)
    if nuevo is None or nuevo not in estados_posibles(actor, tarea):
        destino = nuevo.nombre if nuevo else "ese estado"
        raise ErrorDeValidacion(f"No podés pasar la tarea de {anterior.nombre} a {destino}.")

    comentario = v.texto_opcional(comentario, "El comentario", 255)
    if _requiere_motivo(anterior, nuevo) and not comentario:
        accion = "cancelar" if nuevo.nombre == E.CANCELADA else "reabrir"
        raise ErrorDeValidacion(f"Para {accion} la tarea, escribí el motivo.")

    ahora = datetime.now()
    tarea.estado = nuevo
    # fecha_inicio: la PRIMERA vez que se empezó (no se pisa si vuelve a empezar).
    if nuevo.nombre == E.EN_PROGRESO and tarea.fecha_inicio is None:
        tarea.fecha_inicio = ahora
    # fecha_cierre: cuándo terminó. Si se reabre, deja de estar cerrada.
    tarea.fecha_cierre = ahora if nuevo.es_final else None

    # HU03, criterio 2: fecha y hora exacta de cada cambio de estado.
    db.session.add(HistorialTarea(id_tarea=tarea.id_tarea, id_usuario=actor.id_usuario,
                                  id_estado_anterior=anterior.id_estado,
                                  id_estado_nuevo=nuevo.id_estado, descripcion_cambio=comentario,
                                  fecha_cambio=ahora))
    auditoria_service.registrar(
        "modificar", "tarea", id_usuario=actor.id_usuario, id_entidad=tarea.id_tarea,
        detalle=f"Estado: {anterior.nombre} → {nuevo.nombre}", ip=ip)
    db.session.commit()
    # (HU03, criterio 3: avisar al jefe cuando se completa. Llega con el
    #  módulo de notificaciones.)


# --- Comentarios ------------------------------------------------------------------

def comentar(actor, tarea: Tarea, texto: str) -> Comentario:
    """Cualquiera que pueda ver la tarea puede comentarla.

    No se registra en la auditoría: el comentario ya guarda quién y cuándo.
    """
    permisos.exigir(permisos.puede_ver_tarea(actor, tarea))
    comentario = Comentario(id_tarea=tarea.id_tarea, id_usuario=actor.id_usuario,
                            texto=v.texto_obligatorio(texto, "El comentario", 1000))
    db.session.add(comentario)
    db.session.commit()
    return comentario
