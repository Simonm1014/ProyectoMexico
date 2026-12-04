"""Logo de la pestaña (favicon): se declara en el login y en las demás páginas y se sirve sin error."""
import pytest

from app import create_app, db


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.drop_all()


def test_el_login_declara_el_logo_y_los_archivos_existen(client):
    html = client.get("/login").get_data(as_text=True)
    assert 'rel="icon"' in html and "favicon.svg" in html and "favicon.ico" in html
    for ruta in ("/static/favicon.svg", "/static/favicon.ico", "/static/apple-touch-icon.png"):
        assert client.get(ruta).status_code == 200


def test_la_ruta_favicon_ico_redirige_al_archivo(client):
    r = client.get("/favicon.ico")
    assert r.status_code == 301 and r.headers["Location"].endswith("/static/favicon.ico")
