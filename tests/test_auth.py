import pytest
from app import create_app, db
from app.models import Rol, Usuario

CLAVE = "Clave123"


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
    })
    with app.app_context():
        db.create_all()
        rol = Rol(nombre="Solicitante")
        db.session.add(rol)
        db.session.commit()
        for correo, estado in (("activo@test.com", True),
                               ("inactivo@test.com", False)):
            u = Usuario(nombre="Test", apellido="User", correo=correo,
                        estado=estado, id_rol=rol.id_rol)
            u.set_password(CLAVE)
            db.session.add(u)
        db.session.commit()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def login(client, correo, password):
    return client.post("/login", data={"correo": correo, "password": password})


# Criterio 1: usuario activo con credenciales válidas puede iniciar sesión
def test_login_valido(client):
    r = login(client, "activo@test.com", CLAVE)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/")
    assert client.get("/").status_code == 200


# Criterio 2: credenciales inválidas no revelan cuál dato falló
def test_credenciales_invalidas_mismo_mensaje(client):
    clave_mala = login(client, "activo@test.com", "incorrecta")
    correo_malo = login(client, "nadie@test.com", CLAVE)
    assert clave_mala.status_code == 401
    assert correo_malo.status_code == 401
    assert "Credenciales inválidas." in clave_mala.get_data(as_text=True)
    assert "Credenciales inválidas." in correo_malo.get_data(as_text=True)
    assert clave_mala.get_data(as_text=True) == correo_malo.get_data(as_text=True)


def test_campos_vacios_rechazados(client):
    r = login(client, "", "")
    assert r.status_code == 400
    assert client.get("/").status_code == 302


# Criterio 3: una cuenta inactiva no puede iniciar sesión
def test_cuenta_inactiva_no_inicia_sesion(client):
    r = login(client, "inactivo@test.com", CLAVE)
    assert r.status_code == 401
    assert "Credenciales inválidas." in r.get_data(as_text=True)
    assert client.get("/").status_code == 302


# Criterio 4: al cerrar sesión se pierde el acceso a funciones protegidas
def test_logout_pierde_acceso(client):
    login(client, "activo@test.com", CLAVE)
    assert client.get("/").status_code == 200
    r = client.post("/logout")
    assert r.status_code == 302
    r = client.get("/")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_ruta_protegida_sin_sesion(client):
    r = client.get("/")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]
