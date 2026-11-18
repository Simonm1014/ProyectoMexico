# HU-01 a HU-07 — Aplicación integrada (incluye HU-04)

Integra autenticación (HU-01), autorización por rol y participación en tickets (HU-02), administración de usuarios y roles (HU-03), y registro de tickets de mantenimiento (HU-05).

## Interfaz y navegación

La interfaz usa los mockups del equipo (`app/static/css/mockups.css` y `app/templates/base.html`): barra lateral con **Mi espacio**, **Tickets**, **Equipos** y, solo para administradores, **Catálogos**. El login conserva su propio estilo (`styles.css`).

## Equipos y catálogos (HU-04)

- **Equipos** (`GET /equipos`): cualquier usuario con el permiso `consultar_equipos` busca por nombre, código, serie, marca o ubicación y filtra por área y categoría. Quien no administra solo ve equipos activos; el administrador también filtra por estado. El detalle está en `GET /equipos/<id>`.
- **Catálogos** (`GET /catalogos`, solo permiso `gestionar_catalogos`): áreas, categorías, tipos de solicitud y prioridades, con búsqueda, filtro por estado, paginación y conteo de uso. Los valores se **desactivan, no se borran**; un área o categoría con equipos activos no se puede desactivar.
- Registro y edición de equipos: `GET /equipos/nuevo`, `GET /equipos/<id>/editar` (administrador). Un equipo inactivo no aparece al crear tickets.
- Las rutas JSON del Sprint 2 siguen disponibles enviando `Accept: application/json` (por ejemplo `GET /equipos`, `GET /catalogos/areas`).
- El mockup incluía una pestaña «Estados»; no existe porque el estado del ticket es una lista fija en el código (Abierto, En progreso, Resuelto, Cerrado).

## Registro de tickets (HU-05)

Solicitantes y administradores pueden crear tickets para equipos activos. El formulario registra el título y la situación, toma al solicitante de la sesión autenticada, y requiere quién detectó el problema (usuario activo, por defecto el solicitante), prioridad, equipo y responsable activo. Cada ticket obtiene al crearse un folio único e inmutable (`TCK-000001`, generado con la secuencia `secuencia_folio_ticket` en PostgreSQL); la fecha y el estado inicial se generan en el servidor.

Se permite adjuntar un archivo JPG, PNG o PDF de hasta 10 MB. El servidor valida extensión, firma del contenido y tamaño, renombra el archivo con un identificador aleatorio y lo guarda fuera de `static/`. La descarga se sirve mediante una ruta que comprueba primero los permisos del participante. Los archivos se guardan por defecto en `instance/ticket_uploads/`; no se deben publicar ni mover a una carpeta pública.

Las prioridades del catálogo son Baja, Media, Alta y Crítica. Los equipos referencian los catálogos `areas` y `categorias_equipo` (modelo normalizado del Sprint 2); `seed.py` agrega equipos ficticios de demostración sin duplicarlos.

## Clasificación y asignación (HU-07)

Administradores y responsables asignados pueden clasificar el ticket con categoría Correctiva, Preventiva o Mejora y tipo Falla, Incidente, Servicio o Requerimiento. El responsable debe tener el rol `Responsable` y estar activo.

Una asignación inicial y cada reasignación quedan registradas en `ticket_asignaciones`. La reasignación exige un motivo de hasta 500 caracteres. El historial conserva responsable anterior, responsable nuevo, usuario que realizó el cambio, fecha y explicación. No se admite una reasignación a una cuenta inactiva o con otro rol.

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

El servidor valida sesión, rol y participación en cada ruta. Los tickets ajenos responden 404 para ocultar su existencia; el rol sin permiso recibe 403. Los cambios no se guardan antes de superar las comprobaciones.

Solo los roles que tengan el permiso persistido `gestionar_usuarios` pueden consultar roles y administrar cuentas. El administrador puede registrar, editar, activar y desactivar usuarios. No se permite borrar cuentas, desactivar la propia ni retirar el rol del último administrador activo.

## Configuración local

1. Copia `.env.example` a `.env` y completa el usuario, contraseña y puerto de PostgreSQL. Configura también un valor aleatorio para `SECRET_KEY`. No exportes ni compartas `.env`.
2. La URI del ejemplo ya utiliza la base `Mexico`. Si las credenciales contienen caracteres especiales, codifícalos en formato URL.
3. Ejecuta `schema.sql` conectado a una base `Mexico` **vacía**. Es el esquema consolidado Sprint 1 + Sprint 2 (catálogos, secuencia de folios, `ticket_evidencias`, `ticket_asignaciones` y `tickets.categoria` de HU-07) y es idempotente. No ejecutes encima el SQL original del Sprint 2.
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
