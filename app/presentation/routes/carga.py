"""
Ruta de la vista "Carga de trabajo" (paso 2.1, HU20).

La ven quienes gestionan tareas: el jefe y los empleados con permiso, sobre
su área; el administrador elige el área. Desde acá se puede reasignar
(HU20, criterio 3) y descargar el reporte de tareas del área.
"""
from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from app.business import carga_service, permisos, roles, tarea_service, usuario_service

carga_bp = Blueprint("carga", __name__, url_prefix="/carga")


@carga_bp.route("/")
@login_required
def resumen():
    permisos.exigir(permisos.puede_crear_tareas(current_user))
    area = carga_service.area_para(current_user, request.args.get("area", type=int))
    personas = carga_service.resumen(current_user, area)
    max_abiertas, max_altas = carga_service.umbrales()
    es_admin = current_user.tiene_rol(roles.ADMINISTRADOR)
    return render_template(
        "carga/resumen.html", personas=personas, area=carga_service.obtener_area(area),
        areas=usuario_service.departamentos_asignables(current_user) if es_admin else [],
        candidatos=tarea_service.responsables_del_area(area),
        max_abiertas=max_abiertas, max_altas=max_altas, dias=carga_service.DIAS_COMPLETADAS)
