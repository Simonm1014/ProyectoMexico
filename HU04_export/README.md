# HU-04 — Páginas de catálogos e inventario

Esta exportación conserva las vistas de HU-04 y su controlador. No incluye copias ni exportaciones de la base de datos, migraciones, scripts de carga, usuarios de prueba ni equipos DEMO.

## Contenido

- `app/catalogos.py`: rutas y reglas de acceso para catálogos e inventario.
- `app/templates/catalogos.html`: página para administrar catálogos y equipos.
- `app/templates/inventario.html`: página para buscar equipos activos.

## Dependencias

No es una aplicación autónoma. Para mostrar las páginas, intégrala en el proyecto que contiene HU-01 a HU-03. El controlador requiere `app/auth.py`, los modelos compartidos (`Area`, `CategoriaEquipo`, `Equipo`, `Prioridad` y `TipoSolicitud`) y los blueprints de inicio y tickets.

Esta carpeta no modifica ni elimina datos de la base `Mexico`.

## Publicar en GitHub

1. En GitHub, crea un repositorio vacío. Puedes marcarlo como privado. No lo inicialices con README, licencia ni `.gitignore`.
2. En PowerShell, ejecuta:

```powershell
cd C:\Users\User\Desktop\proyecto\HU04_export
git init
git add .
git commit -m "HU-04: paginas de catalogos e inventario"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/TU_REPOSITORIO.git
git push -u origin main
```

Reemplaza `TU_USUARIO` y `TU_REPOSITORIO` por los datos de tu repositorio. No agregues archivos `.env` ni contraseñas.

## Publicar en GitHub

1. En GitHub, crea un repositorio vacío. Puedes marcarlo como privado. Para evitar conflictos, no lo inicialices con README, licencia ni `.gitignore`.
2. En PowerShell, ejecuta lo siguiente:

```powershell
cd C:\Users\User\Desktop\proyecto\HU04_export
git init
git add .
git commit -m "HU-04: catalogos e inventario"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/TU_REPOSITORIO.git
git push -u origin main
```

Reemplaza `TU_USUARIO` y `TU_REPOSITORIO` por los valores de tu repositorio. GitHub te pedirá autenticarte si aún no tienes Git Credential Manager configurado. No subas `.env` ni incluyas contraseñas en los comandos.
