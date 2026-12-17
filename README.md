# TESIS2026 · Sistema de gestión de tareas (Pintegral)

Aplicación web para asignar y seguir tareas entre las áreas de Pintegral.
Trabajo final de Analista Universitario en Sistemas Informáticos (UNC · ESCMB).
Autores: Josefina Mansilla, Lautaro Quevedo y Gabriel Zamora.

Stack: Python 3.13 · Flask · SQLAlchemy · MySQL 8.4 LTS · Bootstrap 5.

## Estructura (Arquitectura N-Layers V3)

```
Tesis/
├── app/
│   ├── presentation/     Capa de presentación: rutas y plantillas HTML
│   │   ├── routes/
│   │   └── templates/
│   ├── business/         Capa de lógica de negocio (services)
│   ├── data/             Capa de acceso a datos (modelos SQLAlchemy)
│   ├── integrations/     Servicios externos (email, calendarios)
│   ├── extensions.py     Extensiones compartidas (db)
│   └── __init__.py       create_app(): arma la aplicación
├── database/             Scripts SQL de la base
├── config.py             Configuración leída del .env
├── run.py                Punto de entrada
└── requirements.txt      Dependencias de Python
```

## Puesta en marcha (Windows)

Requisitos: Python 3.13 y MySQL 8.4 con la base `tesis2026` creada con
`database/der_v3.sql`.

1. **Usuario de MySQL para la app.** Abrir `database/crear_usuario_app.sql` en
   Workbench, cambiar `CAMBIAR_ESTA_CLAVE` por una clave propia y ejecutarlo.
2. **Entorno virtual.** En una terminal, dentro de la carpeta del proyecto:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Con Git Bash, la activación es `source .venv/Scripts/activate`.
3. **Configuración.** Copiar `.env.example` como `.env` y completar
   `SECRET_KEY` y `DB_PASSWORD`.
4. **Crear el primer administrador** (una sola vez por base):
   ```
   flask --app run crear-admin
   ```
   Pide nombre, apellido, email, legajo, departamento y contraseña.
   **En Git Bash** la contraseña oculta no se puede escribir: usar la terminal
   de VS Code, CMD o PowerShell, o anteponer `winpty`
   (`winpty flask --app run crear-admin`).

   **¿Olvidaste una contraseña?** No se puede recuperar (la base guarda solo
   su hash), pero se restablece desde la consola, con el entorno virtual activo:
   ```
   flask --app run restablecer-clave
   ```
   Pide el email, muestra una contraseña temporal y, al entrar con ella, el
   sistema obliga a elegir una nueva. Sirve para cualquier usuario, incluido
   el único Administrador.
5. **Levantar el sistema.**
   ```
   python run.py
   ```
   Abrir http://127.0.0.1:5000 e iniciar sesión con el administrador.
   En "Estado del sistema" se ve la conexión a MySQL y los 3 roles.

## Cambios en la base (migraciones)

Una base creada con una versión anterior de `der_v3.sql` se actualiza
ejecutando, en orden y como root, los scripts de `database/migraciones/`.
Una base nueva creada con el `der_v3.sql` actual no los necesita.

| Script | Qué cambia |
|---|---|
| `001_legajo_y_dominios_email.sql` | Legajo de 5 dígitos con ceros (`CHAR(5)`) y dominios de email permitidos |
| `002_cambio_de_clave_obligatorio.sql` | Columna `debe_cambiar_clave`, para las contraseñas temporales |
| `003_permiso_gestion_de_tareas.sql` | Columna `gestiona_tareas`, el permiso para gestionar las tareas del área |
| `004_umbral_tareas_alta.sql` | Parámetro `umbral_tareas_alta` para la vista de carga de trabajo (solo datos) |

**Después de cada `git pull`, revisar esta carpeta** y ejecutar los scripts
nuevos: si falta uno, la aplicación falla con errores difíciles de relacionar
con la base.

## Reglas de negocio de usuarios

Están en `app/business/validaciones_usuario.py`:

- **Email:** solo dominios permitidos. La lista está en la tabla `parametro`
  (`dominios_email_permitidos`), así se puede ampliar sin tocar el código.
- **Legajo:** solo números, de 1 a 5 dígitos; se guarda con ceros (`5` → `00005`).
- **Contraseña:** mínimo 8 caracteres, con mayúscula, minúscula, número y
  carácter especial; no puede contener el nombre, el apellido ni el legajo.

## Roles

| Rol | Qué puede hacer |
|---|---|
| Administrador | Gestiona todos los usuarios, áreas y puestos; ve el estado del sistema y todos los reportes |
| Jefe de área | Gestiona a los empleados de su área; crea, asigna y supervisa las tareas de su área |
| Empleado | Ve y actualiza las tareas que tiene asignadas |

**Permiso "gestiona tareas":** el Administrador o el Jefe del área pueden
dárselo a un empleado desde **Usuarios → Editar**. Con el permiso, el
empleado gestiona las tareas de su área igual que el jefe (cargar,
modificar, cancelar, reasignar), pero no gestiona usuarios ni puede dar el
permiso a otros. Si cambia de área, lo pierde.

## Tareas (Módulo 1)

- **Alta (HU01):** la hacen el Administrador (en cualquier área), el Jefe de
  área y los empleados con el permiso (en su área). La tarea nace en estado
  *Pendiente*, con un único responsable, y pertenece al área de ese
  responsable. El vencimiento tiene que ser posterior al momento de la carga.
- **Quién ve qué:** el Administrador ve todas. Cada usuario ve las tareas
  de su área, para saber quién está con qué y no duplicar trabajo; las de
  un compañero solo puede verlas y comentarlas.
- **Pestañas:** *Mis tareas* (las asignadas a mí) y *Tareas del área* (todas
  las del área). Filtros por responsable, estado, prioridad y vencimiento;
  orden por vencimiento o prioridad (HU04). Por defecto se ocultan las
  terminadas.
- **Reasignar (HU19):** quienes gestionan el área cambian el responsable
  directamente desde *Tareas del área*.
- **Detalle:** clic en el título. Muestra la descripción, las fechas, el
  historial de estados, los responsables anteriores y los comentarios.
- **Modificar:** quienes gestionan el área cambian título, descripción,
  prioridad, vencimiento y responsable (de la misma área). Una tarea
  terminada no se modifica: primero se reabre.
- **Estados (HU03):** el responsable pasa la tarea entre *Pendiente*,
  *En progreso* y *Completada*. Quienes gestionan el área también pueden
  cancelarla y reabrirla, siempre con un motivo.
- **Comentarios:** cualquiera que vea la tarea puede comentarla.
- **Prioridad alta (HU14):** las tareas abiertas de prioridad *Alta* se
  destacan en la lista (franja roja y ⚠), en el detalle y en el inicio.
- **Etiquetas (HU22):** desde el menú **Etiquetas**, quienes gestionan tareas
  crean etiquetas de color, que son de todo el sistema. No se repiten aunque
  cambien mayúsculas o acentos. Se asignan al crear o modificar la tarea, se
  ven en la lista y el detalle, y se puede filtrar por ellas. Las modifica o
  borra el admin o quien las creó; al borrarla se quita de las tareas.
  **Pauta de uso:** la etiqueta indica el *tipo de trabajo* ("Reposición",
  "Proveedores"); la urgencia va en la *prioridad* y el avance en el
  *estado*. Conviene que cada área acuerde un catálogo chico de etiquetas.
- Cada tarea guarda su historial de estados (`historial_tarea`) y de
  responsables (`asignacion`, con la vigente marcada `activa = 1`).

## Usuarios nuevos y contraseñas temporales

Desde **Usuarios**, el Administrador (y el Jefe de área, para empleados de su
área) da de alta a una persona. El sistema genera una contraseña temporal que
se muestra **una sola vez**: hay que pasársela a la persona por un medio
privado. En su primer ingreso, el sistema la obliga a elegir su propia
contraseña antes de usar cualquier otra página. Lo mismo pasa con
"Restablecer clave".

Las bajas de usuarios y áreas son lógicas (`activo = 0`): no se borran, para
no perder su historial.

## Carga de trabajo y reportes (Módulo 2)

- **Carga de trabajo (HU20):** menú **Carga de trabajo**, para quienes
  gestionan tareas. Una fila por persona del área con sus tareas pendientes,
  en progreso, bloqueadas, de prioridad alta, vencidas y completadas en los
  últimos 30 días. Se resalta a quien supera los umbrales de la tabla
  `parametro` (`umbral_tareas_abiertas` y `umbral_tareas_alta`). Desde ahí se
  despliegan las tareas de cada persona y se reasignan.
- **Exportar (Excel o CSV):** botones **Descargar Excel** y **CSV** en la
  lista de tareas y en la carga de trabajo. Una fila por tarea: responsable,
  tarea, prioridad, estado, fecha de la última actualización (cambio de
  estado, modificación, reasignación o comentario), fecha de creación,
  vencimiento y área. Respeta los filtros de la pantalla. Cada descarga queda
  registrada en `reporte_generado` y en la auditoría.
- **Asignación asistida (HU02):** al crear o modificar una tarea, el
  desplegable de responsables muestra la carga de cada persona (por ejemplo,
  "Pérez, Juan — 4 abiertas (2 altas) ⚠"), con enlaces a la carga de trabajo
  y al Excel. El sistema no elige por el jefe: le da la información para
  decidir (cambio propuesto por el equipo a la HU02 original).
- Necesita la librería `openpyxl`: después del `git pull`, correr
  `pip install -r requirements.txt`.
