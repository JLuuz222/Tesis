"""
Modelos de datos (capa de acceso a datos).

Cada clase representa una tabla de la base tesis2026 y cada atributo, una
columna. SQLAlchemy traduce entre objetos de Python y filas de MySQL:

    db.session.scalars(select(Rol)).all()   ->   SELECT * FROM rol;

La base la crea el script database/der_v3.sql, así que acá solo describimos
las tablas que ya existen. Los nombres (__tablename__ y columnas) tienen que
coincidir exactamente con el script.

Paso 0.1: Rol.
Paso 0.2: Departamento, Puesto, Usuario, Auditoria y Parametro.
Paso 1.1: EstadoTarea, Prioridad, Tarea, Asignacion e HistorialTarea.
Paso 1.2: Comentario.
Paso 1.4: Etiqueta (y la tabla intermedia tarea_etiqueta).
Paso 2.1: ReporteGenerado.
"""
from datetime import date, datetime

from flask_login import UserMixin
from sqlalchemy import ForeignKey, and_, func

from app.extensions import db


class Rol(db.Model):
    __tablename__ = "rol"

    # Mapped / mapped_column es la sintaxis de SQLAlchemy 2.0. El tipo entre
    # corchetes es el tipo de Python; SQLAlchemy lo usa para validar y para
    # que el editor sepa qué hay en cada atributo.
    id_rol: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(50), unique=True)
    # "str | None" significa que la columna admite NULL en la base.
    descripcion: db.Mapped[str | None] = db.mapped_column(db.String(255))

    def __repr__(self) -> str:
        # Cómo se muestra el objeto al imprimirlo; útil para depurar.
        return f"<Rol {self.id_rol}: {self.nombre}>"


class Departamento(db.Model):
    __tablename__ = "departamento"

    id_departamento: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(100), unique=True)
    codigo: db.Mapped[str] = db.mapped_column(db.String(20), unique=True)
    descripcion: db.Mapped[str | None] = db.mapped_column(db.String(255))
    # ForeignKey indica que la columna apunta a otra tabla (clave foránea).
    id_usuario_jefe: db.Mapped[int | None] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    email_contacto: db.Mapped[str | None] = db.mapped_column(db.String(100))
    telefono_contacto: db.Mapped[str | None] = db.mapped_column(db.String(20))
    activo: db.Mapped[bool] = db.mapped_column(default=True)

    # relationship() no es una columna: es un "atajo" para navegar entre
    # objetos. departamento.jefe devuelve el objeto Usuario del jefe, sin
    # escribir el JOIN a mano. foreign_keys aclara qué columna usar, porque
    # entre usuario y departamento hay dos caminos (el jefe y el área de
    # cada usuario).
    jefe: db.Mapped["Usuario | None"] = db.relationship(foreign_keys=[id_usuario_jefe])

    def __repr__(self) -> str:
        return f"<Departamento {self.codigo}: {self.nombre}>"


class Puesto(db.Model):
    __tablename__ = "puesto"

    id_puesto: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(100))
    descripcion: db.Mapped[str | None] = db.mapped_column(db.String(255))
    id_departamento: db.Mapped[int] = db.mapped_column(ForeignKey("departamento.id_departamento"))

    departamento: db.Mapped["Departamento"] = db.relationship()

    def __repr__(self) -> str:
        return f"<Puesto {self.nombre}>"


class Usuario(UserMixin, db.Model):
    """Persona que usa el sistema.

    Hereda de UserMixin (Flask-Login), que le agrega lo que Flask-Login
    necesita: is_authenticated, get_id(), etc.
    """

    __tablename__ = "usuario"

    id_usuario: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(100))
    apellido: db.Mapped[str] = db.mapped_column(db.String(100))
    email: db.Mapped[str] = db.mapped_column(db.String(100), unique=True)
    # Nunca la contraseña real: solo su hash (ver business/auth_service.py).
    password_hash: db.Mapped[str] = db.mapped_column(db.String(255))
    # True: tiene una clave temporal y debe elegir la suya al entrar.
    debe_cambiar_clave: db.Mapped[bool] = db.mapped_column(default=False)
    # Texto de 5 dígitos ("00005"), no número: un INT no guarda los ceros
    # a la izquierda. La base controla el formato con un CHECK.
    numero_legajo: db.Mapped[str] = db.mapped_column(db.CHAR(5), unique=True)
    id_rol: db.Mapped[int] = db.mapped_column(ForeignKey("rol.id_rol"))
    id_departamento: db.Mapped[int] = db.mapped_column(ForeignKey("departamento.id_departamento"))
    id_puesto: db.Mapped[int | None] = db.mapped_column(ForeignKey("puesto.id_puesto"))
    # True: además del jefe, este empleado gestiona las tareas de su área
    # (permiso que otorga el jefe o un admin; migración 003).
    gestiona_tareas: db.Mapped[bool] = db.mapped_column(default=False)
    fecha_nacimiento: db.Mapped[date | None] = db.mapped_column(db.Date)
    direccion: db.Mapped[str | None] = db.mapped_column(db.String(255))
    telefono: db.Mapped[str | None] = db.mapped_column(db.String(20))
    fecha_ingreso: db.Mapped[date | None] = db.mapped_column(db.Date)
    activo: db.Mapped[bool] = db.mapped_column(default=True)
    ultimo_acceso: db.Mapped[datetime | None]
    # server_default=func.now(): si no mandamos valor, lo completa MySQL.
    fecha_alta: db.Mapped[datetime] = db.mapped_column(server_default=func.now())

    # lazy="joined": trae el rol en la misma consulta que el usuario. Lo
    # usamos en cada página (para los permisos), así nos ahorramos una
    # consulta extra cada vez.
    rol: db.Mapped["Rol"] = db.relationship(lazy="joined")
    departamento: db.Mapped["Departamento"] = db.relationship(foreign_keys=[id_departamento])
    puesto: db.Mapped["Puesto | None"] = db.relationship()

    # --- Lo que Flask-Login necesita ---------------------------------------

    def get_id(self) -> str:
        # Flask-Login guarda este valor en la cookie de sesión. UserMixin
        # busca un atributo "id", y nuestra PK se llama id_usuario.
        return str(self.id_usuario)

    @property
    def is_active(self) -> bool:
        # Un usuario dado de baja (activo = 0) no puede iniciar sesión, y si
        # ya tenía la sesión abierta, Flask-Login la deja de aceptar.
        return bool(self.activo)

    # --- Ayudas para las plantillas y los permisos ------------------------

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombre} {self.apellido}"

    def tiene_rol(self, *nombres_rol: str) -> bool:
        return self.rol.nombre in nombres_rol

    def __repr__(self) -> str:
        return f"<Usuario {self.email}>"


class Parametro(db.Model):
    """Valores configurables del sistema (clave -> valor)."""

    __tablename__ = "parametro"

    clave: db.Mapped[str] = db.mapped_column(db.String(50), primary_key=True)
    valor: db.Mapped[str] = db.mapped_column(db.String(255))
    descripcion: db.Mapped[str | None] = db.mapped_column(db.String(255))


class Auditoria(db.Model):
    """Registro de quién hizo qué y cuándo (requerimiento no funcional)."""

    __tablename__ = "auditoria"

    id_auditoria: db.Mapped[int] = db.mapped_column(db.BigInteger, primary_key=True)
    id_usuario: db.Mapped[int | None] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    accion: db.Mapped[str] = db.mapped_column(db.String(20))
    entidad: db.Mapped[str] = db.mapped_column(db.String(50))
    id_entidad: db.Mapped[int | None]
    detalle: db.Mapped[str | None] = db.mapped_column(db.String(500))
    ip: db.Mapped[str | None] = db.mapped_column(db.String(45))
    fecha: db.Mapped[datetime] = db.mapped_column(server_default=func.now())


# --- Módulo 1: tareas -----------------------------------------------------------

class EstadoTarea(db.Model):
    """Catálogo: Pendiente, En progreso, Bloqueada, Completada, Cancelada."""

    __tablename__ = "estado_tarea"

    id_estado: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(50), unique=True)
    descripcion: db.Mapped[str | None] = db.mapped_column(db.String(255))
    color: db.Mapped[str] = db.mapped_column(db.String(20))
    orden: db.Mapped[int]
    # True para Completada y Cancelada: la tarea ya terminó.
    es_final: db.Mapped[bool] = db.mapped_column(default=False)

    def __repr__(self) -> str:
        return f"<EstadoTarea {self.nombre}>"


class Prioridad(db.Model):
    """Catálogo: Baja (1), Media (2), Alta (3). El nivel sirve para ordenar."""

    __tablename__ = "prioridad"

    id_prioridad: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(20), unique=True)
    nivel: db.Mapped[int] = db.mapped_column(unique=True)
    color: db.Mapped[str] = db.mapped_column(db.String(20))

    # Nivel de "Alta" en los datos que carga der_v3.sql. HU14 pide que estas
    # tareas se destaquen en todas las vistas.
    NIVEL_ALTA = 3

    @property
    def es_alta(self) -> bool:
        return self.nivel >= self.NIVEL_ALTA

    def __repr__(self) -> str:
        return f"<Prioridad {self.nombre}>"


# Tabla intermedia de la relación muchos a muchos tarea <-> etiqueta: una
# tarea tiene varias etiquetas y una etiqueta está en varias tareas. No tiene
# datos propios (solo los dos ids), por eso no es una clase: es un db.Table.
tarea_etiqueta = db.Table(
    "tarea_etiqueta",
    db.Column("id_tarea", db.Integer, ForeignKey("tarea.id_tarea"), primary_key=True),
    db.Column("id_etiqueta", db.Integer, ForeignKey("etiqueta.id_etiqueta"), primary_key=True),
)


class Etiqueta(db.Model):
    """Etiqueta personalizada (HU22): "urgente", "en espera", "Compras + Marketing"...

    Son de todo el sistema: cualquier área puede usarlas.
    """

    __tablename__ = "etiqueta"

    id_etiqueta: db.Mapped[int] = db.mapped_column(primary_key=True)
    nombre: db.Mapped[str] = db.mapped_column(db.String(50), unique=True)
    color: db.Mapped[str] = db.mapped_column(db.String(20), default="gris")
    id_usuario_creador: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))

    creador: db.Mapped["Usuario"] = db.relationship()

    def __repr__(self) -> str:
        return f"<Etiqueta {self.nombre}>"


class Tarea(db.Model):
    __tablename__ = "tarea"

    id_tarea: db.Mapped[int] = db.mapped_column(primary_key=True)
    titulo: db.Mapped[str] = db.mapped_column(db.String(200))
    descripcion: db.Mapped[str | None] = db.mapped_column(db.Text)
    id_prioridad: db.Mapped[int] = db.mapped_column(ForeignKey("prioridad.id_prioridad"))
    id_estado: db.Mapped[int] = db.mapped_column(ForeignKey("estado_tarea.id_estado"))
    # Área dueña de la tarea: la del responsable al momento de crearla.
    id_departamento: db.Mapped[int] = db.mapped_column(ForeignKey("departamento.id_departamento"))
    id_usuario_creador: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    # Las dos siguientes se usan en módulos posteriores (tareas compartidas
    # y eventos); las declaramos para que el modelo refleje la tabla.
    id_tarea_padre: db.Mapped[int | None] = db.mapped_column(ForeignKey("tarea.id_tarea"))
    id_evento_origen: db.Mapped[int | None]
    fecha_creacion: db.Mapped[datetime] = db.mapped_column(server_default=func.now())
    fecha_vencimiento: db.Mapped[datetime]
    fecha_inicio: db.Mapped[datetime | None]
    fecha_cierre: db.Mapped[datetime | None]
    resultado: db.Mapped[str | None] = db.mapped_column(db.Text)
    archivada: db.Mapped[bool] = db.mapped_column(default=False)
    fecha_archivado: db.Mapped[datetime | None]

    prioridad: db.Mapped["Prioridad"] = db.relationship(lazy="joined")
    estado: db.Mapped["EstadoTarea"] = db.relationship(lazy="joined")
    departamento: db.Mapped["Departamento"] = db.relationship()
    creador: db.Mapped["Usuario"] = db.relationship(foreign_keys=[id_usuario_creador])

    # La asignación VIGENTE (activa = 1). Una tarea tiene un solo responsable
    # a la vez; las asignaciones anteriores quedan como historial con
    # activa = 0. viewonly=True: esta relación es solo para leer; las
    # asignaciones se crean y cierran en tarea_service.
    asignacion_activa: db.Mapped["Asignacion | None"] = db.relationship(
        primaryjoin=lambda: and_(Tarea.id_tarea == Asignacion.id_tarea,
                                 Asignacion.activa.is_(True)),
        viewonly=True, uselist=False)

    # Listas ordenadas para la pantalla de detalle. order_by con lambda: las
    # clases HistorialTarea y Comentario están definidas más abajo.
    asignaciones: db.Mapped[list["Asignacion"]] = db.relationship(
        order_by=lambda: Asignacion.id_asignacion, viewonly=True)
    historial: db.Mapped[list["HistorialTarea"]] = db.relationship(
        order_by=lambda: HistorialTarea.id_historial, viewonly=True)
    comentarios: db.Mapped[list["Comentario"]] = db.relationship(
        order_by=lambda: Comentario.id_comentario, viewonly=True)
    # secondary: la relación pasa por la tabla intermedia tarea_etiqueta.
    # Al hacer tarea.etiquetas = [a, b], SQLAlchemy inserta y borra las filas
    # de tarea_etiqueta que hagan falta.
    etiquetas: db.Mapped[list["Etiqueta"]] = db.relationship(
        secondary=tarea_etiqueta, order_by=lambda: Etiqueta.nombre)

    @property
    def responsable(self) -> "Usuario | None":
        return self.asignacion_activa.usuario if self.asignacion_activa else None

    @property
    def vencida(self) -> bool:
        """Pasó la fecha de vencimiento y la tarea todavía no terminó."""
        return not self.estado.es_final and self.fecha_vencimiento < datetime.now()

    def __repr__(self) -> str:
        return f"<Tarea {self.id_tarea}: {self.titulo}>"


class Asignacion(db.Model):
    """Quién es (o fue) responsable de una tarea, y desde cuándo."""

    __tablename__ = "asignacion"

    id_asignacion: db.Mapped[int] = db.mapped_column(primary_key=True)
    id_tarea: db.Mapped[int] = db.mapped_column(ForeignKey("tarea.id_tarea"))
    id_usuario: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    id_usuario_asignador: db.Mapped[int | None] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    # En la base es un ENUM('manual','automatica','delegacion').
    tipo: db.Mapped[str] = db.mapped_column(db.String(20), default="manual")
    fecha_asignacion: db.Mapped[datetime] = db.mapped_column(server_default=func.now())
    fecha_fin: db.Mapped[datetime | None]
    activa: db.Mapped[bool] = db.mapped_column(default=True)
    horas_dedicadas: db.Mapped[float] = db.mapped_column(db.Numeric(6, 2), default=0)

    usuario: db.Mapped["Usuario"] = db.relationship(foreign_keys=[id_usuario], lazy="joined")
    asignador: db.Mapped["Usuario | None"] = db.relationship(foreign_keys=[id_usuario_asignador])


class HistorialTarea(db.Model):
    """Cada cambio de estado de una tarea, con quién lo hizo y cuándo (HU03)."""

    __tablename__ = "historial_tarea"

    id_historial: db.Mapped[int] = db.mapped_column(primary_key=True)
    id_tarea: db.Mapped[int] = db.mapped_column(ForeignKey("tarea.id_tarea"))
    id_usuario: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    # NULL en el primer registro: la tarea recién se crea, no tenía estado.
    id_estado_anterior: db.Mapped[int | None] = db.mapped_column(ForeignKey("estado_tarea.id_estado"))
    id_estado_nuevo: db.Mapped[int] = db.mapped_column(ForeignKey("estado_tarea.id_estado"))
    descripcion_cambio: db.Mapped[str | None] = db.mapped_column(db.String(255))
    fecha_cambio: db.Mapped[datetime] = db.mapped_column(server_default=func.now())

    usuario: db.Mapped["Usuario"] = db.relationship()
    estado_anterior: db.Mapped["EstadoTarea | None"] = db.relationship(foreign_keys=[id_estado_anterior])
    estado_nuevo: db.Mapped["EstadoTarea"] = db.relationship(foreign_keys=[id_estado_nuevo])


class Comentario(db.Model):
    """Comentario sobre una tarea (HU03: "agregar comentarios")."""

    __tablename__ = "comentario"

    id_comentario: db.Mapped[int] = db.mapped_column(primary_key=True)
    id_tarea: db.Mapped[int] = db.mapped_column(ForeignKey("tarea.id_tarea"))
    id_usuario: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    # En la base es ENUM('comentario','sugerencia','problema'). Por ahora
    # usamos solo "comentario"; los otros tipos son del módulo de feedback.
    tipo: db.Mapped[str] = db.mapped_column(db.String(20), default="comentario")
    texto: db.Mapped[str] = db.mapped_column(db.String(1000))
    fecha: db.Mapped[datetime] = db.mapped_column(server_default=func.now())

    usuario: db.Mapped["Usuario"] = db.relationship()


# --- Módulo 2: reportes -------------------------------------------------------------

class ReporteGenerado(db.Model):
    """Registro de cada reporte que se genera o exporta: cuál, en qué formato,
    con qué filtros, quién y cuándo."""

    __tablename__ = "reporte_generado"

    id_reporte: db.Mapped[int] = db.mapped_column(primary_key=True)
    codigo_reporte: db.Mapped[str] = db.mapped_column(db.String(10))
    id_usuario: db.Mapped[int] = db.mapped_column(ForeignKey("usuario.id_usuario"))
    # En la base es ENUM('pantalla','pdf','xlsx','csv').
    formato: db.Mapped[str] = db.mapped_column(db.String(10))
    # Columna JSON: SQLAlchemy convierte el diccionario de Python a JSON y al revés.
    parametros: db.Mapped[dict | None] = db.mapped_column(db.JSON)
    fecha_generacion: db.Mapped[datetime] = db.mapped_column(server_default=func.now())
