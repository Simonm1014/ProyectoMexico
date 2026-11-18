import pytest

from app import create_app, db
from app.models import Rol, Ticket, TicketParticipante, Usuario
from catalogos import crear_catalogos, crear_equipo


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test",
    })
    with app.app_context():
        db.create_all()
        roles = {name: Rol(nombre=name) for name in ("Solicitante", "Responsable", "Administrador")}
        db.session.add_all(roles.values())
        db.session.flush()
        users = {}
        for key, role in (("solicitante", "Solicitante"), ("responsable", "Responsable"),
                          ("otro", "Solicitante"), ("otro_responsable", "Responsable"),
                          ("admin", "Administrador")):
            users[key] = Usuario(nombre=key, apellido="Test", correo=f"{key}@test.com",
                                 estado=True, id_rol=roles[role].id_rol)
            users[key].set_password("Clave123")
            db.session.add(users[key])
        db.session.flush()
        catalogos = crear_catalogos(db)
        equipo = crear_equipo(db, catalogos, "EQ-001", "Bomba de agua", "Servicios",
                              ubicacion="Cuarto de máquinas")
        app.config["EQUIPO_ID"] = equipo.id_equipo
        app.config["PRIORIDAD_ID"] = catalogos["prioridades"]["Media"].id_prioridad
        app.config["DETECTOR_ID"] = users["solicitante"].id_usuario
        ticket = Ticket(titulo="Ticket privado", descripcion="Descripción", creador=users["solicitante"],
                        responsable=users["responsable"])
        db.session.add(ticket)
        db.session.flush()
        db.session.add_all([
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=users["solicitante"].id_usuario,
                               tipo_participacion="Solicitante"),
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=users["responsable"].id_usuario,
                               tipo_participacion="Responsable"),
        ])
        db.session.commit()
        app.config["TICKET_ID"] = ticket.id_ticket
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def login(client, user):
    return client.post("/login", data={"correo": f"{user}@test.com", "password": "Clave123"})


def test_solicitante_ve_solo_sus_tickets_y_no_cambia_estado(client):
    login(client, "solicitante")
    ticket_id = client.application.config["TICKET_ID"]
    assert client.get("/tickets/").status_code == 200
    assert client.get(f"/tickets/{ticket_id}").status_code == 200
    respuesta = client.post(f"/tickets/{ticket_id}/estado", data={"estado": "Cerrado"})
    assert respuesta.status_code == 403
    with client.application.app_context():
        assert db.session.get(Ticket, ticket_id).estado == "Registrado"


def test_solicitante_crea_ticket_con_responsable(client):
    login(client, "solicitante")
    with client.application.app_context():
        responsable_id = Usuario.query.filter_by(correo="responsable@test.com").one().id_usuario
    equipo_id = client.application.config["EQUIPO_ID"]
    respuesta = client.post("/tickets/nuevo", data={
        "titulo": "Solicitud nueva",
        "descripcion": "Prueba de creación autorizada",
        "detectado_por_id": client.application.config["DETECTOR_ID"],
        "prioridad_id": client.application.config["PRIORIDAD_ID"],
        "equipo_id": equipo_id,
        "responsable_id": responsable_id,
    })
    assert respuesta.status_code == 302
    with client.application.app_context():
        ticket = Ticket.query.filter_by(titulo="Solicitud nueva").one()
        tipos = {p.tipo_participacion for p in ticket.participantes}
        assert tipos == {"Solicitante", "Responsable"}
        assert ticket.folio.startswith("TCK-")


def test_usuario_ajeno_no_consulta_ticket(client):
    login(client, "otro")
    ticket_id = client.application.config["TICKET_ID"]
    assert client.get(f"/tickets/{ticket_id}").status_code == 404
    assert b"Ticket privado" not in client.get("/tickets/").data


def test_responsable_no_asignado_no_modifica_ticket(client):
    login(client, "otro_responsable")
    ticket_id = client.application.config["TICKET_ID"]
    respuesta = client.post(f"/tickets/{ticket_id}/estado", data={"estado": "Cerrado"})
    assert respuesta.status_code == 404
    with client.application.app_context():
        assert db.session.get(Ticket, ticket_id).estado == "Registrado"


def test_responsable_asignado_actualiza_estado(client):
    login(client, "responsable")
    ticket_id = client.application.config["TICKET_ID"]
    respuesta = client.post(f"/tickets/{ticket_id}/estado", data={"estado": "Asignado"})
    assert respuesta.status_code == 302
    with client.application.app_context():
        assert db.session.get(Ticket, ticket_id).estado == "Asignado"


def test_administrador_consulta_y_gestiona_ticket(client):
    login(client, "admin")
    ticket_id = client.application.config["TICKET_ID"]
    assert client.get(f"/tickets/{ticket_id}").status_code == 200
    respuesta = client.post(f"/tickets/{ticket_id}/estado", data={"estado": "Resuelto"})
    assert respuesta.status_code == 302


def test_ruta_de_tickets_requiere_sesion(client):
    assert client.get("/tickets/").status_code == 302

