"""
Reportes y exportaciones (paso 2.1).

Reporte "TAREAS": una fila por tarea con su responsable, prioridad, estado
y fechas, para descargar en Excel o CSV y filtrar ahí. Propuesta de Gabriel
para la asignación de tareas: en vez de que el sistema asigne solo, el jefe
descarga la información y decide; además, los datos quedan disponibles para
armar otros reportes.

Esta capa arma los DATOS (qué filas y columnas). El formato del archivo
(Excel o CSV) lo resuelve la capa de presentación (presentation/exportacion.py).
"""
from dataclasses import asdict
from datetime import datetime

from app.business import auditoria_service, permisos, tarea_service
from app.business.tarea_service import FiltroTareas
from app.data.models import ReporteGenerado
from app.extensions import db

CODIGO_TAREAS = "TAREAS"

# Columnas del reporte, en orden. Las seis primeras (después del número) son
# las que definió el equipo; Vence y Área se agregan porque ayudan a decidir.
COLUMNAS_TAREAS = ["N°", "Responsable", "Tarea", "Prioridad", "Estado", "Fecha de actualización",
                   "Fecha de creación", "Vence", "Área"]


def filas_tareas(actor, filtro: FiltroTareas, formato: str, ip: str | None = None) -> list[list]:
    """Filas del reporte de tareas con los mismos filtros que la lista en pantalla.

    Lo pueden descargar quienes gestionan tareas. Queda registrado en
    reporte_generado (qué se exportó, con qué filtros) y en la auditoría.
    """
    permisos.exigir(permisos.puede_crear_tareas(actor))
    tareas = tarea_service.listar(actor, filtro)
    actualizadas = tarea_service.ultimas_actualizaciones(tareas)

    filas = []
    for t in tareas:
        filas.append([
            t.id_tarea,
            t.responsable.nombre_completo if t.responsable else "",
            t.titulo,
            t.prioridad.nombre,
            t.estado.nombre,
            actualizadas[t.id_tarea],
            t.fecha_creacion,
            t.fecha_vencimiento,
            t.departamento.nombre,
        ])

    # Los filtros se guardan como JSON en reporte_generado.parametros.
    parametros = {k: v for k, v in asdict(filtro).items() if v not in (None, "")}
    db.session.add(ReporteGenerado(codigo_reporte=CODIGO_TAREAS, id_usuario=actor.id_usuario,
                                   formato=formato, parametros=parametros))
    auditoria_service.registrar("exportar", "tarea", id_usuario=actor.id_usuario,
                                detalle=f"Reporte de tareas en {formato.upper()}: {len(filas)} filas, "
                                        f"filtros {parametros}"[:500], ip=ip)
    db.session.commit()
    return filas


def nombre_archivo(base: str, formato: str) -> str:
    """tareas_2026-12-17_0130.xlsx: con fecha y hora, para no pisar descargas anteriores."""
    return f"{base}_{datetime.now():%Y-%m-%d_%H%M}.{formato}"
