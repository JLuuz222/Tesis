"""
Rutas de tareas (Módulo 1).

Paso 1.1: listado y alta (HU01).
Paso 1.2: detalle, modificación, cambio de estado (HU03) y comentarios.
Paso 1.3: pestañas "Mis tareas" / "Tareas del área", filtros y orden (HU04,
HU19) y reasignación desde la lista.
Paso 1.4: etiquetas (HU22) y prioridad Alta destacada (HU14).
Paso 2.1: exportación de la lista a Excel o CSV.
Paso 2.2: asignación asistida (HU02): la carga de cada persona en el desplegable.

Las ve cualquier usuario con sesión: cada uno ve lo que le corresponde
(eso lo decide tarea_service). El alta la hacen quienes gestionan las
tareas de un área; si otro arma el pedido a mano, el service lanza
SinPermiso y errores.py responde 403.
"""
from datetime import datetime, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.business import (carga_service, etiqueta_service, permisos, reporte_service, roles, tarea_service,
                          usuario_service)
from app.business.tarea_service import DatosTarea, FiltroTareas
from app.business.validaciones_usuario import ErrorDeValidacion
from app.presentation import exportacion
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
        nombre = lambda u: f"{u.departamento.nombre} · {u.apellido}, {u.nombre}"
    else:
        nombre = lambda u: f"{u.apellido}, {u.nombre}"
    # HU02 (asignación asistida): junto a cada nombre, su carga actual. El
    # sistema no elige por el jefe: le muestra la información para decidir.
    carga = carga_service.carga_de(responsables)
    form.id_responsable.choices = [(0, "(elegí el responsable)")] + [
        (u.id_usuario, f"{nombre(u)} — {carga[u.id_usuario].texto()}") for u in responsables]
    form.id_responsable.description = ("Entre paréntesis, la carga actual de cada persona. "
                                       "⚠ = supera el umbral de tareas abiertas o de prioridad alta.")
    form.id_prioridad.choices = [(p.id_prioridad, p.nombre) for p in tarea_service.prioridades()]
    etiquetas = etiqueta_service.todas()
    form.ids_etiquetas.choices = [(e.id_etiqueta, e.nombre) for e in etiquetas]
    form.ids_etiquetas.description = "Todavía no hay etiquetas: se crean desde el menú Etiquetas."
    # Para pintar cada casilla con el color de su etiqueta.
    form.colores_etiqueta = {e.id_etiqueta: e.color for e in etiquetas}


def _datos_del_form(form: TareaForm) -> DatosTarea:
    return DatosTarea(titulo=form.titulo.data, descripcion=form.descripcion.data,
                      id_prioridad=form.id_prioridad.data,
                      fecha_vencimiento=form.fecha_vencimiento.data,
                      id_responsable=form.id_responsable.data,
                      ids_etiquetas=form.ids_etiquetas.data or [])


def _tarea_visible(id_tarea: int):
    """La tarea o 404 si no existe; 403 (SinPermiso) si el usuario no puede verla."""
    return tarea_service.obtener_para_ver(current_user, id_tarea) or abort(404)


def _filtro_desde_la_url() -> FiltroTareas:
    """Arma el filtro con los parámetros de la URL. Lo usan la lista y la
    exportación, así el archivo descargado trae exactamente lo que se ve."""
    # Los filtros viajan en la URL (GET): /tareas/?vista=area&estado=abiertas&orden=prioridad
    # Así una búsqueda se puede guardar en favoritos o compartir, y el botón
    # "atrás" del navegador funciona.
    args = request.args
    filtro = FiltroTareas(
        vista=args.get("vista") or tarea_service.vista_inicial(current_user),
        id_departamento=args.get("area", type=int),
        id_responsable=args.get("responsable", type=int),
        estado=args.get("estado", "abiertas"),
        id_prioridad=args.get("prioridad", type=int),
        id_etiqueta=args.get("etiqueta", type=int),
        vencimiento=args.get("vence", ""),
        orden=args.get("orden", "vencimiento"),
    )
    if filtro.vista not in ("mias", "area"):
        filtro.vista = "mias"
    return filtro


@tareas_bp.route("/")
@login_required
def lista():
    filtro = _filtro_desde_la_url()
    tareas = tarea_service.listar(current_user, filtro)

    # Datos para los desplegables de filtros.
    es_admin = current_user.tiene_rol(roles.ADMINISTRADOR)
    area = tarea_service.area_de_la_vista(current_user, filtro.id_departamento)
    personas = tarea_service.personas_del_area(area) if area else []

    # Para reasignar desde la lista: los candidatos de cada área que aparece.
    # (El admin con "todas las áreas" puede tener tareas de varias.)
    candidatos = {}
    if filtro.vista == "area":
        for t in tareas:
            if t.id_departamento not in candidatos and tarea_service.puede_modificar(current_user, t):
                candidatos[t.id_departamento] = tarea_service.responsables_del_area(t.id_departamento)

    return render_template(
        "tareas/lista.html", tareas=tareas, filtro=filtro, personas=personas,
        areas=usuario_service.departamentos_asignables(current_user) if es_admin else [],
        estados=tarea_service.estados(), prioridades=tarea_service.prioridades(),
        etiquetas=etiqueta_service.todas(),
        candidatos=candidatos)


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
        form.ids_etiquetas.data = [e.id_etiqueta for e in tarea.etiquetas]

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


@tareas_bp.route("/<int:id_tarea>/reasignar", methods=["POST"])
@login_required
def reasignar(id_tarea: int):
    """Reasignación rápida desde la lista del área (HU19, criterio 3)."""
    tarea = _tarea_visible(id_tarea)
    try:
        nuevo = tarea_service.reasignar(current_user, tarea,
                                        request.form.get("id_responsable", type=int),
                                        request.remote_addr)
    except ErrorDeValidacion as error:
        flash(str(error), "danger")
    else:
        flash(f"\"{tarea.titulo}\" quedó a cargo de {nuevo.nombre_completo}.", "success")
    # Vuelve a la lista con los mismos filtros que tenía (vienen en "volver").
    return redirect(_url_interna(request.form.get("volver")) or url_for("tareas.lista", vista="area"))


# Pantallas desde las que se puede reasignar y a las que se vuelve después.
_VUELTAS_PERMITIDAS = ("/tareas", "/carga")


def _url_interna(url: str | None) -> str | None:
    """Acepta solo direcciones de este sistema (como el "next" del login):
    evita que un formulario manipulado redirija a otro sitio."""
    if url and url.startswith(_VUELTAS_PERMITIDAS) and "//" not in url and "\\" not in url:
        return url
    return None


@tareas_bp.route("/exportar")
@login_required
def exportar():
    """Descarga la lista de tareas (con los filtros de la URL) en Excel o CSV."""
    formato = request.args.get("formato", "xlsx")
    if formato not in ("xlsx", "csv"):
        abort(404)
    filas = reporte_service.filas_tareas(current_user, _filtro_desde_la_url(), formato,
                                         request.remote_addr)
    columnas = reporte_service.COLUMNAS_TAREAS
    if formato == "xlsx":
        contenido = exportacion.a_xlsx("Tareas", columnas, filas)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        contenido = exportacion.a_csv(columnas, filas)
        tipo = "text/csv; charset=utf-8"
    # Content-Disposition: attachment hace que el navegador DESCARGUE el
    # archivo (con ese nombre) en lugar de intentar mostrarlo.
    nombre = reporte_service.nombre_archivo("tareas", formato)
    return Response(contenido, mimetype=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
