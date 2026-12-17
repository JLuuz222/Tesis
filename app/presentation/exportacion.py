"""
Generación de archivos para descargar: Excel (.xlsx) y CSV.

Recibe columnas y filas ya armadas por la capa de negocio y solo decide el
FORMATO. Así el mismo reporte se puede bajar en Excel o en CSV sin repetir
la lógica de qué datos van.
"""
import csv
import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

FORMATO_FECHA = "DD/MM/YYYY HH:MM"


def a_xlsx(titulo_hoja: str, columnas: list[str], filas: list[list]) -> bytes:
    """Excel con encabezado destacado, autofiltro y la primera fila fija.

    El autofiltro pone las flechitas en cada encabezado: el que lo abre ya
    puede filtrar por responsable, estado o prioridad sin configurar nada.
    """
    libro = Workbook()
    hoja = libro.active
    hoja.title = titulo_hoja[:31]          # Excel admite hasta 31 caracteres
    hoja.append(columnas)
    for fila in filas:
        hoja.append(fila)

    encabezado = PatternFill("solid", fgColor="1F3864")
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = encabezado
        celda.alignment = Alignment(vertical="center")

    # Las fechas se guardan como fechas de Excel (no como texto): así se
    # pueden ordenar y filtrar por rango.
    for fila in hoja.iter_rows(min_row=2):
        for celda in fila:
            if isinstance(celda.value, (datetime, date)):
                celda.number_format = FORMATO_FECHA

    # Ancho de cada columna según su contenido más largo (con tope).
    for i, nombre in enumerate(columnas, start=1):
        largo = max([len(str(nombre))] + [len(_texto(f[i - 1])) for f in filas])
        hoja.column_dimensions[get_column_letter(i)].width = min(max(largo + 2, 8), 60)

    hoja.freeze_panes = "A2"                     # el encabezado queda fijo al bajar
    hoja.auto_filter.ref = hoja.dimensions       # flechas de filtro en el encabezado

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def a_csv(columnas: list[str], filas: list[list]) -> bytes:
    """CSV pensado para abrirse con doble clic en el Excel de una PC en español.

    * Separador ";" (no ","): en la configuración regional de Argentina la coma
      es el separador decimal, y Excel espera punto y coma.
    * Codificación "utf-8-sig": agrega al principio una marca (BOM) que le
      indica a Excel que el archivo es UTF-8; sin ella, los acentos y la ñ se
      ven como "Ã±".
    """
    texto = io.StringIO()
    escritor = csv.writer(texto, delimiter=";")
    escritor.writerow(columnas)
    for fila in filas:
        escritor.writerow([_texto(v) for v in fila])
    return texto.getvalue().encode("utf-8-sig")


def _texto(valor) -> str:
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return "" if valor is None else str(valor)
