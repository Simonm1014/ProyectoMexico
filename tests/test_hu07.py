import pytest

from app import create_app, db
from app.models import Rol, Ticket, TicketAsignacion, TicketParticipante, Usuario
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
        roles = {name: Rol(nombre=name) for name in (
            "Administrador", "Solicitante", "Responsable",
        )}
        db.session.add_all(roles.values())
        db.session.flush()

        users = {}
        for key, role, activo in (
            ("admin", "Administrador", True),
            ("solicitante", "Solicitante", True),
            ("responsable", "Responsable", True),
            ("nuevo", "Responsable", True),
            ("inactivo", "Responsable", False),
        ):
            user = Usuario(nombre=key, apellido="Prueba", correo=f"{key}@test.com",
                           estado=activo, id_rol=roles[role].id_rol)
            user.set_password("Clave123")
            db.session.add(user)
            users[key] = user

        catalogos = crear_catalogos(db)
        equipo = crear_equipo(db, catalogos, "EQ-001", "Bomba", "Servicios", ubicacion="Cuarto")
        app.config["TIPO_ID"] = catalogos["tipos"]["Correctivo"].id_tipo
        ticket = Ticket(titulo="Fuga", descripcion="Hay una fuga",
                        creador=users["solicitante"], equipo=equipo)
        db.session.add(ticket)
        db.session.flush()
        db.session.add_all([
            TicketParticipante(id_ticket=ticket.id_ticket,
                               id_usuario=users["solicitante"].id_usuario,
                               tipo_participacion="Solicitante"),
            TicketParticipante(id_ticket=ticket.id_ticket,
                               id_usuario=users["responsable"].id_usuario,
                               tipo_participacion="Responsable"),
        ])
        db.session.commit()
        app.config["TICKET_ID"] = ticket.id_ticket
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def login(client, usuario):
    return client.post("/login", data={
        "correo": f"{usuario}@test.com",
        "password": "Clave123",
    })


def datos_asignacion(client, **cambios):
    with client.application.app_context():
        nuevo_id = Usuario.query.filter_by(correo="nuevo@test.com").one().id_usuario
    return {
        "categoria": "Correctiva",
        "tipo_id": client.application.config["TIPO_ID"],
        "responsable_id": nuevo_id,
        "motivo": "Especialización requerida",
        **cambios,
    }


def test_administrador_clasifica_y_reasigna_con_historial(client):
    login(client, "admin")
    ticket_id = client.application.config["TICKET_ID"]
    respuesta = client.post(
        f"/tickets/{ticket_id}/clasificacion",
        data=datos_asignacion(client),
    )
    assert respuesta.status_code == 302

    with client.application.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        nuevo = Usuario.query.filter_by(correo="nuevo@test.com").one()
        anterior = Usuario.query.filter_by(correo="responsable@test.com").one()
        assert ticket.categoria == "Correctiva"
        assert ticket.tipo.nombre == "Correctivo"
        assert ticket.id_responsable == nuevo.id_usuario
        assert db.session.query(TicketParticipante).filter_by(
            id_ticket=ticket_id,
            id_usuario=nuevo.id_usuario,
            tipo_participacion="Responsable",
        ).first() is not None
        assert db.session.query(TicketParticipante).filter_by(
            id_ticket=ticket_id,
            id_usuario=anterior.id_usuario,
        ).first() is None

        historial = TicketAsignacion.query.filter_by(id_ticket=ticket_id).one()
        assert historial.responsable_anterior_id == anterior.id_usuario
        assert historial.responsable_nuevo_id == nuevo.id_usuario
        assert historial.realizado_por.correo == "admin@test.com"
        assert historial.motivo == "Especialización requerida"


def test_reasignacion_sin_motivo_no_modifica_ticket(client):
    login(client, "admin")
    ticket_id = client.application.config["TICKET_ID"]
    respuesta = client.post(
        f"/tickets/{ticket_id}/clasificacion",
        data=datos_asignacion(client, motivo=""),
    )
    assert respuesta.status_code == 302

    with client.application.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        responsable = Usuario.query.filter_by(correo="responsable@test.com").one()
        assert ticket.categoria is None
        assert TicketAsignacion.query.filter_by(id_ticket=ticket_id).count() == 0
        assert TicketParticipante.query.filter_by(
            id_ticket=ticket_id,
            id_usuario=responsable.id_usuario,
            tipo_participacion="Responsable",
        ).first() is not None


def test_responsable_asignado_puede_clasificar(client):
    login(client, "responsable")
    ticket_id = client.application.config["TICKET_ID"]
    data = datos_asignacion(client)
    with client.application.app_context():
        actual_id = Usuario.query.filter_by(correo="responsable@test.com").one().id_usuario
    data["responsable_id"] = actual_id
    data["motivo"] = ""
    respuesta = client.post(f"/tickets/{ticket_id}/clasificacion", data=data)
    assert respuesta.status_code == 302
    with client.application.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        assert ticket.categoria == "Correctiva"
        assert TicketAsignacion.query.filter_by(id_ticket=ticket_id).count() == 0


def test_solicitante_no_puede_clasificar_ni_asignar(client):
    login(client, "solicitante")
    ticket_id = client.application.config["TICKET_ID"]
    respuesta = client.post(
        f"/tickets/{ticket_id}/clasificacion",
        data=datos_asignacion(client),
    )
    assert respuesta.status_code == 403
    with client.application.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        assert ticket.categoria is None
        assert TicketAsignacion.query.filter_by(id_ticket=ticket_id).count() == 0


def test_no_asigna_usuario_inactivo(client):
    login(client, "admin")
    ticket_id = client.application.config["TICKET_ID"]
    with client.application.app_context():
        inactivo_id = Usuario.query.filter_by(correo="inactivo@test.com").one().id_usuario
    respuesta = client.post(
        f"/tickets/{ticket_id}/clasificacion",
        data=datos_asignacion(client, responsable_id=inactivo_id),
    )
    assert respuesta.status_code == 302
    with client.application.app_context():
        ticket = db.session.get(Ticket, ticket_id)
        assert ticket.categoria is None
        assert TicketAsignacion.query.filter_by(id_ticket=ticket_id).count() == 0
