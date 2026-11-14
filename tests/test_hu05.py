import io

import pytest

from app import create_app, db
from app.models import Equipo, Rol, Ticket, TicketAdjunto, TicketParticipante, Usuario
from app.tickets import MAX_EVIDENCIA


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
        equipos = (
            Equipo(codigo="EQ-001", nombre="Bomba", area="Servicios",
                   ubicacion="Cuarto de máquinas", activo=True),
            Equipo(codigo="EQ-002", nombre="Aire", area="Administración",
                   ubicacion="Planta alta", activo=False),
        )
        db.session.add_all(equipos)
        db.session.commit()
        app.config["EQUIPO_ACTIVO_ID"] = equipos[0].id_equipo
        app.config["EQUIPO_INACTIVO_ID"] = equipos[1].id_equipo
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
        "detectado_por": "María López",
        "prioridad": "Alta",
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
        assert ticket.folio.startswith("MT-")
        assert len(ticket.folio) == 35
        assert ticket.creador.correo == "sol@test.com"
        assert ticket.equipo.codigo == "EQ-001"
        assert ticket.detectado_por == "María López"
        assert ticket.prioridad == "Alta"
        assert ticket.fecha_creacion is not None
        assert {p.tipo_participacion for p in ticket.participantes} == {
            "Solicitante", "Responsable",
        }
        evidencia = TicketAdjunto.query.one()
        id_ticket, id_adjunto = ticket.id_ticket, evidencia.id_adjunto
        assert evidencia.tamano < MAX_EVIDENCIA
        assert evidencia.nombre_archivo != evidencia.nombre_original
        assert client.get(
            f"/tickets/{id_ticket}/evidencias/{id_adjunto}"
        ).status_code == 200
        assert b"foto.png" in client.get(f"/tickets/{id_ticket}").data

    otro = client.application.test_client()
    iniciar_sesion(otro, "otro")
    assert otro.get(f"/tickets/{id_ticket}/evidencias/{id_adjunto}").status_code == 404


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
    {"detectado_por": ""},
    {"prioridad": "Crítica"},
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
        assert TicketAdjunto.query.count() == 0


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
