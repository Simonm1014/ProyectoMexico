"""HU-10: resolución, cierre confirmado y nuevas atenciones por reincidencia."""
import io
from decimal import Decimal

import pytest

from app import create_app, db, historial
from app.models import (Permiso, Rol, Ticket, TicketEvidencia, TicketParticipante,
                        TicketResolucion, Usuario)
from catalogos import crear_catalogos, crear_equipo

PNG = b"\x89PNG\r\n\x1a\ncontenido"


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        permissions = {name: Permiso(nombre=name) for name in (
            "resolver_tickets", "confirmar_cierre_tickets",
            "crear_atencion_relacionada")}
        roles = {
            "Administrador": Rol(nombre="Administrador",
                                 permisos=list(permissions.values())),
            "Solicitante": Rol(
                nombre="Solicitante",
                permisos=[permissions["confirmar_cierre_tickets"],
                          permissions["crear_atencion_relacionada"]]),
            "Responsable": Rol(
                nombre="Responsable",
                permisos=[permissions["resolver_tickets"],
                          permissions["crear_atencion_relacionada"]]),
        }
        db.session.add_all(roles.values())
        db.session.flush()
        users = {}
        for key, role in (("admin", "Administrador"), ("solicitante", "Solicitante"),
                          ("responsable", "Responsable"), ("otro", "Responsable"),
                          ("ajeno", "Solicitante")):
            user = Usuario(nombre=key.capitalize(), apellido="Prueba",
                           correo=f"{key}@test.com", estado=True,
                           id_rol=roles[role].id_rol)
            user.set_password("Clave123")
            db.session.add(user)
            db.session.flush()
            users[key] = user

        catalogs = crear_catalogos(db)
        equipment = crear_equipo(db, catalogs, "EQ-001", "Bomba", "Servicios")

        def make_ticket(key, state, responsible="responsable"):
            ticket = Ticket(
                titulo=f"Falla {key}", descripcion="Descripción inicial", estado=state,
                creador=users["solicitante"], equipo=equipment,
                responsable=users[responsible] if responsible else None,
                prioridad=catalogs["prioridades"]["Alta"],
                tipo=catalogs["tipos"]["Correctivo"], categoria="Correctiva",
            )
            db.session.add(ticket)
            db.session.flush()
            db.session.add(TicketParticipante(
                id_ticket=ticket.id_ticket, id_usuario=users["solicitante"].id_usuario,
                tipo_participacion="Solicitante"))
            if responsible:
                db.session.add(TicketParticipante(
                    id_ticket=ticket.id_ticket, id_usuario=users[responsible].id_usuario,
                    tipo_participacion="Responsable"))
            return ticket

        tickets = {
            "atencion": make_ticket("atencion", "En_atencion"),
            "espera": make_ticket("espera", "En_espera"),
            "registrado": make_ticket("registrado", "Registrado"),
            "cerrado": make_ticket("cerrado", "Cerrado"),
        }
        db.session.commit()
        app.config.update(
            U={key: user.id_usuario for key, user in users.items()},
            T={key: ticket.id_ticket for key, ticket in tickets.items()},
            PRIORIDAD=catalogs["prioridades"]["Alta"].id_prioridad,
            EQUIPO=equipment.id_equipo,
        )
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def entrar(client, quien):
    client.post("/logout")
    client.post("/login", data={"correo": f"{quien}@test.com", "password": "Clave123"})


def tid(client, key="atencion"):
    return client.application.config["T"][key]


def resolver(client, key="atencion", **data):
    return client.post(f"/tickets/{tid(client, key)}/resolver", data=data)


def estado(app, key):
    with app.app_context():
        return db.session.get(Ticket, app.config["T"][key]).estado


def test_resolucion_con_solucion_y_evidencia_cambia_estado_en_una_operacion(
        app, client, tmp_path):
    entrar(client, "responsable")
    response = resolver(
        client, tipo_resolucion="Con_solucion", diagnostico="Sello desgastado",
        solucion="Se cambió el sello", actividades_realizadas="Desmontaje y montaje",
        pruebas_realizadas="Prueba sin fugas", costo_mano_obra="150.50",
        costo_repuestos="40", evidencia=(io.BytesIO(PNG), "prueba.png"),
    )
    assert response.status_code == 302
    assert estado(app, "atencion") == "Resuelto"
    with app.app_context():
        resolution = TicketResolucion.query.one()
        evidence = TicketEvidencia.query.one()
        assert resolution.tipo_resolucion == "Con_solucion"
        assert resolution.costo_total == Decimal("190.50")
        assert evidence.id_resolucion == resolution.id_resolucion
        assert (tmp_path / "up" / evidence.ruta_archivo).read_bytes() == PNG


def test_resolucion_sin_solucion_exige_acciones_y_justificacion(app, client):
    entrar(client, "responsable")
    response = resolver(
        client, tipo_resolucion="Sin_solucion", diagnostico="Falla intermitente",
        acciones_intentadas="Se reinició el controlador",
    )
    assert response.status_code == 302
    assert estado(app, "atencion") == "En_atencion"
    with app.app_context():
        assert TicketResolucion.query.count() == 0

    resolver(
        client, tipo_resolucion="Sin_solucion", diagnostico="Falla intermitente",
        acciones_intentadas="Se reinició el controlador",
        justificacion="Se requiere una pieza fuera de inventario",
    )
    assert estado(app, "atencion") == "Resuelto"
    with app.app_context():
        resolution = TicketResolucion.query.one()
        assert resolution.solucion is None
        assert resolution.acciones_intentadas == "Se reinició el controlador"


@pytest.mark.parametrize("costo", ["-1", "abc", "1.234"])
def test_costos_invalidos_no_guardan_resolucion(app, client, costo):
    entrar(client, "responsable")
    resolver(client, tipo_resolucion="Con_solucion", diagnostico="Diagnóstico",
             solucion="Reparación", costo_mano_obra=costo)
    assert estado(app, "atencion") == "En_atencion"
    with app.app_context():
        assert TicketResolucion.query.count() == 0


def test_no_se_puede_marcar_resuelto_sin_usar_el_formulario_de_resolucion(app, client):
    entrar(client, "responsable")
    response = client.post(f"/tickets/{tid(client)}/estado", data={"estado": "Resuelto"})
    assert response.status_code == 302
    assert estado(app, "atencion") == "En_atencion"
    with app.app_context():
        assert TicketResolucion.query.count() == 0


def test_solo_el_responsable_asignado_o_administrador_puede_resolver(app, client):
    entrar(client, "solicitante")
    assert resolver(client).status_code == 403
    entrar(client, "otro")
    assert resolver(client).status_code == 404
    assert estado(app, "atencion") == "En_atencion"


def test_administrador_puede_registrar_resolucion(app, client):
    entrar(client, "admin")
    response = resolver(client, tipo_resolucion="Con_solucion",
                        diagnostico="Diagnóstico", solucion="Reparación")
    assert response.status_code == 302
    assert estado(app, "atencion") == "Resuelto"


def test_ticket_en_espera_tambien_puede_resolverse(app, client):
    entrar(client, "responsable")
    response = resolver(
        client, "espera", tipo_resolucion="Con_solucion",
        diagnostico="Obstrucción", solucion="Se retiró el residuo",
    )
    assert response.status_code == 302
    assert estado(app, "espera") == "Resuelto"


def test_cierre_requiere_confirmacion_y_corresponde_al_solicitante(app, client):
    entrar(client, "responsable")
    resolver(client, tipo_resolucion="Con_solucion", diagnostico="Diagnóstico",
             solucion="Reparación")
    ticket_id = tid(client)
    assert estado(app, "atencion") == "Resuelto"
    assert client.post(f"/tickets/{ticket_id}/cerrar").status_code == 403

    entrar(client, "solicitante")
    assert client.post(f"/tickets/{ticket_id}/cerrar").status_code == 302
    assert estado(app, "atencion") == "Resuelto"
    assert client.post(f"/tickets/{ticket_id}/cerrar",
                       data={"confirmar": "1"}).status_code == 302
    assert estado(app, "atencion") == "Cerrado"


def test_cierre_y_reincidencia_no_modifican_el_ticket_anterior(app, client):
    entrar(client, "solicitante")
    original_id = tid(client, "cerrado")
    detalle = client.get(f"/tickets/{original_id}").get_data(as_text=True)
    assert "Crear nueva atención relacionada" in detalle
    formulario = client.get(f"/tickets/{original_id}/reincidencia").get_data(as_text=True)
    assert "La fuga reapareció" not in formulario
    assert "Crear atención relacionada" in formulario
    response = client.post(f"/tickets/{original_id}/reincidencia", data={
        "titulo": "Vuelve a gotear", "descripcion": "La fuga reapareció",
        "prioridad_id": app.config["PRIORIDAD"],
        "responsable_id": app.config["U"]["responsable"],
    })
    assert response.status_code == 302
    new_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
    with app.app_context():
        original = db.session.get(Ticket, original_id)
        new = db.session.get(Ticket, new_id)
        assert original.estado == "Cerrado"
        assert original.titulo == "Falla cerrado"
        assert new.estado == "Asignado"
        assert new.reincidencia_de_ticket_id == original_id
        assert new.id_equipo == original.id_equipo
        assert new.folio != original.folio


def test_responsable_puede_crear_reincidencia_y_conservar_el_solicitante(app, client):
    entrar(client, "responsable")
    original_id = tid(client, "cerrado")
    response = client.post(f"/tickets/{original_id}/reincidencia", data={
        "titulo": "Vuelve a fallar", "descripcion": "El problema reapareció",
        "prioridad_id": app.config["PRIORIDAD"],
        "responsable_id": app.config["U"]["responsable"],
    })
    assert response.status_code == 302
    new_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
    with app.app_context():
        new = db.session.get(Ticket, new_id)
        assert new.creador.correo == "responsable@test.com"
        assert new.solicitante.correo == "solicitante@test.com"
        assert new.id_responsable == app.config["U"]["responsable"]


def test_no_se_crea_reincidencia_desde_un_ticket_que_no_esta_cerrado(app, client):
    entrar(client, "solicitante")
    response = client.post(f"/tickets/{tid(client, 'atencion')}/reincidencia", data={
        "titulo": "Reapareció", "descripcion": "Otra vez",
        "prioridad_id": app.config["PRIORIDAD"],
        "responsable_id": app.config["U"]["responsable"],
    })
    assert response.status_code == 302
    with app.app_context():
        assert Ticket.query.count() == len(app.config["T"])


def test_historial_incluye_resolucion_y_nueva_atencion_relacionada(app, client):
    entrar(client, "responsable")
    resolver(client, tipo_resolucion="Con_solucion", diagnostico="Falla identificada",
             solucion="Se reemplazó el sello")
    original_id = tid(client)
    entrar(client, "solicitante")
    client.post(f"/tickets/{original_id}/cerrar", data={"confirmar": "1"})
    client.post(f"/tickets/{original_id}/reincidencia", data={
        "titulo": "Vuelve a gotear", "descripcion": "La fuga reapareció",
        "prioridad_id": app.config["PRIORIDAD"],
        "responsable_id": app.config["U"]["responsable"],
    })
    with app.app_context():
        original = db.session.get(Ticket, original_id)
        actor = db.session.get(Usuario, app.config["U"]["admin"])
        tipos = {evento.tipo for evento in historial.historial(original, actor)}
        assert {"Resolución", "Reincidencia"} <= tipos


def test_cerrado_no_admite_comentarios_ni_cambios_de_estado(app, client):
    entrar(client, "solicitante")
    original_id = tid(client, "cerrado")
    client.post(f"/tickets/{original_id}/comentarios",
                data={"comentario": "Cambio después del cierre"})
    client.post(f"/tickets/{original_id}/estado", data={"estado": "Asignado"})
    with app.app_context():
        original = db.session.get(Ticket, original_id)
        assert original.estado == "Cerrado"
        assert len(original.comentarios) == 0


def test_resolucion_es_inmutable_en_sqlite(app, client):
    entrar(client, "responsable")
    resolver(client, tipo_resolucion="Con_solucion", diagnostico="Diagnóstico",
             solucion="Reparación")
    with app.app_context():
        resolution = TicketResolucion.query.one()
        resolution.solucion = "Texto alterado"
        with pytest.raises(ValueError, match="ticket_resoluciones"):
            db.session.flush()
        db.session.rollback()
        resolution = TicketResolucion.query.one()
        db.session.delete(resolution)
        with pytest.raises(ValueError, match="ticket_resoluciones"):
            db.session.flush()
        db.session.rollback()
        assert TicketResolucion.query.count() == 1
