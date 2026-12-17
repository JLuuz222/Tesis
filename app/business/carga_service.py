"""
Carga de trabajo del equipo (paso 2.1, HU20).

Paso 2.2 (HU02, asignación asistida): carga_de() da la carga resumida de
varias personas a la vez, para mostrarla al elegir el responsable de una tarea.

Para cada persona de un área calcula cuántas tareas tiene en cada estado,
cuántas son de prioridad alta y cuántas están vencidas, y la marca como
"sobrecargada" si supera alguno de los umbrales de la tabla parametro.

Decisión del equipo: la carga NO se resume en un solo número (por ejemplo,
"puntos"). Dos tareas de prioridad alta pueden pesar más que cinco de
prioridad baja, y eso lo evalúa mejor el jefe con la información a la vista.
Por eso se muestran los conteos por separado.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import case, func, or_, select

from app.business import estados_tarea as E
from app.business import parametro_service, permisos, roles
from app.data.models import Asignacion, Departamento, EstadoTarea, Prioridad, Tarea, Usuario
from app.extensions import db

DIAS_COMPLETADAS = 30   # "Completadas" cuenta las cerradas en los últimos 30 días


@dataclass
class CargaPersona:
    usuario: Usuario
    pendientes: int = 0
    en_progreso: int = 0
    bloqueadas: int = 0
    altas: int = 0          # abiertas de prioridad Alta
    vencidas: int = 0       # abiertas con el vencimiento ya pasado
    completadas: int = 0    # completadas en los últimos DIAS_COMPLETADAS días
    tareas_abiertas: list = field(default_factory=list)
    motivos: list = field(default_factory=list)   # por qué está sobrecargada

    @property
    def abiertas(self) -> int:
        return self.pendientes + self.en_progreso + self.bloqueadas

    @property
    def sobrecargada(self) -> bool:
        return bool(self.motivos)


def umbrales() -> tuple[int, int]:
    """(tareas abiertas, tareas de prioridad alta) a partir de las cuales se
    marca sobrecarga. Si el parámetro falta o no es un número, usa 10 y 3."""
    def entero(clave, por_defecto):
        try:
            return int(parametro_service.obtener(clave, str(por_defecto)))
        except (TypeError, ValueError):
            return por_defecto
    return entero("umbral_tareas_abiertas", 10), entero("umbral_tareas_alta", 3)


def area_para(actor, id_departamento: int | None) -> int:
    """Área que muestra la vista. El admin elige (por defecto, la suya); el
    resto ve SIEMPRE la propia, aunque pida otra en la URL."""
    if actor.tiene_rol(roles.ADMINISTRADOR) and id_departamento:
        return id_departamento
    return actor.id_departamento


def obtener_area(id_departamento: int) -> Departamento | None:
    return db.session.get(Departamento, id_departamento)


def resumen(actor, id_departamento: int) -> list[CargaPersona]:
    """Carga de cada persona del área, ordenada de mayor a menor carga."""
    permisos.exigir(permisos.gestiona_tareas_del_area(actor, id_departamento))
    hace_n_dias = datetime.now() - timedelta(days=DIAS_COMPLETADAS)

    # Tareas del área asignadas a alguien: las abiertas, y las completadas
    # en los últimos días. Se trae todo en UNA consulta y se cuenta en Python
    # (un área tiene, a lo sumo, algunos cientos de tareas abiertas).
    consulta = (select(Tarea, Asignacion.id_usuario)
                .join(Asignacion, (Asignacion.id_tarea == Tarea.id_tarea) & Asignacion.activa.is_(True))
                .join(Tarea.estado).join(Tarea.prioridad)
                .where(Tarea.id_departamento == id_departamento, Tarea.archivada.is_(False),
                       or_(EstadoTarea.es_final.is_(False),
                           (EstadoTarea.nombre == E.COMPLETADA) & (Tarea.fecha_cierre >= hace_n_dias)))
                .order_by(Prioridad.nivel.desc(), Tarea.fecha_vencimiento))

    # Las personas activas del área, aunque no tengan tareas (carga cero).
    personas = {u.id_usuario: CargaPersona(u) for u in db.session.scalars(
        select(Usuario).where(Usuario.id_departamento == id_departamento, Usuario.activo.is_(True)))}

    ahora = datetime.now()
    for tarea, id_usuario in db.session.execute(consulta):
        if id_usuario not in personas:
            # Alguien dado de baja (o que cambió de área) que todavía tiene
            # tareas abiertas a su nombre: se muestra igual, para reasignarlas.
            personas[id_usuario] = CargaPersona(db.session.get(Usuario, id_usuario))
        c = personas[id_usuario]
        nombre = tarea.estado.nombre
        if nombre == E.COMPLETADA:
            c.completadas += 1
            continue
        if nombre == E.PENDIENTE:
            c.pendientes += 1
        elif nombre == E.EN_PROGRESO:
            c.en_progreso += 1
        elif nombre == E.BLOQUEADA:
            c.bloqueadas += 1
        if tarea.prioridad.es_alta:
            c.altas += 1
        if tarea.fecha_vencimiento < ahora:
            c.vencidas += 1
        c.tareas_abiertas.append(tarea)

    # HU20, criterio 2: resaltar a quien supere un umbral.
    max_abiertas, max_altas = umbrales()
    for c in personas.values():
        if c.abiertas > max_abiertas:
            c.motivos.append(f"más de {max_abiertas} tareas abiertas")
        if c.altas > max_altas:
            c.motivos.append(f"más de {max_altas} de prioridad alta")
        if not c.usuario.activo:
            c.motivos.append("está dado de baja y tiene tareas")

    return sorted(personas.values(),
                  key=lambda c: (-c.altas, -c.abiertas, c.usuario.apellido, c.usuario.nombre))


@dataclass
class CargaResumida:
    abiertas: int = 0
    altas: int = 0
    sobrecargada: bool = False

    def texto(self) -> str:
        """'4 abiertas (2 altas) ⚠' para mostrar junto al nombre."""
        if not self.abiertas:
            return "sin tareas abiertas"
        t = f"{self.abiertas} {'abierta' if self.abiertas == 1 else 'abiertas'}"
        if self.altas:
            t += f" ({self.altas} {'alta' if self.altas == 1 else 'altas'})"
        return t + (" ⚠" if self.sobrecargada else "")


def carga_de(usuarios) -> dict[int, CargaResumida]:
    """Tareas abiertas y de prioridad alta de cada usuario, en UNA consulta.

    GROUP BY usuario con dos conteos: COUNT(*) cuenta todas las abiertas, y
    SUM(CASE ...) suma 1 solo cuando la prioridad es Alta. Así no hace falta
    una consulta por persona.
    """
    ids = [u.id_usuario for u in usuarios]
    resultado = {i: CargaResumida() for i in ids}
    if not ids:
        return resultado
    es_alta = case((Prioridad.nivel >= Prioridad.NIVEL_ALTA, 1), else_=0)
    consulta = (select(Asignacion.id_usuario, func.count(Tarea.id_tarea), func.sum(es_alta))
                .join(Tarea, Tarea.id_tarea == Asignacion.id_tarea)
                .join(Tarea.estado).join(Tarea.prioridad)
                .where(Asignacion.activa.is_(True), Asignacion.id_usuario.in_(ids),
                       EstadoTarea.es_final.is_(False), Tarea.archivada.is_(False))
                .group_by(Asignacion.id_usuario))
    max_abiertas, max_altas = umbrales()
    for id_usuario, abiertas, altas in db.session.execute(consulta):
        altas = int(altas or 0)
        resultado[id_usuario] = CargaResumida(abiertas, altas, abiertas > max_abiertas or altas > max_altas)
    return resultado
