"""
Rutas de etiquetas (paso 1.4, HU22): lista con alta, modificación y baja.

Las ven quienes gestionan tareas. Los permisos finos (quién modifica o
borra cada etiqueta) los controla etiqueta_service.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.business import etiqueta_service, permisos
from app.business.validaciones_usuario import ErrorDeValidacion
from app.presentation.forms import EtiquetaForm

etiquetas_bp = Blueprint("etiquetas", __name__, url_prefix="/etiquetas")


def _form() -> EtiquetaForm:
    form = EtiquetaForm()
    form.color.choices = [(c, c.capitalize()) for c in etiqueta_service.COLORES]
    return form


@etiquetas_bp.route("/", methods=["GET", "POST"])
@login_required
def lista():
    permisos.exigir(permisos.puede_crear_etiquetas(current_user))
    form = _form()
    if form.validate_on_submit():
        try:
            etiqueta = etiqueta_service.crear(current_user, form.nombre.data, form.color.data,
                                              request.remote_addr)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
        else:
            flash(f"Se creó la etiqueta \"{etiqueta.nombre}\".", "success")
            return redirect(url_for("etiquetas.lista"))
    return render_template("etiquetas/lista.html", form=form,
                           etiquetas=etiqueta_service.listar_con_uso())


@etiquetas_bp.route("/<int:id_etiqueta>/editar", methods=["GET", "POST"])
@login_required
def editar(id_etiqueta: int):
    etiqueta = etiqueta_service.obtener_para_modificar(current_user, id_etiqueta) or abort(404)
    form = _form()
    if request.method == "GET":
        form.nombre.data, form.color.data = etiqueta.nombre, etiqueta.color
    if form.validate_on_submit():
        try:
            etiqueta_service.modificar(current_user, etiqueta, form.nombre.data, form.color.data,
                                       request.remote_addr)
        except ErrorDeValidacion as error:
            flash(str(error), "danger")
        else:
            flash("Se guardaron los cambios de la etiqueta.", "success")
            return redirect(url_for("etiquetas.lista"))
    return render_template("etiquetas/form.html", form=form, etiqueta=etiqueta)


@etiquetas_bp.route("/<int:id_etiqueta>/eliminar", methods=["POST"])
@login_required
def eliminar(id_etiqueta: int):
    etiqueta = etiqueta_service.obtener_para_modificar(current_user, id_etiqueta) or abort(404)
    nombre = etiqueta.nombre
    en_uso = etiqueta_service.eliminar(current_user, etiqueta, request.remote_addr)
    flash(f"Se eliminó la etiqueta \"{nombre}\"" + (f" (se quitó de {en_uso} tareas)." if en_uso else "."),
          "success")
    return redirect(url_for("etiquetas.lista"))
