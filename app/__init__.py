import os
from datetime import timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, redirect, url_for
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _zona(nombre):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(nombre)
    except Exception:  # sin base de datos de zonas (Windows sin tzdata): se muestra en UTC
        return timezone.utc


def create_app(config=None):
    project_dir = Path(__file__).resolve().parent.parent
    load_dotenv(project_dir / ".env", override=False)

    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        TICKET_UPLOAD_FOLDER=os.path.join(app.instance_path, "ticket_uploads"),
        MAX_CONTENT_LENGTH=11 * 1024 * 1024,
    )
    if config:
        app.config.update(config)

    uri = app.config.get("SQLALCHEMY_DATABASE_URI")
    for prefijo in ("postgres://", "postgresql://"):  # Render entrega una de estas; el proyecto usa psycopg2
        if uri and str(uri).startswith(prefijo):
            app.config["SQLALCHEMY_DATABASE_URI"] = "postgresql+psycopg2://" + str(uri)[len(prefijo):]
            break

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Configura SECRET_KEY en .env antes de iniciar la aplicación.")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Configura DATABASE_URL en .env antes de iniciar la aplicación.")

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if str(uri).startswith("postgresql") and "SQLALCHEMY_ENGINE_OPTIONS" not in (config or {}):
        # Todas las horas se guardan en UTC (triggers del esquema incluidos) y se muestran en
        # la zona horaria de la empresa; así el seguimiento queda en orden cronológico real.
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"options": "-c timezone=UTC"}}

    db.init_app(app)

    from . import models  # noqa: F401

    from .auth import bp as auth_bp
    from .usuarios import bp as usuarios_bp
    from .tickets import bp as tickets_bp
    from .catalogos import bp as catalogos_bp
    from .panel import bp as panel_bp
    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="favicon.ico"), code=301)

    app.register_blueprint(auth_bp)
    app.register_blueprint(tickets_bp)
    app.register_blueprint(usuarios_bp)
    app.register_blueprint(catalogos_bp)
    app.register_blueprint(panel_bp)

    from .estados import etiqueta
    app.add_template_filter(etiqueta, "estado_etiqueta")

    zona = _zona(os.getenv("APP_TIMEZONE", "America/Bogota"))

    def fecha(valor, formato="%d/%m/%Y %H:%M"):
        """Muestra una fecha guardada en UTC en la zona horaria de la empresa."""
        if valor is None:
            return "—"
        return valor.replace(tzinfo=timezone.utc).astimezone(zona).strftime(formato)

    app.add_template_filter(fecha, "fecha")

    return app
