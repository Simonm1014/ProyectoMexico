"""Prepara la base en Render: carga schema.sql si está vacía y, si SEED_DEMO=1, los datos de demostración.

Se ejecuta antes de iniciar el servidor y es seguro repetirlo."""
import os
import runpy
from pathlib import Path

from sqlalchemy import inspect, text

from app import create_app, db

app = create_app()
with app.app_context():
    if "roles" not in inspect(db.engine).get_table_names():
        print("Base vacía: cargando schema.sql ...")
        sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
        raw = db.engine.raw_connection()
        try:
            raw.cursor().execute(sql)
            raw.commit()
        finally:
            raw.close()
        print("schema.sql cargado.")
    else:
        print("La base ya tiene el esquema.")

if os.getenv("SEED_DEMO") == "1":
    runpy.run_path(str(Path(__file__).parent / "seed.py"))
