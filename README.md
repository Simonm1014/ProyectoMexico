# HU-01 a HU-05 — Aplicación integrada

Integra autenticación (HU-01), autorización por rol y participación en tickets (HU-02), administración de usuarios y roles (HU-03), y registro de tickets de mantenimiento (HU-05).

## Registro de tickets (HU-05)

Solicitantes y administradores pueden crear tickets para equipos activos. El formulario registra el título y la situación, toma al solicitante de la sesión autenticada, y requiere quién detectó el problema, prioridad, equipo y responsable activo. Cada ticket obtiene al crearse un folio único e inmutable (`MT-` más un identificador aleatorio); la fecha y el estado inicial se generan en el servidor.

Se permite adjuntar un archivo JPG, PNG o PDF de hasta 10 MB. El servidor valida extensión, firma del contenido y tamaño, renombra el archivo con un identificador aleatorio y lo guarda fuera de `static/`. La descarga se sirve mediante una ruta que comprueba primero los permisos del participante. Los archivos se guardan por defecto en `instance/ticket_uploads/`; no se deben publicar ni mover a una carpeta pública.

Las prioridades iniciales son Baja, Media, Alta y Urgente. El catálogo mínimo de equipos contiene código, nombre, área, ubicación y estado activo; `seed.py` agrega equipos ficticios de demostración sin duplicarlos.

## Clasificación y asignación (HU-07)

Administradores y responsables asignados pueden clasificar el ticket con categoría Correctiva, Preventiva o Mejora y tipo Falla, Incidente, Servicio o Requerimiento. El responsable debe tener el rol `Responsable` y estar activo.

Una asignación inicial y cada reasignación quedan registradas en `ticket_asignaciones`. La reasignación exige un motivo de hasta 500 caracteres. El historial conserva responsable anterior, responsable nuevo, usuario que realizó el cambio, fecha y explicación. No se admite una reasignación a una cuenta inactiva o con otro rol.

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
3. Ejecuta `schema.sql` conectado a `Mexico`. El script crea las tablas que falten y completa los campos de HU-05 en las bases existentes, conservando los tickets históricos y asignándoles su folio.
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
