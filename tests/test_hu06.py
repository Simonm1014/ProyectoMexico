"""HU-06: consulta y filtrado de tickets protegidos por las reglas de autorización.

Datos ficticios: dos solicitantes, dos responsables y un administrador; tres equipos
en dos áreas; cuatro tickets con distintas combinaciones de prioridad y estado.
"""
import pytest

from app import create_app, db
from app.models import Equipo, Rol, Ticket, TicketParticipante, Usuario
from catalogos import crear_catalogos, crear_equipo

FOLIOS = ("TCK-000001", "TCK-000002", "TCK-000003", "TCK-000004")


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
        roles = {n: Rol(nombre=n) for n in ("Solicitante", "Responsable", "Administrador")}
        db.session.add_all(roles.values())
        db.session.flush()
        u = {}
        for clave, nombre, apellido, rol in (
            ("sol1", "Sofia", "Solicitante", "Solicitante"),
            ("sol2", "Samuel", "Ajeno", "Solicitante"),
            ("resp1", "Rosa", "Responsable", "Responsable"),
            ("resp2", "Rafael", "Otroresponsable", "Responsable"),
            ("admin", "Admin", "Sistema", "Administrador"),
        ):
            usuario = Usuario(nombre=nombre, apellido=apellido, correo=f"{clave}@test.com",
                              id_rol=roles[rol].id_rol)
            usuario.set_password("Clave123")
            db.session.add(usuario)
            u[clave] = usuario
        cat = crear_catalogos(db)
        e1 = crear_equipo(db, cat, "EQ-001", "Bomba", "Servicios", ubicacion="Sótano")
        e2 = crear_equipo(db, cat, "EQ-002", "Aire", "Administración", ubicacion="Piso 2")
        e3 = crear_equipo(db, cat, "EQ-003", "Tablero", "Servicios", ubicacion="Planta")
        p = {n: pr for n, pr in cat["prioridades"].items()}

        def ticket(folio, titulo, equipo, prioridad, estado, solicitante, responsable):
            t = Ticket(folio=folio, titulo=titulo, equipo=equipo, prioridad=p[prioridad],
                       estado=estado, creador=solicitante, solicitante=solicitante,
                       responsable=responsable, detectado_por=solicitante,
                       descripcion=f"Detalle de {titulo}")
            db.session.add(t)
            db.session.flush()
            db.session.add_all([
                TicketParticipante(id_ticket=t.id_ticket, id_usuario=solicitante.id_usuario,
                                   tipo_participacion="Solicitante"),
                TicketParticipante(id_ticket=t.id_ticket, id_usuario=responsable.id_usuario,
                                   tipo_participacion="Responsable"),
            ])
            return t

        ticket(FOLIOS[0], "Fuga en bomba", e1, "Alta", "Registrado", u["sol1"], u["resp1"])
        ticket(FOLIOS[1], "Aire sin enfriar", e2, "Media", "En_atencion", u["sol1"], u["resp2"])
        ticket(FOLIOS[2], "Tablero chispea", e3, "Critica", "Registrado", u["sol2"], u["resp1"])
        ticket(FOLIOS[3], "Ruido en bomba", e1, "Alta", "Cerrado", u["sol2"], u["resp2"])
        db.session.commit()
        app.config["IDS"] = {k: v.id_usuario for k, v in u.items()}
        app.config["EQUIPOS"] = {"e1": e1.id_equipo, "e2": e2.id_equipo, "e3": e3.id_equipo}
        app.config["AREAS"] = {n: a.id_area for n, a in cat["areas"].items()}
        app.config["PRIORIDADES"] = {n: pr.id_prioridad for n, pr in p.items()}
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def entrar(client, usuario):
    client.post("/login", data={"correo": f"{usuario}@test.com", "password": "Clave123"})
    return client


def folios(respuesta):
    texto = respuesta.get_data(as_text=True)
    return {f for f in FOLIOS if f in texto}


def id_ticket(client, folio):
    with client.application.app_context():
        return Ticket.query.filter_by(folio=folio).one().id_ticket


# --- Criterio 1: cada usuario consulta únicamente lo que puede ver -----------------

def test_solicitante_solo_ve_sus_tickets(client):
    entrar(client, "sol1")
    assert folios(client.get("/tickets/")) == {FOLIOS[0], FOLIOS[1]}


def test_responsable_solo_ve_los_asignados(client):
    entrar(client, "resp1")
    assert folios(client.get("/tickets/")) == {FOLIOS[0], FOLIOS[2]}


def test_administrador_ve_todos(client):
    entrar(client, "admin")
    assert folios(client.get("/tickets/")) == set(FOLIOS)


def test_listado_requiere_sesion(client):
    r = client.get("/tickets/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_filtrar_por_usuario_ajeno_no_amplia_la_visibilidad(client):
    ids = client.application.config["IDS"]
    entrar(client, "sol1")
    r = client.get(f"/tickets/?solicitante_id={ids['sol2']}")
    assert folios(r) == set()


def test_desplegables_no_revelan_usuarios_sin_tickets_visibles(client):
    entrar(client, "sol1")
    texto = client.get("/tickets/").get_data(as_text=True)
    assert "Samuel" not in texto and "Ajeno" not in texto
    assert "Sofia" in texto and "Rosa" in texto


# --- Criterio 2: localizar por folio -----------------------------------------------

def test_localiza_ticket_autorizado_por_folio(client):
    entrar(client, "sol1")
    assert folios(client.get(f"/tickets/?folio={FOLIOS[0]}")) == {FOLIOS[0]}


def test_folio_ignora_mayusculas_y_acepta_coincidencia_parcial(client):
    entrar(client, "sol1")
    assert folios(client.get("/tickets/?folio=tck-00000")) == {FOLIOS[0], FOLIOS[1]}
    assert folios(client.get("/tickets/?folio=tck-000002")) == {FOLIOS[1]}


def test_folio_de_ticket_ajeno_no_devuelve_resultados_ni_lo_revela(client):
    entrar(client, "sol1")
    r = client.get(f"/tickets/?folio={FOLIOS[2]}")
    texto = r.get_data(as_text=True)
    assert r.status_code == 200
    assert FOLIOS[2] not in texto.replace(f'value="{FOLIOS[2]}"', "")
    assert "No se encontraron tickets" in texto


def test_comodines_en_folio_se_tratan_como_texto(client):
    entrar(client, "admin")
    assert folios(client.get("/tickets/?folio=%25")) == set()
    assert folios(client.get("/tickets/?folio=_")) == set()


# --- Criterio 3: filtros ------------------------------------------------------------

def test_filtros_simples_como_administrador(client):
    cfg = client.application.config
    entrar(client, "admin")
    alta = cfg["PRIORIDADES"]["Alta"]
    assert folios(client.get(f"/tickets/?prioridad_id={alta}")) == {FOLIOS[0], FOLIOS[3]}
    assert folios(client.get("/tickets/?estado=Registrado")) == {FOLIOS[0], FOLIOS[2]}
    servicios = cfg["AREAS"]["Servicios"]
    assert folios(client.get(f"/tickets/?area_id={servicios}")) == {FOLIOS[0], FOLIOS[2], FOLIOS[3]}
    admin = cfg["AREAS"]["Administración"]
    assert folios(client.get(f"/tickets/?area_id={admin}")) == {FOLIOS[1]}


def test_filtros_por_equipo_solicitante_y_responsable(client):
    ids, eq = client.application.config["IDS"], client.application.config["EQUIPOS"]
    entrar(client, "admin")
    assert folios(client.get(f"/tickets/?equipo_id={eq['e1']}")) == {FOLIOS[0], FOLIOS[3]}
    assert folios(client.get(f"/tickets/?solicitante_id={ids['sol2']}")) == {FOLIOS[2], FOLIOS[3]}
    assert folios(client.get(f"/tickets/?responsable_id={ids['resp2']}")) == {FOLIOS[1], FOLIOS[3]}


def test_filtros_se_combinan_con_and(client):
    cfg = client.application.config
    entrar(client, "admin")
    alta, resp1 = cfg["PRIORIDADES"]["Alta"], cfg["IDS"]["resp1"]
    r = client.get(f"/tickets/?prioridad_id={alta}&estado=Registrado&responsable_id={resp1}")
    assert folios(r) == {FOLIOS[0]}
    assert folios(client.get(f"/tickets/?prioridad_id={alta}&estado=En_atencion")) == set()


def test_filtros_dentro_de_los_tickets_autorizados(client):
    alta = client.application.config["PRIORIDADES"]["Alta"]
    entrar(client, "sol1")
    assert folios(client.get(f"/tickets/?prioridad_id={alta}")) == {FOLIOS[0]}  # no TCK-000004


def test_valores_de_filtro_invalidos_se_ignoran_sin_error(client):
    entrar(client, "sol1")
    r = client.get("/tickets/?equipo_id=abc&prioridad_id=Inexistente&estado=Otro&solicitante_id=x&area_id=")
    assert r.status_code == 200
    assert folios(r) == {FOLIOS[0], FOLIOS[1]}


def test_consulta_sin_resultados_muestra_mensaje_y_enlace_para_limpiar(client):
    entrar(client, "sol1")
    r = client.get("/tickets/?estado=Cerrado")
    texto = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "No se encontraron tickets con los filtros aplicados" in texto
    assert "Limpiar filtros" in texto
    assert folios(r) == set()


def test_filtros_seleccionados_se_conservan_en_el_formulario(client):
    critica = client.application.config["PRIORIDADES"]["Critica"]
    entrar(client, "admin")
    texto = client.get(f"/tickets/?prioridad_id={critica}&folio=TCK-0000").get_data(as_text=True)
    assert f'value="{critica}" selected' in texto
    assert 'value="TCK-0000"' in texto


# --- Criterio 4: detalle coherente y protegido --------------------------------------

def test_detalle_coincide_con_el_listado(client):
    entrar(client, "sol1")
    r = client.get(f"/tickets/{id_ticket(client, FOLIOS[0])}")
    texto = r.get_data(as_text=True)
    assert r.status_code == 200
    for esperado in (FOLIOS[0], "Fuga en bomba", "EQ-001", "Bomba", "Servicios",
                     "Sofia Solicitante", "Rosa Responsable", "Alta", "Registrado"):
        assert esperado in texto
    assert FOLIOS[1] not in texto


def test_detalle_de_ticket_ajeno_responde_404(client):
    entrar(client, "sol1")
    assert client.get(f"/tickets/{id_ticket(client, FOLIOS[2])}").status_code == 404


def test_detalle_inexistente_responde_404(client):
    entrar(client, "sol1")
    assert client.get("/tickets/9999").status_code == 404


def test_administrador_puede_ver_cualquier_detalle(client):
    entrar(client, "admin")
    assert client.get(f"/tickets/{id_ticket(client, FOLIOS[3])}").status_code == 200


def test_detalle_requiere_sesion(client):
    r = client.get(f"/tickets/{id_ticket(client, FOLIOS[0])}")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
