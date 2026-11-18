import io

import pytest

from app import create_app, db
from app.models import Rol, Ticket, TicketEvidencia, Usuario
from app.tickets import MAX_EVIDENCIA
from catalogos import crear_catalogos, crear_equipo


@pytest.fixture
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
        "TICKET_UPLOAD_FOLDER": str(tmp_path / "private_uploads"),
    })
    with app.app_context():
        db.create_all()
        roles = {name: Rol(nombre=name) for name in ("Solicitante", "Responsable", "Administrador")}
        db.session.add_all(roles.values())
        db.session.flush()
        usuarios = {}
        for clave, rol in (("sol", "Solicitante"), ("resp", "Responsable"),
                           ("otro", "Solicitante"), ("admin", "Administrador")):
            usuario = Usuario(nombre=clave, apellido="Prueba", correo=f"{clave}@test.com",
                              id_rol=roles[rol].id_rol)
            usuario.set_password("Clave123")
            db.session.add(usuario)
            usuarios[clave] = usuario
        catalogos = crear_catalogos(db)
        activo = crear_equipo(db, catalogos, "EQ-001", "Bomba", "Servicios",
                              ubicacion="Cuarto de máquinas")
        inactivo = crear_equipo(db, catalogos, "EQ-002", "Aire", "Administración",
                                estado=False, ubicacion="Planta alta")
        db.session.commit()
        app.config["EQUIPO_ACTIVO_ID"] = activo.id_equipo
        app.config["EQUIPO_INACTIVO_ID"] = inactivo.id_equipo
        app.config["PRIORIDAD_ALTA_ID"] = catalogos["prioridades"]["Alta"].id_prioridad
        app.config["DETECTOR_ID"] = usuarios["otro"].id_usuario
        app.config["RESPONSABLE_ID"] = usuarios["resp"].id_usuario
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def iniciar_sesion(client, usuario="sol"):
    return client.post("/login", data={
        "correo": f"{usuario}@test.com",
        "password": "Clave123",
    })


def datos_ticket(client, **cambios):
    return {
        "titulo": "Fuga de agua",
        "descripcion": "Se detectó una fuga en la conexión principal.",
        "detectado_por_id": client.application.config["DETECTOR_ID"],
        "prioridad_id": client.application.config["PRIORIDAD_ALTA_ID"],
        "equipo_id": client.application.config["EQUIPO_ACTIVO_ID"],
        "responsable_id": client.application.config["RESPONSABLE_ID"],
        **cambios,
    }


def crear_ticket(client, data=None):
    return client.post("/tickets/nuevo", data=data or datos_ticket(client))


def test_registro_guarda_datos_folio_y_evidencia_privada(client):
    iniciar_sesion(client)
    respuesta = crear_ticket(client, datos_ticket(
        client,
        evidencia=(io.BytesIO(b"\x89PNG\r\n\x1a\ncontenido"), "foto.png"),
    ))

    assert respuesta.status_code == 302
    with client.application.app_context():
        ticket = Ticket.query.one()
        assert ticket.folio.startswith("TCK-")
        assert len(ticket.folio) == 10
        assert ticket.creador.correo == "sol@test.com"
        assert ticket.solicitante.correo == "sol@test.com"
        assert ticket.responsable.correo == "resp@test.com"
        assert ticket.equipo.codigo == "EQ-001"
        assert ticket.equipo.area.nombre == "Servicios"
        assert ticket.detectado_por.correo == "otro@test.com"
        assert ticket.prioridad.nombre == "Alta"
        assert ticket.fecha_creacion is not None
        assert {p.tipo_participacion for p in ticket.participantes} == {
            "Solicitante", "Responsable",
        }
        evidencia = TicketEvidencia.query.one()
        id_ticket, id_evidencia = ticket.id_ticket, evidencia.id_evidencia
        assert evidencia.tamano_bytes < MAX_EVIDENCIA
        assert evidencia.nombre_archivo == "foto.png"
        assert evidencia.ruta_archivo != evidencia.nombre_archivo
        assert evidencia.id_usuario == ticket.creado_por
        assert client.get(
            f"/tickets/{id_ticket}/evidencias/{id_evidencia}"
        ).status_code == 200
        assert b"foto.png" in client.get(f"/tickets/{id_ticket}").data

    otro = client.application.test_client()
    iniciar_sesion(otro, "otro")
    assert otro.get(f"/tickets/{id_ticket}/evidencias/{id_evidencia}").status_code == 404


def test_cada_ticket_recibe_un_folio_unico(client):
    iniciar_sesion(client)
    assert crear_ticket(client).status_code == 302
    assert crear_ticket(client, datos_ticket(client, titulo="Otra solicitud")).status_code == 302
    with client.application.app_context():
        folios = [ticket.folio for ticket in Ticket.query.all()]
        assert len(folios) == 2
        assert len(set(folios)) == 2


@pytest.mark.parametrize("cambios", [
    {"titulo": ""},
    {"descripcion": ""},
    {"detectado_por_id": ""},
    {"prioridad_id": ""},
    {"prioridad_id": "9999"},
    {"equipo_id": ""},
])
def test_registro_rechaza_datos_obligatorios_invalidos(client, cambios):
    iniciar_sesion(client)
    respuesta = crear_ticket(client, datos_ticket(client, **cambios))
    assert respuesta.status_code == 400
    with client.application.app_context():
        assert Ticket.query.count() == 0


def test_no_se_puede_registrar_equipo_inactivo(client):
    iniciar_sesion(client)
    respuesta = crear_ticket(client, datos_ticket(
        client, equipo_id=client.application.config["EQUIPO_INACTIVO_ID"]
    ))
    assert respuesta.status_code == 400
    with client.application.app_context():
        assert Ticket.query.count() == 0


@pytest.mark.parametrize("filename,contenido", [
    ("script.exe", b"MZ"),
    ("documento.pdf", b"no es un PDF"),
])
def test_rechaza_evidencia_no_permitida_o_con_firma_invalida(client, filename, contenido):
    iniciar_sesion(client)
    respuesta = crear_ticket(client, datos_ticket(
        client, evidencia=(io.BytesIO(contenido), filename)
    ))
    assert respuesta.status_code == 400
    with client.application.app_context():
        assert Ticket.query.count() == 0
        assert TicketEvidencia.query.count() == 0


def test_rechaza_evidencia_mayor_a_10_mb(client):
    iniciar_sesion(client)
    respuesta = crear_ticket(client, datos_ticket(
        client, evidencia=(io.BytesIO(b"%PDF-" + b"x" * MAX_EVIDENCIA), "grande.pdf")
    ))
    assert respuesta.status_code == 400
    with client.application.app_context():
        assert Ticket.query.count() == 0


def test_usuario_no_autorizado_no_puede_crear_ticket(client):
    iniciar_sesion(client, "resp")
    assert client.get("/tickets/nuevo").status_code == 403
