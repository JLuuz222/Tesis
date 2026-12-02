"""
Rutas de tareas (Módulo 1).

Paso 1.1: listado y alta (HU01).
Paso 1.2: detalle, modificación, cambio de estado (HU03) y comentarios.

Las ve cualquier usuario con sesión: cada uno ve lo que le corresponde
(eso lo decide tarea_service). El alta la hacen quienes gestionan las
tareas de un área; si otro arma el pedido a mano, el service lanza
SinPermiso y errores.py responde 403.
"""
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.business import permisos, roles, tarea_service
from app.business.tarea_service import DatosTarea
from app.business.validaciones_usuario import ErrorDeValidacion
from app.presentation.forms import CambioEstadoForm, ComentarioForm, TareaForm

tareas_bp = Blueprint("tareas", __name__, url_prefix="/tareas")


def _cargar_opciones(form: TareaForm, tarea=None) -> None:
    """Llena los desplegables. Al modificar (tarea != None), los responsables
    posibles son las personas activas del área de la tarea."""
    if tarea is not None:
        responsables = tarea_service.responsables_del_area(tarea.id_departamento)
    else:
        responsables = tarea_service.responsables_asignables(current_user)
    if current_user.tiene_rol(roles.ADMINISTRADOR) and tarea is None:
        # El admin ve gente de todas las áreas: el área va adelante del nombre.
        etiqueta = lambda u: f"{u.departamento.nombre} · {u.apellido}, {u.nombre}"
    else:
        etiqueta = lambda u: f"{u.apellido}, {u.nombre}"
    form.id_responsable.choices = [(0, "(elegí el responsable)")] + [
        (u.id_usuario, etiqueta(u)) for u in responsables]
    form.id_prioridad.choices = [(p.id_prioridad, p.nombre) for p in tarea_service.prioridades()]


def _datos_del_form(form: TareaForm) -> DatosTarea:
    return DatosTarea(titulo=form.titulo.data, descripcion=form.descripcion.data,
                      id_prioridad=form.id_prioridad.data,
                      fecha_vencimiento=form.fecha_vencimiento.data,
                      id_responsable=form.id_responsable.data)


def _tarea_visible(id_tarea: int):
    """La tarea o 404 si no existe; 403 (SinPermiso) si el usuario no puede verla."""
    return tarea_service.obtener_para_ver(current_user, id_tarea) or abort(404)


@tareas_bp.route("/")
@login_required
def lista():
    tareas = tarea_service.listar(current_user)
    return render_template("tareas/lista.html", tareas=tareas)


@tareas_bp.route("/nueva", methods=["GET", "POST"])
@login_required
def nueva():
    # Si no gestiona tareas, ni siquiera ve el formulario.
    permisos.exigir(permisos.puede_crear_tareas(current_user))
    form = TareaForm()
    _cargar_opciones(form)
    if request.method == "GET":
        # Valores iniciales: prioridad Media y vencimiento en una semana a las 18 h.
        form.id_prioridad.data = next(
            (i for i, nombre in form.id_prioridad.choices if nombre == "Media"), None)
        en_una_semana = datetime.now() + timedelta(days=7)
        form.fecha_vencimiento.data = en_una_semana.replace(hour=18, minute=0, second=0,
                                                            microsecond=0)

    if form.validate_on_submit():
        try:
            tarea = tarea_service.crear(current_user, _datos_del_form(form), request.remote_addr)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
        else:
            # HU01, criterio 3: confirmación de la creación.
            flash(f"Se creó la tarea \"{tarea.titulo}\" para {tarea.responsable.nombre_completo}.",
                  "success")
            return redirect(url_for("tareas.lista"))
    return render_template("tareas/form.html", form=form)


@tareas_bp.route("/<int:id_tarea>")
@login_required
def detalle(id_tarea: int):
    tarea = _tarea_visible(id_tarea)
    return render_template(
        "tareas/detalle.html", tarea=tarea,
        puede_modificar=tarea_service.puede_modificar(current_user, tarea),
        estados_posibles=tarea_service.estados_posibles(current_user, tarea),
        form_estado=CambioEstadoForm(), form_comentario=ComentarioForm())


@tareas_bp.route("/<int:id_tarea>/editar", methods=["GET", "POST"])
@login_required
def editar(id_tarea: int):
    tarea = _tarea_visible(id_tarea)
    permisos.exigir(permisos.gestiona_tareas_del_area(current_user, tarea.id_departamento))
    if tarea.estado.es_final:
        flash(f"La tarea está {tarea.estado.nombre.lower()}: para modificarla, primero reabrila.",
              "warning")
        return redirect(url_for("tareas.detalle", id_tarea=id_tarea))

    form = TareaForm(obj=tarea)
    form.enviar.label.text = "Guardar cambios"
    _cargar_opciones(form, tarea)
    if request.method == "GET":
        form.id_responsable.data = tarea.responsable.id_usuario if tarea.responsable else 0

    if form.validate_on_submit():
        try:
            tarea_service.modificar(current_user, tarea, _datos_del_form(form), request.remote_addr)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
        else:
            flash("Se guardaron los cambios de la tarea.", "success")
            return redirect(url_for("tareas.detalle", id_tarea=id_tarea))
    return render_template("tareas/form.html", form=form, tarea=tarea)


@tareas_bp.route("/<int:id_tarea>/estado", methods=["POST"])
@login_required
def cambiar_estado(id_tarea: int):
    tarea = _tarea_visible(id_tarea)
    form = CambioEstadoForm()
    if not form.validate_on_submit():
        _flash_primer_error(form)
    else:
        try:
            tarea_service.cambiar_estado(current_user, tarea, request.form.get("id_estado", type=int),
                                         form.comentario.data, request.remote_addr)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
        else:
            flash(f"La tarea pasó a {tarea.estado.nombre}.", "success")
    # Post/Redirect/Get: siempre volvemos al detalle.
    return redirect(url_for("tareas.detalle", id_tarea=id_tarea))


@tareas_bp.route("/<int:id_tarea>/comentarios", methods=["POST"])
@login_required
def comentar(id_tarea: int):
    tarea = _tarea_visible(id_tarea)
    form = ComentarioForm()
    if not form.validate_on_submit():
        _flash_primer_error(form)
    else:
        try:
            tarea_service.comentar(current_user, tarea, form.texto.data)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
    # #comentarios: al volver, el navegador baja hasta la sección de comentarios.
    return redirect(url_for("tareas.detalle", id_tarea=id_tarea, _anchor="comentarios"))


def _flash_primer_error(form) -> None:
    """Muestra el primer error de validación del formulario (o el de CSRF)."""
    for errores in form.errors.values():
        flash(errores[0], "danger")
        return
