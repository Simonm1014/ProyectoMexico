# HU-01, HU-02 y HU-03 — Aplicación integrada

Carpeta reducida y lista para exportar. Integra autenticación y gestión de cuentas de HU-01, autorización por rol y participación en tickets de HU-02, y administración de usuarios y roles de HU-03.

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
3. Si la base todavía no tiene el esquema, ejecuta `schema.sql` conectado a `Mexico`. El script crea solo las tablas que falten, inserta roles y permisos sin duplicarlos, y asigna permisos a cada rol.
4. Ejecuta `seed.py` para insertar las cuentas de demostración. Es idempotente. Las cuentas usan `Clave123`; elimina o cambia esas cuentas antes de cualquier uso real.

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
- `schema.sql`: esquema mínimo PostgreSQL requerido por las tres historias.
- `seed.py`: usuarios de demostración.
- `tests/`: pruebas de HU-01, HU-02 y HU-03 con SQLite temporal.
- `requirements.txt`: dependencias requeridas.
- `.env.example`: plantilla sin credenciales.

No incluye el entorno virtual, secretos locales, cachés ni dependencias instaladas. Se puede exportar la carpeta completa; `.gitignore` excluye el `.env` local.
