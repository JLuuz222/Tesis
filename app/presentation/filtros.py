"""
Filtros propios de Jinja2.

Un filtro transforma un valor dentro de una plantilla: {{ valor|filtro }}.
Los catálogos de la base guardan el color con un nombre en español
("rojo", "verde"); la pantalla usa las clases de color de Bootstrap
("danger", "success"). Este filtro traduce de uno a otro, así la base no
depende de Bootstrap: si mañana cambiamos de librería de estilos, solo se
toca este archivo.
"""
COLORES_BOOTSTRAP = {
    "gris": "secondary",
    "azul": "primary",
    "verde": "success",
    "rojo": "danger",
    "amarillo": "warning",
    "naranja": "warning",
    "celeste": "info",
    "negro": "dark",
}


def color_bootstrap(color: str | None) -> str:
    # .get(..., "secondary"): un color desconocido se muestra gris, no rompe la página.
    return COLORES_BOOTSTRAP.get((color or "").lower(), "secondary")


def registrar_filtros(app) -> None:
    app.jinja_env.filters["color_bootstrap"] = color_bootstrap
