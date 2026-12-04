# HU-01 a HU-12 — Aplicación integrada

Integra autenticación (HU-01), autorización por rol y participación en tickets (HU-02), administración de usuarios y roles (HU-03), y registro de tickets de mantenimiento (HU-05).

## Interfaz y navegación

La interfaz usa los mockups del equipo (`app/static/css/mockups.css` y `app/templates/base.html`): barra lateral con **Mi espacio**, **Tickets**, **Equipos** y, solo para administradores, **Catálogos**. El login conserva su propio estilo (`styles.css`).

## Equipos y catálogos (HU-04)

- **Equipos** (`GET /equipos`): cualquier usuario con el permiso `consultar_equipos` busca por nombre, código, serie, marca o ubicación y filtra por área y categoría. Quien no administra solo ve equipos activos; el administrador también filtra por estado. El detalle está en `GET /equipos/<id>`.
- **Catálogos** (`GET /catalogos`, solo permiso `gestionar_catalogos`): áreas, categorías, tipos de solicitud y prioridades, con búsqueda, filtro por estado, paginación y conteo de uso. Los valores se **desactivan, no se borran**; un área o categoría con equipos activos no se puede desactivar.
- Registro y edición de equipos: `GET /equipos/nuevo`, `GET /equipos/<id>/editar` (administrador). Un equipo inactivo no aparece al crear tickets.
- Las rutas JSON del Sprint 2 siguen disponibles enviando `Accept: application/json` (por ejemplo `GET /equipos`, `GET /catalogos/areas`).
- El mockup incluía una pestaña «Estados»; no existe porque los estados son fijos y los valida el esquema (HU-08).

## Registro de tickets (HU-05)

Solicitantes y administradores pueden crear tickets para equipos activos. El formulario registra el título y la situación, toma al solicitante de la sesión autenticada, y requiere quién detectó el problema (usuario activo, por defecto el solicitante), prioridad, equipo y responsable activo. Cada ticket obtiene al crearse un folio único e inmutable (`TCK-000001`, generado con la secuencia `secuencia_folio_ticket` en PostgreSQL); la fecha y el estado inicial se generan en el servidor.

Se permite adjuntar un archivo JPG, PNG o PDF de hasta 10 MB. El servidor valida extensión, firma del contenido y tamaño, renombra el archivo con un identificador aleatorio y lo guarda fuera de `static/`. La descarga se sirve mediante una ruta que comprueba primero los permisos del participante. Los archivos se guardan por defecto en `instance/ticket_uploads/`; no se deben publicar ni mover a una carpeta pública.

Las prioridades del catálogo son Baja, Media, Alta y Crítica. Los equipos referencian los catálogos `areas` y `categorias_equipo` (modelo normalizado del Sprint 2); `seed.py` agrega equipos ficticios de demostración sin duplicarlos.

## Clasificación y asignación (HU-07)

Administradores y responsables asignados pueden clasificar el ticket con categoría Correctiva, Preventiva o Mejora y tipo Falla, Incidente, Servicio o Requerimiento. El responsable debe tener el rol `Responsable` y estar activo.

Una asignación inicial y cada reasignación quedan registradas en `ticket_asignaciones` (en PostgreSQL las escribe el trigger). La reasignación exige un motivo de hasta 500 caracteres. El historial conserva responsable anterior, responsable nuevo, usuario que realizó el cambio, fecha y explicación. No se admite una reasignación a una cuenta inactiva o con otro rol.

## Estados, historial y tiempos (HU-08)

Estados: Registrado, Asignado, En atención, En espera, Resuelto, Cerrado, Duplicado, Cancelado (se guardan como `En_atencion`, `En_espera`). Transiciones permitidas (idénticas a las del trigger `fn_validar_estado_ticket`):

- Registrado → Asignado, Cancelado, Duplicado
- Asignado → En atención, Cancelado, Duplicado
- En atención ⇄ En espera; ambos → Resuelto, Cancelado, Duplicado
- Resuelto → Cerrado. Cerrado, Duplicado y Cancelado son finales.

Reglas: para pasar a Asignado o posteriores el ticket necesita responsable; En espera, Cancelado y Duplicado exigen motivo (hasta 2000 caracteres); Duplicado exige el folio (o id) de otro ticket activo al que el usuario tenga acceso, y Cancelado guarda `motivo_cancelacion`. La transición a Resuelto se hace únicamente mediante el formulario HU-10; el cierre requiere la confirmación del solicitante o administrador. Un ticket creado con responsable (HU-05) o al que se le asigna uno (HU-07) pasa de Registrado a Asignado. Un ticket cerrado, cancelado o duplicado ya no se reasigna.

Quién: administrador o responsable del ticket (`POST /tickets/<id>/estado`). El solicitante recibe 403 y un responsable ajeno 404.

Historial y tiempos: cada cambio queda en `ticket_historial_estados` con actor, motivo y ticket relacionado; no se puede modificar. El detalle muestra además el tiempo **en atención** (neto: se descuenta el fuera de servicio), **en espera** y **fuera de servicio**. El fuera de servicio se registra en `ticket_periodos_fuera_servicio` mientras el ticket está En atención (un solo periodo abierto); se cierra a mano o solo al resolver/cerrar/cancelar/duplicar.

Cómo se aplica en PostgreSQL: la aplicación valida primero (mensajes claros) y luego informa al esquema quién actúa y por qué con `set_config('app.usuario_id' / 'app.motivo_estado' / 'app.motivo_asignacion', …, true)`; los triggers repiten la validación y escriben historial y asignaciones, por lo que **no** se insertan a mano. En SQLite (pruebas) no hay triggers y `app/estados.py` replica ese registro.

## Comentarios y evidencias (HU-09)

En el detalle del ticket, el panel **Seguimiento** permite agregar un comentario (obligatorio, hasta 2000 caracteres, el texto se escapa al mostrarlo) con una evidencia opcional (JPG, PNG o PDF, máximo 10 MB). Pueden comentar el solicitante y el responsable del ticket y los administradores; un usuario ajeno recibe 404 y sin sesión se redirige al login. Los estados finales no aceptan comentarios ni otros cambios ordinarios.

- **Autor y fecha:** salen de la sesión y del servidor, nunca del formulario. No existen rutas para editar o borrar comentarios; además el trigger `trg_proteger_comentario` (PostgreSQL) y el modelo (`TicketComentario`) rechazan cambiar autor, fecha o ticket y borrar.
- **Evidencias:** se validan extensión, firma del contenido, nombre y tamaño (10 MB exactos se aceptan). Si el archivo es inválido no se guarda ni el comentario. Los archivos se guardan fuera de `static/` con nombre aleatorio y se descargan por `GET /tickets/<id>/evidencias/<id>`, que comprueba los permisos del ticket (la evidencia no se puede pedir desde otro ticket).
- **Seguimiento cronológico:** una sola línea de tiempo, de la más antigua a la más reciente, con comentarios y sus archivos, evidencias sueltas (las del alta), cambios de estado, asignaciones y periodos fuera de servicio.
- **Horas:** todo se guarda en UTC (la conexión a PostgreSQL fija `timezone=UTC`, así coinciden las horas de los triggers y de la aplicación) y se muestra en la zona `APP_TIMEZONE` (por defecto `America/Bogota`; opcional en `.env`). En Windows hace falta el paquete `tzdata` (está en `requirements.txt`); sin él se muestra en UTC.

## Resolución, cierre y reincidencia (HU-10)

- El responsable asignado o un administrador registra la resolución desde el detalle cuando el ticket está **En atención** o **En espera**. Se exige diagnóstico y, si fue **Con solución**, la solución aplicada; si fue **Sin solución**, las acciones intentadas y una justificación. Actividades, pruebas, costos y evidencia JPG/PNG/PDF de hasta 10 MB son opcionales. La resolución y el cambio a **Resuelto** se guardan en una sola transacción; cada ticket admite una sola resolución, que no se edita ni se elimina.
- El solicitante (o un administrador) confirma explícitamente el cierre de un ticket resuelto. Después del cierre, el ticket es inmutable: no se puede cambiar su estado, clasificación, comentarios ni seguimiento.
- Si el problema reaparece, un solicitante, responsable o administrador autorizado crea una atención nueva desde el ticket cerrado. La nueva atención recibe otro folio, conserva el equipo y se relaciona con el ticket anterior; no lo reabre. La nueva solicitud puede asignarse a un responsable activo y conserva la prioridad y clasificación anterior cuando siguen disponibles.
- Rutas: `POST /tickets/<id>/resolver`, `POST /tickets/<id>/cerrar` y `GET/POST /tickets/<id>/reincidencia`. Formularios, rutas, permisos persistidos y PostgreSQL (triggers/RLS) validan estos cambios.
- `schema.sql` y `migrations/hu10_reincidencia_permisos.sql` permiten usar `crear_atencion_relacionada` para una reincidencia sin otorgar el permiso general `crear_tickets`; el origen cerrado, el equipo y la participación se comprueban por separado. La migración es idempotente y se puede aplicar a una base que ya cargó el Sprint 4:

  ```powershell
  psql -U postgres -h localhost -d mexico -f .\migrations\hu10_reincidencia_permisos.sql
  ```

  No vuelvas a cargar el esquema completo sobre una base existente.

Pruebas de aplicación: `tests/test_hu10.py`.

## Historial del ticket (HU-11)

`GET /tickets/<id>/historial` (botón **Ver historial completo** en el detalle) muestra en una tabla, de lo más antiguo a lo más reciente, todo lo que ocurrió con el ticket: registro, asignaciones y reasignaciones (de quién a quién y motivo), cambios de estado (con motivo), cambios de clasificación (tipo, prioridad, categoría), comentarios, evidencias, periodos fuera de servicio, resolución con o sin solución y nuevas atenciones relacionadas. Cada fila indica **fecha y hora** (con segundos), **acción**, **detalle** y **quién la realizó con su rol**; lo que hace el sistema solo (por ejemplo, cerrar el fuera de servicio al resolver) aparece como «Sistema». Se puede filtrar por tipo de evento.

- **Almacenamiento:** no hay una tabla nueva. Cada evento ya queda en su propia tabla (`ticket_historial_estados`, `ticket_asignaciones`, `ticket_comentarios`, `ticket_evidencias`, `ticket_periodos_fuera_servicio`, `ticket_resoluciones`, `audit_log`) y la vista `vw_ticket_historial` del Sprint 4 los une. En PostgreSQL la aplicación usa `fn_historial_ticket(id)`; en SQLite (pruebas) `app/historial.py` arma el mismo historial desde los modelos.
- **Integridad:** no existen rutas para editar o borrar eventos (la ruta solo acepta GET). En PostgreSQL los triggers rechazan UPDATE, DELETE y TRUNCATE de esas tablas, incluso con los triggers de usuario desactivados (`ENABLE ALWAYS`); en la aplicación los modelos `TicketHistorialEstado`, `TicketAsignacion` y `TicketResolucion` también lo rechazan.
- **Permisos:** consultan el historial los participantes del ticket (solicitante y responsable actual) y los administradores, siempre que su rol tenga `consultar_historial_tickets`. Un ticket ajeno o inexistente responde 404, un rol sin el permiso 403 y sin sesión se redirige al login. Un responsable reasignado deja de verlo. La base vuelve a comprobarlo en `fn_historial_ticket`.

Pruebas: `tests/test_hu11.py` (pytest, SQLite) y `tests/sql/test_hu11_historial.sql` dentro de la suite de la base de datos (ver abajo).

## Panel y exportación (HU-12)

`GET /panel/` (menú **Panel**) resume los tickets que la persona puede ver: total, abiertos, sin responsable, críticos abiertos, en espera, resueltos por cerrar, sin actividad reciente (más de 7 días) y reincidencias, con desglose por estado, prioridad, área, responsable y tipo de solicitud. Filtros: rango de fechas de creación, área, equipo, prioridad, responsable, tipo y estado; se combinan con «y» y un valor inválido se ignora. Las fechas se interpretan como días de la zona horaria de la empresa (`APP_TIMEZONE`, por defecto America/Bogota), no en UTC. Los números del resumen, la tabla y el CSV salen del mismo conjunto de tickets, así que siempre coinciden.

- **Mantenimientos preventivos:** para cada equipo activo con periodicidad se calcula la próxima fecha (último preventivo resuelto con solución, o la fecha de registro del equipo, más la periodicidad en días, semanas o meses). Situación: **Vencido** (fecha pasada), **Próximo** (en 7 días o menos) o **Vigente**; se ordenan por fecha, se pueden filtrar por situación y indican si ya hay un ticket preventivo abierto (solo entre los que la persona ve).
- **Permisos:** el panel exige `ver_panel` y el CSV `exportar_tickets` (Administrador y Responsable en el esquema; Solicitante ninguno → 403; sin sesión → login). El administrador ve todo; los demás solo tickets donde participan, y los filtros nunca amplían eso.
- **Excel:** `GET /panel/exportar.xlsx` entrega lo mismo que el CSV en un libro de Excel con encabezado, anchos de columna, filtros y fechas y números como tales (se abre ordenado sin importar la configuración regional). Mismos permisos, filtros y registro de exportación (formato `XLSX`).
- **CSV:** `GET /panel/exportar.csv` con los mismos filtros (UTF-8 con BOM para Excel, fechas en hora local, horas netas de atención/espera/fuera de servicio, resolución, costo total y reincidencia). Las celdas que empiezan por `=`, `+`, `-` o `@` se neutralizan contra inyección de fórmulas. Cada descarga queda en `registro_exportaciones` (quién, cuándo, filtros y filas), tabla que no se puede editar ni borrar.
- **Gráficos:** pastel por estado y por prioridad y barras por área, hechos con Chart.js (incluido en `app/static/vendor/`, sin internet). Usan los mismos datos y filtros que las listas; al hacer clic en una sección se filtra el panel. Las tarjetas «En espera» y «Resueltos por cerrar» también son enlaces de filtro.
- **Base de datos:** el esquema trae `vw_panel_tickets`, `fn_panel_resumen`, `fn_panel_preventivos` y `fn_exportar_tickets`; la aplicación calcula en Python para ambos motores por el filtro de fechas en hora local, y esas funciones sirven como referencia de contraste.
- **Datos de demostración:** `seed.py` deja EQ-001 vencido, EQ-002 próximo y EQ-003 vigente.

Pruebas: `tests/test_hu12.py`.

## Pruebas de la base de datos (PostgreSQL)

`tests/sql/` contiene una suite que ejecuta las reglas reales del esquema (triggers, permisos, vistas, seguridad por filas). Cada archivo se puede ejecutar solo o todos con `ejecutar_todo.sql`:

| Archivo | Qué comprueba |
| --- | --- |
| `test_regresion_hu05_hu09.sql` | Registro, clasificación y asignación, estados y transiciones, comentarios y evidencias siguen funcionando con el Sprint 4 |
| `test_hu10_resolucion_cierre.sql` | Resolución con y sin solución, quién confirma el cierre, ticket cerrado inmutable, nueva atención relacionada |
| `test_hu11_historial.sql` | Eventos del historial, orden, autoría, que no se editen ni borren y quién puede consultarlo (también con RLS) |
| `test_hu12_panel.sql` | Conteos del panel contra los filtros, permisos, exportación CSV coherente y segura, preventivos próximos y vencidos |
| `test_seguridad.sql` | Auditoría sin contraseñas, bloqueo por intentos fallidos, último administrador, catálogos y privilegios del rol de la aplicación |

La suite **nunca** se ejecuta sobre la base real `Mexico` (los historiales no se pueden borrar): el script crea de nuevo una base desechable `mexico_pruebas`, carga `schema.sql` y ejecuta todo. Desde la carpeta del proyecto, en PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\tests\sql\ejecutar_pruebas.ps1
# opcional: -Usuario postgres -Puerto 5432 -Servidor localhost
```

Cada prueba que pasa se muestra como `[OK]`; la primera que falla detiene la suite y muestra `FALLO: ...` con la razón.

## Consulta de tickets (HU-06)

`GET /tickets/` muestra el listado de tickets que el usuario puede ver: el administrador ve todos; el solicitante y el responsable, solo aquellos donde participan. La autorización se aplica antes que los filtros, así que filtrar nunca amplía lo visible.

- **Búsqueda por folio:** coincidencia parcial sin distinguir mayúsculas (`tck-0000` encuentra `TCK-000001`). Los caracteres `%` y `_` se tratan como texto. Un folio de un ticket ajeno no devuelve resultados ni confirma que existe.
- **Filtros** (parámetros `equipo_id`, `area_id`, `solicitante_id`, `responsable_id`, `prioridad_id`, `estado`): Se combinan con AND y se conservan en el formulario tras filtrar. Los valores no válidos se ignoran sin error.
- **Desplegables:** sus opciones salen solo de los tickets visibles para el usuario, por lo que no revelan equipos ni personas ajenas.
- **Sin resultados:** se muestra "No se encontraron tickets con los filtros aplicados" con enlace para limpiar los filtros; si el usuario no tiene tickets, se indica que no hay tickets visibles.
- **Detalle:** `GET /tickets/<id>` muestra folio, equipo y área, solicitante, responsable, prioridad, estado y evidencias, con los mismos datos del listado. Un ticket ajeno responde 404.

Pruebas: `tests/test_hu06.py` (consulta autorizada y no autorizada, folio, filtros, combinación, sin resultados y detalle) y `tests/test_hu04.py` (equipos y catálogos). Los listados se paginan de 15 en 15.

## Permisos

| Rol | Consulta | Creación | Cambio de estado |
| --- | --- | --- | --- |
| Solicitante | Tickets donde participa como solicitante | Sí; asigna un responsable activo | No |
| Responsable | Tickets donde está asignado | No | Solo tickets asignados |
| Administrador | Todos los tickets | Sí | Todos los tickets |

Para HU-10, el responsable asignado registra resoluciones; el solicitante o administrador confirma el cierre; solicitantes, responsables y administradores autorizados pueden crear una nueva atención relacionada.

El servidor valida sesión, rol y participación en cada ruta. Los tickets ajenos responden 404 para ocultar su existencia; el rol sin permiso recibe 403. Los cambios no se guardan antes de superar las comprobaciones.

Solo los roles que tengan el permiso persistido `gestionar_usuarios` pueden consultar roles y administrar cuentas. El administrador puede registrar, editar, activar y desactivar usuarios. No se permite borrar cuentas, desactivar la propia ni retirar el rol del último administrador activo.

## Ejecutar con Docker

Con Docker Desktop instalado, desde la carpeta del proyecto:

```
docker compose up --build
```

Levanta PostgreSQL 16 y la aplicación (gunicorn), carga `schema.sql` si la base está vacía y los datos de demostración (`SEED_DEMO=1`). Abre http://localhost:8000 e ingresa con `admin@test.com` / `Clave123`. Los datos y las evidencias subidas se guardan en volúmenes (`pgdata`, `evidencias`). Para empezar de cero: `docker compose down -v`. Antes de publicar, cambia `SECRET_KEY` en `docker-compose.yml`. Render no usa estos archivos; sigue con `render.yaml`.

## Configuración local

1. Copia `.env.example` a `.env` y completa el usuario, contraseña y puerto de PostgreSQL. Configura también un valor aleatorio para `SECRET_KEY`. No exportes ni compartas `.env`.
2. La URI del ejemplo ya utiliza la base `Mexico`. Si las credenciales contienen caracteres especiales, codifícalos en formato URL.
3. Ejecuta `schema.sql` conectado a una base `Mexico` **vacía**. Contiene el `Proyecto_IngSoft_Sprint1-2-3.sql` del equipo sin cambios (triggers, historiales, comentarios, vistas), las extensiones de HU-04/HU-07, el script del **Sprint 4** (resolución y cierre, historial, panel, auditoría, seguridad por filas) y un bloque final «Extensiones del Sprint 4» con permisos que mantienen funcionando HU-05 y HU-07 y dan el historial a los solicitantes. No lo ejecutes sobre una base que ya tiene tablas: bórrala y créala de nuevo. Luego `python seed.py` (usuarios, equipos y tickets de demostración).
   - Desde el Sprint 4 la base exige saber quién actúa (`app.usuario_id`) y, para pasar un ticket a **Resuelto**, que exista antes su resolución en `ticket_resoluciones` (HU-10).
4. Ejecuta `seed.py` para insertar las cuentas y equipos ficticios de demostración. Es idempotente. Las cuentas usan `Clave123`; elimina o cambia esas cuentas antes de cualquier uso real.

## Ejecutar usando el entorno virtual ya establecido

Desde esta carpeta, en PowerShell:

```powershell
..\env\Scripts\Activate.ps1
python run.py
```

Abre <http://127.0.0.1:5000/login>. La API acepta autenticación JSON en `POST /auth/login` (`correo`, `contrasena`). Las rutas administrativas son `GET /roles`, `GET /usuarios`, `GET /usuarios/<id>`, `POST /usuarios`, `PUT /usuarios/<id>` y `PATCH /usuarios/<id>/estado`.

Para ejecutar las pruebas:

```powershell
python -m pytest -q
```

## Contenido exportable

- `app/`: autenticación, modelos, permisos, gestión de usuarios, tickets y plantillas.
- `schema.sql`: esquema PostgreSQL para autenticación, permisos, tickets, equipos y evidencias.
- `seed.py`: usuarios y equipos ficticios de demostración.
- `tests/`: pruebas de autenticación, autorización, usuarios y registro de tickets con SQLite temporal.
- `requirements.txt`: dependencias requeridas.
- `.env.example`: plantilla sin credenciales.

No incluye el entorno virtual, secretos locales, cachés ni dependencias instaladas. Se puede exportar la carpeta completa; `.gitignore` excluye el `.env` local.
