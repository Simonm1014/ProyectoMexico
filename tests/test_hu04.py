"""HU-04: equipos (consulta) y catálogos (administración) con permisos por rol."""
import pytest

from app import create_app, db
from app.models import Area, Equipo, Permiso, Rol, Usuario
from catalogos import crear_catalogos, crear_equipo


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        consultar = Permiso(nombre="consultar_equipos")
        gestionar = Permiso(nombre="gestionar_catalogos")
        db.session.add_all([consultar, gestionar])
        admin = Rol(nombre="Administrador", permisos=[consultar, gestionar])
        solic = Rol(nombre="Solicitante", permisos=[consultar])
        db.session.add_all([admin, solic])
        db.session.flush()
        for correo, nombre, rol in (("admin@test.com", "Admin", admin),
                                    ("sol@test.com", "Sol", solic)):
            u = Usuario(nombre=nombre, apellido="Prueba", correo=correo, id_rol=rol.id_rol)
            u.set_password("Clave123")
            db.session.add(u)
        cat = crear_catalogos(db)
        crear_equipo(db, cat, "EQ-001", "Bomba", "Servicios")
        crear_equipo(db, cat, "EQ-002", "Aire", "Administración")
        crear_equipo(db, cat, "EQ-OLD", "Equipo retirado", "Servicios", estado=False)
        db.session.commit()
        app.config["AREAS"] = {n: a.id_area for n, a in cat["areas"].items()}
        app.config["CAT"] = cat["categoria"].id_categoria
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def entrar(client, usuario):
    client.post("/login", data={"correo": f"{usuario}@test.com", "password": "Clave123"})
    return client


def test_equipos_requiere_sesion(client):
    assert client.get("/equipos").status_code == 302


def test_solicitante_ve_solo_equipos_activos(client):
    entrar(client, "sol")
    texto = client.get("/equipos").get_data(as_text=True)
    assert "EQ-001" in texto and "EQ-002" in texto
    assert "EQ-OLD" not in texto
    assert "Registrar equipo" not in texto
    assert "Catálogos" not in texto  # sin acceso al menú de administración


def test_solicitante_no_puede_ver_inactivos_aunque_lo_pida(client):
    entrar(client, "sol")
    assert "EQ-OLD" not in client.get("/equipos?activo=0").get_data(as_text=True)
    assert "EQ-OLD" not in client.get("/equipos?activo=").get_data(as_text=True)


def test_administrador_puede_filtrar_por_estado_y_area(client):
    areas = client.application.config["AREAS"]
    entrar(client, "admin")
    assert "EQ-OLD" in client.get("/equipos?activo=0").get_data(as_text=True)
    texto = client.get(f"/equipos?area={areas['Administración']}").get_data(as_text=True)
    assert "EQ-002" in texto and "EQ-001" not in texto


def test_busqueda_de_equipos_por_texto(client):
    entrar(client, "sol")
    texto = client.get("/equipos?q=bomba").get_data(as_text=True)
    assert "EQ-001" in texto and "EQ-002" not in texto
    assert "Sin equipos para mostrar" in client.get("/equipos?q=zzz").get_data(as_text=True)


def test_detalle_de_equipo_inactivo_solo_para_administrador(client):
    with client.application.app_context():
        id_old = Equipo.query.filter_by(codigo="EQ-OLD").one().id_equipo
    entrar(client, "sol")
    assert client.get(f"/equipos/{id_old}").status_code == 404
    client.post("/logout")
    entrar(client, "admin")
    assert client.get(f"/equipos/{id_old}").status_code == 200


def test_api_json_de_equipos_se_conserva(client):
    entrar(client, "sol")
    r = client.get("/equipos", headers={"Accept": "application/json"})
    assert r.status_code == 200 and len(r.get_json()["equipos"]) == 2


def test_solicitante_no_accede_a_catalogos_ni_a_formularios(client):
    entrar(client, "sol")
    assert client.get("/catalogos").status_code == 403
    assert client.get("/equipos/nuevo").status_code == 403
    assert client.post("/catalogos/areas", data={"nombre": "X"}).status_code == 403


def test_administrador_navega_catalogos(client):
    entrar(client, "admin")
    for tipo in ("areas", "categorias", "tipos", "prioridades", "desconocido"):
        assert client.get(f"/catalogos?tipo={tipo}").status_code == 200
    assert "Servicios" in client.get("/catalogos?tipo=areas").get_data(as_text=True)
    assert "Correctivo" in client.get("/catalogos?tipo=tipos").get_data(as_text=True)


def test_administrador_crea_edita_y_desactiva_un_valor(client):
    entrar(client, "admin")
    r = client.post("/catalogos/areas", data={"nombre": "Calidad", "descripcion": "QA"})
    assert r.status_code == 302
    with client.application.app_context():
        area = Area.query.filter_by(nombre="Calidad").one()
        id_area = area.id_area
    assert "Calidad" in client.get("/catalogos?tipo=areas&q=cali").get_data(as_text=True)
    client.post(f"/catalogos/areas/{id_area}", data={"nombre": "Calidad total"})
    client.post(f"/catalogos/areas/{id_area}/estado", data={"estado": "false"})
    with client.application.app_context():
        area = db.session.get(Area, id_area)
        assert area.nombre == "Calidad total" and area.estado is False
    assert "Conservado para historial" in client.get("/catalogos?tipo=areas").get_data(as_text=True)


def test_no_se_desactiva_un_area_con_equipos_activos(client):
    entrar(client, "admin")
    id_area = client.application.config["AREAS"]["Servicios"]
    client.post(f"/catalogos/areas/{id_area}/estado", data={"estado": "false"})
    with client.application.app_context():
        assert db.session.get(Area, id_area).estado is True


def test_nombre_duplicado_en_catalogo_no_se_guarda(client):
    entrar(client, "admin")
    client.post("/catalogos/areas", data={"nombre": "Servicios"})
    with client.application.app_context():
        assert Area.query.filter_by(nombre="Servicios").count() == 1


def test_administrador_registra_y_edita_un_equipo(client):
    cfg = client.application.config
    entrar(client, "admin")
    datos = {"codigo": "EQ-NEW", "nombre": "Torno", "id_area": cfg["AREAS"]["Servicios"],
             "id_categoria": cfg["CAT"], "requiere_preventivo": "true",
             "periodicidad_valor": "3", "periodicidad_unidad": "Meses"}
    r = client.post("/equipos", data=datos)
    assert r.status_code == 302
    with client.application.app_context():
        eq = Equipo.query.filter_by(codigo="EQ-NEW").one()
        assert eq.periodicidad_valor == 3 and eq.requiere_preventivo
        id_eq = eq.id_equipo
    assert "Cada 3 meses" in client.get("/equipos").get_data(as_text=True)
    client.post(f"/equipos/{id_eq}", data={**datos, "nombre": "Torno CNC"})
    with client.application.app_context():
        assert db.session.get(Equipo, id_eq).nombre == "Torno CNC"
    assert client.get(f"/equipos/{id_eq}/editar").status_code == 200


def test_formulario_de_equipo_conserva_datos_y_muestra_errores(client):
    cfg = client.application.config
    entrar(client, "admin")
    r = client.post("/equipos", data={"codigo": "EQ-001", "nombre": "Repetido",
                                      "id_area": cfg["AREAS"]["Servicios"],
                                      "id_categoria": cfg["CAT"]})
    texto = r.get_data(as_text=True)
    assert r.status_code == 409 and "Ya existe un equipo con ese código" in texto
    assert 'value="Repetido"' in texto
    r = client.post("/equipos", data={"codigo": "", "nombre": ""})
    assert r.status_code == 400 and "Revisa la información" in r.get_data(as_text=True)


def test_equipo_inactivo_no_se_ofrece_al_crear_tickets(client):
    entrar(client, "admin")
    with client.application.app_context():
        id_eq = Equipo.query.filter_by(codigo="EQ-001").one().id_equipo
    client.post(f"/equipos/{id_eq}/estado", data={"estado": "false"})
    from app.tickets import equipos_activos
    with client.application.app_context():
        assert "EQ-001" not in [e.codigo for e in equipos_activos()]
