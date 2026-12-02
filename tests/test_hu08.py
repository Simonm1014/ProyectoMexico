"""HU-08: estados, transiciones, historial, duplicados, fuera de servicio y tiempos.

Las pruebas corren en SQLite, donde no hay triggers: la capa Python los replica. La
validación contra los triggers reales del SQL se hace en PostgreSQL (ver README)."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import create_app, db
from app.estados import calcular_tiempos
from app.models import (Permiso, Rol, Ticket, TicketHistorialEstado, TicketParticipante,
                        TicketPeriodoFueraServicio, Usuario)
from catalogos import crear_catalogos, crear_equipo


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test"})
    with app.app_context():
        db.create_all()
        permisos = {n: Permiso(nombre=n) for n in (
            "resolver_tickets", "confirmar_cierre_tickets")}
        roles = {
            "Administrador": Rol(nombre="Administrador", permisos=list(permisos.values())),
            "Solicitante": Rol(nombre="Solicitante",
                               permisos=[permisos["confirmar_cierre_tickets"]]),
            "Responsable": Rol(nombre="Responsable",
                               permisos=[permisos["resolver_tickets"]]),
        }
        db.session.add_all(roles.values())
        db.session.flush()
        users = {}
        for key, rol in (("admin", "Administrador"), ("solicitante", "Solicitante"),
                         ("responsable", "Responsable"), ("otro", "Responsable")):
            u = Usuario(nombre=key, apellido="Prueba", correo=f"{key}@test.com",
                        estado=True, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
            users[key] = u
        cat = crear_catalogos(db)
        equipo = crear_equipo(db, cat, "EQ-001", "Bomba", "Servicios")

        def ticket(titulo, responsable, creador="solicitante", resp_participante=True):
            t = Ticket(titulo=titulo, descripcion="d", creador=users[creador], equipo=equipo,
                       responsable=users[responsable] if responsable else None)
            db.session.add(t)
            db.session.flush()
            db.session.add(TicketParticipante(
                id_ticket=t.id_ticket, id_usuario=users[creador].id_usuario,
                tipo_participacion="Solicitante"))
            if responsable and resp_participante:
                db.session.add(TicketParticipante(
                    id_ticket=t.id_ticket, id_usuario=users[responsable].id_usuario,
                    tipo_participacion="Responsable"))
            db.session.add(TicketHistorialEstado(
                id_ticket=t.id_ticket, estado_nuevo="Registrado", motivo="Registro inicial",
                id_usuario=users[creador].id_usuario))
            return t

        propio = ticket("Propio", "responsable")
        otro = ticket("Del otro responsable", "otro")
        sin_resp = ticket("Sin responsable", None)
        db.session.commit()
        app.config["T"] = {"propio": propio.id_ticket, "otro": otro.id_ticket,
                           "sin": sin_resp.id_ticket}
        app.config["FOLIOS"] = {"propio": propio.folio, "otro": otro.folio}
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def entrar(client, quien):
    client.post("/login", data={"correo": f"{quien}@test.com", "password": "Clave123"})


def cambiar(client, clave, estado, **extra):
    tid = client.application.config["T"][clave]
    return client.post(f"/tickets/{tid}/estado", data={"estado": estado, **extra})


def ticket_de(client, clave):
    return db.session.get(Ticket, client.application.config["T"][clave])


def estado(client, clave):
    with client.application.app_context():
        return ticket_de(client, clave).estado


def historial(client, clave):
    with client.application.app_context():
        t = ticket_de(client, clave)
        return [(h.estado_anterior, h.estado_nuevo, h.motivo) for h in t.historial]


# --- Flujo normal -----------------------------------------------------------------------

def test_flujo_completo_registra_cada_cambio(client):
    entrar(client, "responsable")
    for destino, extra in (("Asignado", {}), ("En_atencion", {}),
                           ("En_espera", {"motivo": "Espera repuesto"}),
                           ("En_atencion", {})):
        assert cambiar(client, "propio", destino, **extra).status_code == 302
        assert estado(client, "propio") == destino
    tid = client.application.config["T"]["propio"]
    assert client.post(f"/tickets/{tid}/resolver", data={
        "tipo_resolucion": "Con_solucion", "diagnostico": "Sello desgastado",
        "solucion": "Se cambió el sello",
    }).status_code == 302
    assert estado(client, "propio") == "Resuelto"
    entrar(client, "solicitante")
    assert client.post(f"/tickets/{tid}/cerrar", data={"confirmar": "1"}).status_code == 302
    assert estado(client, "propio") == "Cerrado"
    pasos = [(a, n) for a, n, _ in historial(client, "propio")]
    assert pasos == [(None, "Registrado"), ("Registrado", "Asignado"),
                     ("Asignado", "En_atencion"), ("En_atencion", "En_espera"),
                     ("En_espera", "En_atencion"), ("En_atencion", "Resuelto"),
                     ("Resuelto", "Cerrado")]
    assert historial(client, "propio")[3][2] == "Espera repuesto"


def test_historial_guarda_quien_hizo_el_cambio(client):
    entrar(client, "responsable")
    cambiar(client, "propio", "Asignado")
    with client.application.app_context():
        ultimo = ticket_de(client, "propio").historial[-1]
        assert ultimo.usuario.correo == "responsable@test.com"


def test_detalle_solo_ofrece_transiciones_validas(client):
    entrar(client, "responsable")
    tid = client.application.config["T"]["propio"]
    texto = client.get(f"/tickets/{tid}").get_data(as_text=True)
    assert 'value="Asignado"' in texto and 'value="Cancelado"' in texto
    assert 'value="Cerrado"' not in texto and 'value="Resuelto"' not in texto


# --- Transiciones inválidas y reglas --------------------------------------------------

@pytest.mark.parametrize("destino", ["En_atencion", "Resuelto", "Cerrado", "En_espera", "Basura"])
def test_transicion_invalida_no_cambia_ni_registra(client, destino):
    entrar(client, "responsable")
    antes = historial(client, "propio")
    respuesta = cambiar(client, "propio", destino)
    assert respuesta.status_code in (302, 400)
    assert estado(client, "propio") == "Registrado"
    assert historial(client, "propio") == antes


def test_estado_final_no_admite_mas_cambios(client):
    entrar(client, "responsable")
    cambiar(client, "propio", "Cancelado", motivo="Ya no se necesita")
    for destino in ("Asignado", "En_atencion", "Registrado", "Cerrado"):
        cambiar(client, "propio", destino)
        assert estado(client, "propio") == "Cancelado"


def test_ticket_sin_responsable_no_puede_asignarse(client):
    entrar(client, "admin")
    cambiar(client, "sin", "Asignado")
    assert estado(client, "sin") == "Registrado"


@pytest.mark.parametrize("destino,pasos", [
    ("En_espera", ("Asignado", "En_atencion")),
    ("Cancelado", ()),
])
def test_motivo_obligatorio(client, destino, pasos):
    entrar(client, "responsable")
    for p in pasos:
        cambiar(client, "propio", p)
    antes = estado(client, "propio")
    cambiar(client, "propio", destino, motivo="   ")
    assert estado(client, "propio") == antes


def test_cancelacion_guarda_motivo(client):
    entrar(client, "responsable")
    cambiar(client, "propio", "Cancelado", motivo="Equipo dado de baja")
    with client.application.app_context():
        t = ticket_de(client, "propio")
        assert t.estado == "Cancelado" and t.motivo_cancelacion == "Equipo dado de baja"
    tid = client.application.config["T"]["propio"]
    assert "Equipo dado de baja" in client.get(f"/tickets/{tid}").get_data(as_text=True)


def test_motivo_demasiado_largo_se_rechaza(client):
    entrar(client, "responsable")
    cambiar(client, "propio", "Cancelado", motivo="x" * 2001)
    assert estado(client, "propio") == "Registrado"


# --- Permisos -------------------------------------------------------------------------

def test_solicitante_no_cambia_estado(client):
    entrar(client, "solicitante")
    assert cambiar(client, "propio", "Asignado").status_code == 403
    assert estado(client, "propio") == "Registrado"


def test_responsable_ajeno_recibe_404_y_no_cambia(client):
    entrar(client, "responsable")
    assert cambiar(client, "otro", "Asignado").status_code == 404
    assert estado(client, "otro") == "Registrado"


def test_administrador_cambia_estado_de_cualquier_ticket(client):
    entrar(client, "admin")
    assert cambiar(client, "otro", "Asignado").status_code == 302
    assert estado(client, "otro") == "Asignado"


def test_sin_sesion_redirige_al_login(client):
    assert cambiar(client, "propio", "Asignado").status_code == 302
    assert estado(client, "propio") == "Registrado"


# --- Duplicados -------------------------------------------------------------------------

def test_duplicado_requiere_ticket_relacionado_activo(client):
    entrar(client, "admin")
    cambiar(client, "propio", "Duplicado", motivo="Mismo reporte")
    assert estado(client, "propio") == "Registrado"  # falta el ticket que continúa
    cambiar(client, "propio", "Duplicado", motivo="Mismo reporte", ticket_relacionado="TCK-999999")
    assert estado(client, "propio") == "Registrado"  # no existe
    propio = client.application.config["FOLIOS"]["propio"]
    cambiar(client, "propio", "Duplicado", motivo="Mismo reporte", ticket_relacionado=propio)
    assert estado(client, "propio") == "Registrado"  # no puede ser de sí mismo


def test_duplicado_guarda_relacion_y_cierra_el_ticket(client):
    entrar(client, "admin")
    otro = client.application.config["FOLIOS"]["otro"]
    cambiar(client, "propio", "Duplicado", motivo="Mismo reporte", ticket_relacionado=otro.lower())
    with client.application.app_context():
        t = ticket_de(client, "propio")
        assert t.estado == "Duplicado"
        assert t.duplicado_de.folio == otro
        assert t.historial[-1].id_ticket_relacionado == t.duplicado_de_ticket_id
    cambiar(client, "propio", "Asignado")
    assert estado(client, "propio") == "Duplicado"


def test_no_se_puede_duplicar_hacia_un_ticket_terminado(client):
    entrar(client, "admin")
    cambiar(client, "otro", "Cancelado", motivo="No aplica")
    otro = client.application.config["FOLIOS"]["otro"]
    cambiar(client, "propio", "Duplicado", motivo="x", ticket_relacionado=otro)
    assert estado(client, "propio") == "Registrado"


def test_responsable_no_puede_apuntar_a_ticket_ajeno(client):
    entrar(client, "responsable")
    otro = client.application.config["FOLIOS"]["otro"]
    cambiar(client, "propio", "Duplicado", motivo="x", ticket_relacionado=otro)
    assert estado(client, "propio") == "Registrado"


# --- Fuera de servicio y tiempos ------------------------------------------------------

def _a_atencion(client):
    cambiar(client, "propio", "Asignado")
    cambiar(client, "propio", "En_atencion")


def periodos(client):
    with client.application.app_context():
        return [(p.fecha_fin is None, p.motivo) for p in
                ticket_de(client, "propio").periodos_fuera_servicio]


def test_fuera_de_servicio_solo_durante_la_atencion(client):
    entrar(client, "responsable")
    tid = client.application.config["T"]["propio"]
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Sin energía"})
    assert periodos(client) == []
    _a_atencion(client)
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "  "})
    assert periodos(client) == []
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Sin energía"})
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Otro"})
    assert periodos(client) == [(True, "Sin energía")]  # solo un periodo abierto


def test_finalizar_periodo_y_resolver_lo_cierra(client):
    entrar(client, "responsable")
    tid = client.application.config["T"]["propio"]
    _a_atencion(client)
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Sin energía"})
    client.post(f"/tickets/{tid}/fuera-servicio/finalizar")
    assert periodos(client) == [(False, "Sin energía")]
    client.post(f"/tickets/{tid}/fuera-servicio/finalizar")  # nada abierto: sin error
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Otra falla"})
    client.post(f"/tickets/{tid}/resolver", data={
        "tipo_resolucion": "Con_solucion", "diagnostico": "Falla identificada",
        "solucion": "Se reemplazó el componente",
    })
    assert periodos(client) == [(False, "Sin energía"), (False, "Otra falla")]


def test_solicitante_no_registra_fuera_de_servicio(client):
    entrar(client, "responsable")
    _a_atencion(client)
    client.get("/logout")
    client.post("/logout")
    entrar(client, "solicitante")
    tid = client.application.config["T"]["propio"]
    assert client.post(f"/tickets/{tid}/fuera-servicio/iniciar",
                       data={"motivo": "x"}).status_code == 403


def _evento(minuto, nuevo, i):
    base = datetime(2026, 1, 1, 8, 0)
    return SimpleNamespace(fecha_cambio=base + timedelta(minutes=minuto),
                           estado_nuevo=nuevo, id_historial=i)


def test_calculo_de_tiempos_descuenta_fuera_de_servicio():
    base = datetime(2026, 1, 1, 8, 0)
    eventos = [_evento(0, "Registrado", 1), _evento(10, "Asignado", 2),
               _evento(20, "En_atencion", 3), _evento(80, "En_espera", 4),
               _evento(110, "En_atencion", 5), _evento(140, "Resuelto", 6)]
    # Fuera de servicio 30 min dentro del primer tramo de atención (20→80)
    periodo = SimpleNamespace(fecha_inicio=base + timedelta(minutes=30),
                              fecha_fin=base + timedelta(minutes=60))
    t = calcular_tiempos(eventos, [periodo], "Resuelto", ahora_=base + timedelta(hours=9))
    assert t["atencion"] == "1 h 0 min"   # (60 + 30) - 30
    assert t["espera"] == "30 min"
    assert t["fuera_servicio"] == "30 min"


def test_tramo_abierto_cuenta_hasta_ahora():
    base = datetime(2026, 1, 1, 8, 0)
    eventos = [_evento(0, "En_atencion", 1)]
    t = calcular_tiempos(eventos, [], "En_atencion", ahora_=base + timedelta(minutes=45))
    assert t["atencion"] == "45 min"


def test_detalle_muestra_historial_y_tiempos(client):
    entrar(client, "responsable")
    _a_atencion(client)
    tid = client.application.config["T"]["propio"]
    texto = client.get(f"/tickets/{tid}").get_data(as_text=True)
    assert "Historial de estados" in texto and "En atención" in texto
    assert "Fuera de servicio" in texto


# --- Integración con HU-05 y HU-07 ---------------------------------------------------

def test_reasignar_ticket_registrado_lo_deja_asignado(client):
    entrar(client, "admin")
    tid = client.application.config["T"]["sin"]
    with client.application.app_context():
        nuevo = Usuario.query.filter_by(correo="otro@test.com").one().id_usuario
        tipo = client.application.config.get("TIPO_ID") or 1
    r = client.post(f"/tickets/{tid}/clasificacion", data={
        "categoria": "Correctiva", "tipo_id": tipo, "responsable_id": nuevo})
    assert r.status_code == 302
    assert estado(client, "sin") == "Asignado"
    assert [n for _, n, _ in historial(client, "sin")] == ["Registrado", "Asignado"]


def test_ticket_terminado_no_se_reasigna(client):
    entrar(client, "admin")
    cambiar(client, "propio", "Cancelado", motivo="No aplica")
    tid = client.application.config["T"]["propio"]
    with client.application.app_context():
        nuevo = Usuario.query.filter_by(correo="otro@test.com").one().id_usuario
    r = client.post(f"/tickets/{tid}/clasificacion", data={
        "categoria": "Correctiva", "tipo_id": 1, "responsable_id": nuevo,
        "motivo": "Cambio"}, follow_redirects=True)
    assert "ya no se puede reasignar" in r.get_data(as_text=True)
    with client.application.app_context():
        assert ticket_de(client, "propio").id_responsable != nuevo


def test_filtro_de_listado_acepta_los_estados_nuevos(client):
    entrar(client, "admin")
    cambiar(client, "propio", "Asignado")
    cambiar(client, "propio", "En_atencion")
    r = client.get("/tickets/?estado=En_atencion").get_data(as_text=True)
    assert client.application.config["FOLIOS"]["propio"] in r
    assert client.application.config["FOLIOS"]["otro"] not in r
