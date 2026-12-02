"""
Formularios web (Flask-WTF).

Cada clase describe los campos de un formulario y sus validaciones. Flask-WTF
además agrega automáticamente el campo oculto csrf_token, que protege contra
envíos falsificados desde otras páginas.

Las validaciones de acá son de FORMA (que el campo no esté vacío, que el
email tenga formato de email). Las reglas de NEGOCIO (que la clave sea la
correcta, que el legajo no se repita, quién puede asignar qué rol) están en
la capa de negocio.
"""
from flask_wtf import FlaskForm
from wtforms import (BooleanField, DateField, DateTimeLocalField, EmailField, PasswordField,
                     SelectField, SelectMultipleField, StringField, SubmitField, TextAreaField)
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional


def _sin_espacios(valor: str | None) -> str | None:
    """Saca los espacios del principio y del final (típico al copiar y pegar)."""
    return valor.strip() if valor else valor


class LoginForm(FlaskForm):
    email = EmailField(
        "Email",
        # filters se aplica ANTES de validar: si no, " juan@x.com" fallaría
        # la validación de formato por el espacio.
        filters=[_sin_espacios],
        validators=[DataRequired("Ingresá tu email."),
                    Email("El email no tiene un formato válido."),
                    Length(max=100)],
    )
    clave = PasswordField("Contraseña", validators=[DataRequired("Ingresá tu contraseña.")])
    recordarme = BooleanField("Mantener la sesión iniciada")
    enviar = SubmitField("Ingresar")


class CambiarClaveForm(FlaskForm):
    clave_actual = PasswordField("Contraseña actual",
                                 validators=[DataRequired("Ingresá tu contraseña actual.")])
    clave_nueva = PasswordField("Contraseña nueva",
                                validators=[DataRequired("Ingresá la contraseña nueva.")])
    # EqualTo compara con otro campo del mismo formulario.
    confirmacion = PasswordField("Repetí la contraseña nueva", validators=[
        DataRequired("Repetí la contraseña nueva."),
        EqualTo("clave_nueva", "Las dos contraseñas nuevas no coinciden.")])
    enviar = SubmitField("Cambiar contraseña")


class UsuarioForm(FlaskForm):
    """Alta y edición de usuarios.

    Las opciones de rol, área y puesto no están fijas: la ruta las carga
    según quién está usando el formulario (un Jefe de área solo ve su área
    y el rol Empleado).
    """
    nombre = StringField("Nombre", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el nombre."), Length(max=100)])
    apellido = StringField("Apellido", filters=[_sin_espacios],
                           validators=[DataRequired("Ingresá el apellido."), Length(max=100)])
    email = EmailField("Email", filters=[_sin_espacios],
                       validators=[DataRequired("Ingresá el email."), Length(max=100)])
    legajo = StringField("Número de legajo", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el legajo."), Length(max=5)],
                         description="Hasta 5 dígitos. Se guarda con ceros: 5 → 00005.")
    # coerce=int: el navegador manda texto ("3"); coerce lo convierte a número.
    id_rol = SelectField("Rol", coerce=int)
    id_departamento = SelectField("Área", coerce=int)
    # 0 = sin puesto (un SelectField con coerce=int no admite None).
    id_puesto = SelectField("Puesto", coerce=int, description="Tiene que ser del área elegida.")
    fecha_nacimiento = DateField("Fecha de nacimiento", validators=[Optional()])
    fecha_ingreso = DateField("Fecha de ingreso", validators=[Optional()])
    telefono = StringField("Teléfono", filters=[_sin_espacios], validators=[Length(max=20)])
    direccion = StringField("Dirección", filters=[_sin_espacios], validators=[Length(max=255)])
    gestiona_tareas = BooleanField(
        "Puede gestionar las tareas de su área",
        description="Solo para empleados: carga, modifica, cancela y reasigna tareas del área como "
                    "el jefe. Si cambia de área, lo pierde.")
    enviar = SubmitField("Guardar")


class AreaForm(FlaskForm):
    nombre = StringField("Nombre", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el nombre."), Length(max=100)])
    codigo = StringField("Código", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el código."), Length(max=20)],
                         description="Corto, por ejemplo COM para Compras.")
    descripcion = TextAreaField("Descripción", filters=[_sin_espacios],
                                validators=[Length(max=255)])
    email_contacto = StringField("Email de contacto", filters=[_sin_espacios],
                                 validators=[Length(max=100)])
    telefono_contacto = StringField("Teléfono de contacto", filters=[_sin_espacios],
                                    validators=[Length(max=20)])
    # Solo se muestra al editar. 0 = sin jefe.
    id_usuario_jefe = SelectField("Jefe del área", coerce=int, validate_choice=False)
    enviar = SubmitField("Guardar")


class PuestoForm(FlaskForm):
    nombre = StringField("Nombre del puesto", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el nombre del puesto."),
                                     Length(max=100)])
    descripcion = StringField("Descripción", filters=[_sin_espacios], validators=[Length(max=255)])
    enviar = SubmitField("Guardar")


class TareaForm(FlaskForm):
    """Alta de una tarea (HU01). Las opciones de responsable y prioridad las
    carga la ruta, según quién está usando el formulario."""
    titulo = StringField("Título", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el título."), Length(max=200)])
    descripcion = TextAreaField("Descripción", filters=[_sin_espacios],
                                validators=[Length(max=5000)], render_kw={"rows": 4})
    # 0 = "elegí una opción". validate_choice=False: WTForms no controla que
    # el valor esté entre las opciones (lo haría con un mensaje en inglés);
    # lo controla tarea_service, que además sabe POR QUÉ no vale (otra área,
    # usuario dado de baja) y responde con el mensaje o el 403 que corresponde.
    id_responsable = SelectField("Responsable", coerce=int, validate_choice=False)
    id_prioridad = SelectField("Prioridad", coerce=int, validate_choice=False)
    # DateTimeLocalField: el navegador muestra un selector de fecha y hora.
    # El formato es el que usa HTML para <input type="datetime-local">.
    fecha_vencimiento = DateTimeLocalField(
        "Vence", format="%Y-%m-%dT%H:%M",
        validators=[DataRequired("Ingresá la fecha y hora de vencimiento.")])
    # Varias etiquetas a la vez: el navegador manda un valor por cada casilla
    # tildada y SelectMultipleField los junta en una lista de enteros.
    ids_etiquetas = SelectMultipleField("Etiquetas", coerce=int, validate_choice=False)
    enviar = SubmitField("Crear tarea")


class CambioEstadoForm(FlaskForm):
    """Cambio de estado (HU03). El estado nuevo NO es un campo del formulario:
    viene del botón que se apretó (cada botón manda su id_estado). El
    comentario es opcional, salvo para cancelar o reabrir (lo controla el service)."""
    comentario = TextAreaField("Comentario (opcional)", filters=[_sin_espacios],
                               validators=[Length(max=255, message="El comentario admite hasta 255 caracteres.")],
                               render_kw={"rows": 2})


class ComentarioForm(FlaskForm):
    texto = TextAreaField("Nuevo comentario", filters=[_sin_espacios],
                          validators=[DataRequired("Escribí el comentario."),
                                      Length(max=1000, message="El comentario admite hasta 1000 caracteres.")],
                          render_kw={"rows": 3})
    enviar = SubmitField("Comentar")


class EtiquetaForm(FlaskForm):
    nombre = StringField("Nombre", filters=[_sin_espacios],
                         validators=[DataRequired("Ingresá el nombre."), Length(max=50)])
    # validate_choice=False: el color lo controla etiqueta_service (mensaje en español).
    color = SelectField("Color", validate_choice=False)
    enviar = SubmitField("Guardar")
