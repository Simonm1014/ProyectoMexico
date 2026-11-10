import pytest

from app import create_app, db
from app.models import Permiso, Rol, Usuario

CLAVE = "Clave12345"


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
    })
    with app.app_context():
        db.create_all()
        roles = {name: Rol(nombre=name) for name in ("Administrador", "Solicitante", "Responsable")}
        permisos = {name: Permiso(nombre=name) for name in (
            "gestionar_usuarios", "gestionar_roles", "crear_tickets",
            "ver_tickets", "gestionar_tickets",
        )}
        roles["Administrador"].permisos.extend(permisos.values())
        roles["Solicitante"].permisos.extend((permisos["crear_tickets"], permisos["ver_tickets"]))
        roles["Responsable"].permisos.extend((permisos["ver_tickets"], permisos["gestionar_tickets"]))
        db.session.add_all(roles.values())
        db.session.flush()
        admin = Usuario(nombre="Admin", apellido="Test", correo="admin@test.com",
                        id_rol=roles["Administrador"].id_rol)
        admin.set_password(CLAVE)
        solicitante = Usuario(nombre="Sara", apellido="Test", correo="sol@test.com",
                              id_rol=roles["Solicitante"].id_rol)
        solicitante.set_password(CLAVE)
        db.session.add_all((admin, solicitante))
        db.session.commit()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def admin_login(client):
    response = client.post("/auth/login", json={"correo": "admin@test.com", "contrasena": CLAVE})
    assert response.status_code == 200


def new_user(client, **changes):
    with client.application.app_context():
        role_id = Rol.query.filter_by(nombre="Solicitante").one().id_rol
    return {
        "nombre": "Ana", "apellido": "Pérez", "correo": "ana@test.com",
        "contrasena": CLAVE, "id_rol": role_id, **changes,
    }


def test_admin_crea_usuario_sin_exponer_hash(client):
    admin_login(client)
    response = client.post("/usuarios", json=new_user(client))
    assert response.status_code == 201
    assert response.json["correo"] == "ana@test.com"
    assert response.json["estado"] is True
    assert "contrasena_hash" not in response.json


def test_correo_duplicado_no_crea_otra_cuenta(client):
    admin_login(client)
    assert client.post("/usuarios", json=new_user(client)).status_code == 201
    response = client.post("/usuarios", json=new_user(client, correo="ANA@test.com"))
    assert response.status_code == 409
    with client.application.app_context():
        assert Usuario.query.filter_by(correo="ana@test.com").count() == 1


def test_admin_actualiza_datos_y_rol(client):
    admin_login(client)
    creado = client.post("/usuarios", json=new_user(client))
    with client.application.app_context():
        responsable_id = Rol.query.filter_by(nombre="Responsable").one().id_rol
    response = client.put(f"/usuarios/{creado.json['id_usuario']}",
                          json={"nombre": "Ana María", "id_rol": responsable_id})
    assert response.status_code == 200
    assert response.json["nombre"] == "Ana María"
    assert response.json["rol"] == "Responsable"


def test_datos_invalidos_y_rol_inexistente_se_rechazan(client):
    admin_login(client)
    response = client.post("/usuarios", json=new_user(client, correo="invalido", contrasena="123"))
    assert response.status_code == 400
    assert {"correo", "contrasena"} <= set(response.json["detalles"])
    assert client.post("/usuarios", json=new_user(client, id_rol=9999)).status_code == 400
    assert client.post("/usuarios", data="no json", content_type="application/json").status_code == 400


def test_listado_filtra_usuarios_y_roles_muestran_permisos(client):
    admin_login(client)
    client.post("/usuarios", json=new_user(client))
    response = client.get("/usuarios?estado=true")
    assert response.status_code == 200
    assert len(response.json["usuarios"]) == 3
    roles = {r["nombre"]: r["permisos"] for r in client.get("/roles").json["roles"]}
    assert "gestionar_usuarios" in roles["Administrador"]
    assert "gestionar_usuarios" not in roles["Solicitante"]


def test_solicitante_sin_permiso_no_consulta_ni_crea_usuarios(client):
    client.post("/auth/login", json={"correo": "sol@test.com", "contrasena": CLAVE})
    assert client.get("/usuarios").status_code == 403
    assert client.post("/usuarios", json=new_user(client)).status_code == 403
    with client.application.app_context():
        assert Usuario.query.count() == 2


def test_sin_sesion_no_hay_acceso_a_gestion(client):
    assert client.get("/usuarios").status_code == 401
    assert client.get("/roles").status_code == 401


def test_desactivar_usuario_corta_su_sesion_y_se_puede_reactivar(client):
    admin_login(client)
    creado = client.post("/usuarios", json=new_user(client))
    id_usuario = creado.json["id_usuario"]
    persona = client.application.test_client()
    assert persona.post("/auth/login", json={"correo": "ana@test.com", "contrasena": CLAVE}).status_code == 200
    assert client.patch(f"/usuarios/{id_usuario}/estado", json={"estado": False}).json["estado"] is False
    assert persona.get("/usuarios").status_code == 401
    assert persona.post("/auth/login", json={"correo": "ana@test.com", "contrasena": CLAVE}).status_code == 401
    assert client.patch(f"/usuarios/{id_usuario}/estado", json={"estado": True}).json["estado"] is True
    assert persona.post("/auth/login", json={"correo": "ana@test.com", "contrasena": CLAVE}).status_code == 200


def test_admin_no_se_desactiva_a_si_mismo_ni_se_quita_su_ultimo_rol(client):
    admin_login(client)
    with client.application.app_context():
        admin_id = Usuario.query.filter_by(correo="admin@test.com").one().id_usuario
        solicitante_id = Rol.query.filter_by(nombre="Solicitante").one().id_rol
    assert client.patch(f"/usuarios/{admin_id}/estado", json={"estado": False}).status_code == 409
    assert client.put(f"/usuarios/{admin_id}", json={"id_rol": solicitante_id}).status_code == 409


def test_no_se_borran_usuarios_y_validaciones_de_estado(client):
    admin_login(client)
    creado = client.post("/usuarios", json=new_user(client))
    id_usuario = creado.json["id_usuario"]
    assert client.delete(f"/usuarios/{id_usuario}").status_code == 405
    assert client.patch(f"/usuarios/{id_usuario}/estado", json={"estado": "false"}).status_code == 400
    assert client.get("/usuarios?estado=quizas").status_code == 400
