# HU-08 lista para copiar al proyecto

Esta carpeta contiene los archivos listos para integrarse copiándolos en las mismas rutas del proyecto completo. El adaptador corresponde al esquema PostgreSQL de `Proyecto_IngSoft_Sprint1-2-3.sql` y usa las tablas y triggers que ese esquema ya crea.

## Archivos que se copian

Desde `HU08_export` copia la carpeta `app` sobre la carpeta `app` del proyecto completo y acepta reemplazar archivos con el mismo nombre. Los archivos incluidos son:

- `app/__init__.py` reemplaza el registro de blueprints y activa primero el adaptador HU-08.
- `app/tickets.py` conserva las rutas compartidas y deja que los triggers registren el historial/asignación inicial sin duplicarlos.
- `app/hu08_sprint3.py` implementa las transiciones HU-08 y el registro de periodos fuera de servicio.
- `app/templates/hu08_sprint3.html` muestra el detalle, las acciones y el historial.

Después ejecuta el proyecto como siempre. No requiere copiar fragmentos a mano, editar modelos ni ejecutar una migración adicional.

## Requisito de base

La base destino debe haberse creado con `Proyecto_IngSoft_Sprint1-2-3.sql`, que ya crea los triggers, el historial y `ticket_periodos_fuera_servicio`. Configura `DATABASE_URL` para apuntar a esa base.

El archivo SQL base crea tablas iniciales sin `IF NOT EXISTS`; no lo vuelvas a ejecutar sobre tablas existentes ni sobre Mexico. Esta exportación no incluye ni ejecuta ese SQL, no lleva credenciales y no modifica la base.

La BD almacena `En_atencion` y `En_espera`; la interfaz muestra “En atención” y “En espera”. “Fuera de servicio” se guarda como periodo separado porque el SQL no lo acepta como estado del ticket. El flujo establece actor y motivo para que los triggers existentes validen la operación y registren el historial una sola vez.
