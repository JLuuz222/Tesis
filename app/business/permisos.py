"""
Quién puede gestionar a quién (paso 0.3).

Reglas acordadas por el equipo:
  * El Administrador gestiona a todos los usuarios, áreas y puestos.
  * El Jefe de área gestiona solo a los EMPLEADOS de SU área: no puede
    crear ni editar administradores ni otros jefes, ni mover a nadie de área.
  * El Empleado no gestiona usuarios.

Tareas (paso 1.1):
  * Gestionan las tareas de un área (cargar, modificar, cancelar, reasignar):
    el Administrador (todas las áreas), el Jefe de esa área y los empleados
    de esa área a los que se les dio el permiso gestiona_tareas.
  * Cualquier usuario ve las tareas de las que es responsable.
  * Paso 1.3: los empleados VEN las tareas de los compañeros de su área (y
    pueden comentarlas), para saber quién está con qué y no duplicar
    trabajo. Ver no habilita modificar ni cambiar estados.

Las rutas usan estas funciones para decidir qué mostrar, y los services las
vuelven a usar antes de guardar: aunque alguien arme el pedido a mano, el
permiso se controla igual.
"""
from app.business import roles


class SinPermiso(Exception):
    """El usuario no tiene permiso para esa acción. La ruta responde con 403."""


def puede_gestionar_usuarios(actor) -> bool:
    return actor.tiene_rol(roles.ADMINISTRADOR, roles.JEFE_DE_AREA)


def puede_gestionar_areas(actor) -> bool:
    return actor.tiene_rol(roles.ADMINISTRADOR)


def puede_gestionar_a(actor, usuario) -> bool:
    """¿actor puede editar, dar de baja o restablecer la clave de usuario?"""
    if actor.tiene_rol(roles.ADMINISTRADOR):
        return True
    if actor.tiene_rol(roles.JEFE_DE_AREA):
        return (usuario.id_departamento == actor.id_departamento
                and usuario.rol.nombre == roles.EMPLEADO)
    return False


def gestiona_tareas_del_area(actor, id_departamento: int) -> bool:
    """¿actor puede cargar, modificar, cancelar y reasignar tareas de esa área?

    Es el ÚNICO control de "gestión de tareas": todas las acciones del jefe
    sobre tareas lo usan, así el jefe y el empleado con permiso siguen
    siempre las mismas reglas.
    """
    if actor.tiene_rol(roles.ADMINISTRADOR):
        return True
    if actor.id_departamento != id_departamento:
        return False
    return actor.tiene_rol(roles.JEFE_DE_AREA) or bool(actor.gestiona_tareas)


def puede_crear_tareas(actor) -> bool:
    """Para mostrar u ocultar el botón "Nueva tarea": gestiona al menos su área."""
    return gestiona_tareas_del_area(actor, actor.id_departamento)


def puede_ver_tarea(actor, tarea) -> bool:
    """La ven quienes gestionan su área, todos los de su área y su responsable.

    Ver incluye comentar. El responsable se controla aparte porque podría
    estar en otra área si en el futuro se habilita el pase entre sectores.
    """
    if gestiona_tareas_del_area(actor, tarea.id_departamento):
        return True
    if actor.id_departamento == tarea.id_departamento:
        return True
    return tarea.responsable is not None and tarea.responsable.id_usuario == actor.id_usuario


def puede_crear_etiquetas(actor) -> bool:
    """Etiquetas (paso 1.4): las crea quien gestiona tareas."""
    return puede_crear_tareas(actor)


def puede_modificar_etiqueta(actor, etiqueta) -> bool:
    """La modifica o borra el Administrador o quien la creó (si sigue gestionando tareas)."""
    if actor.tiene_rol(roles.ADMINISTRADOR):
        return True
    return etiqueta.id_usuario_creador == actor.id_usuario and puede_crear_tareas(actor)


def exigir(condicion: bool) -> None:
    """Lanza SinPermiso si la condición no se cumple."""
    if not condicion:
        raise SinPermiso()
