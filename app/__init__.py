import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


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

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Configura SECRET_KEY en .env antes de iniciar la aplicación.")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Configura DATABASE_URL en .env antes de iniciar la aplicación.")

    db.init_app(app)

    from . import models  # noqa: F401

    from .auth import bp as auth_bp
    from .usuarios import bp as usuarios_bp
    from .tickets import bp as tickets_bp
    from .catalogos import bp as catalogos_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(tickets_bp)
    app.register_blueprint(usuarios_bp)
    app.register_blueprint(catalogos_bp)

    from .estados import etiqueta
    app.add_template_filter(etiqueta, "estado_etiqueta")

    return app
