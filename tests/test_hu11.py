"""HU-11: historial cronológico del ticket (eventos, autoría, integridad y permisos).

Con SQLite el historial se arma desde los modelos; en PostgreSQL lo entrega
`fn_historial_ticket` (ver tests/sql/test_hu11_historial.sql)."""
import io

import pytest

from app import create_app, db, historial as hist
from app.models import (Permiso, Rol, Ticket, TicketAsignacion, TicketHistorialEstado,
                        Usuario)
from catalogos import crear_catalogos, crear_equipo

PNG = b"\x89PNG\r\n\x1a\n" + b"contenido"


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        permiso = Permiso(nombre=hist.PERMISO)
        roles = {n: Rol(nombre=n, permisos=[permiso])
                 for n in ("Administrador", "Solicitante", "Responsable")}
        db.session.add_all(roles.values())
        db.session.flush()
        ids = {}
        for clave, rol in (("admin", "Administrador"), ("solicitante", "Solicitante"),
                           ("responsable", "Responsable"), ("otro_resp", "Responsable"),
                           ("ajeno", "Solicitante")):
            u = Usuario(nombre=clave.capitalize(), apellido="Prueba", correo=f"{clave}@test.com",
                        estado=True, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
            db.session.flush()
            ids[clave] = u.id_usuario
        cat = crear_catalogos(db)
        equipo = crear_equipo(db, cat, "EQ-001", "Bomba", "Servicios")
        db.session.commit()
        app.config.update(U=ids, EQUIPO=equipo.id_equipo,
                          PRIORIDAD=cat["prioridades"]["Alta"].id_prioridad,
                          TIPO=cat["tipos"]["Correctivo"].id_tipo)
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def entrar(client, quien):
    client.post("/logout")
    client.post("/login", data={"correo": f"{quien}@test.com", "password": "Clave123"})


def recorrido(client):
    """Ciclo real por las rutas de la aplicación: registro con evidencia, atención,
    comentario, fuera de servicio, reasignación con motivo y espera."""
    cfg = client.application.config
    entrar(client, "solicitante")
    respuesta = client.post("/tickets/nuevo", data={
        "titulo": "Fuga en la bomba", "descripcion": "Gotea por el sello",
        "detectado_por_id": cfg["U"]["solicitante"], "prioridad_id": cfg["PRIORIDAD"],
        "equipo_id": cfg["EQUIPO"], "responsable_id": cfg["U"]["responsable"],
        "evidencia": (io.BytesIO(PNG), "foto.png"),
    }, content_type="multipart/form-data")
    tid = int(respuesta.headers["Location"].rstrip("/").split("/")[-1])

    entrar(client, "responsable")
    client.post(f"/tickets/{tid}/estado", data={"estado": "En_atencion"})
    client.post(f"/tickets/{tid}/comentarios", data={"comentario": "Se cambió el sello <b>"},
                content_type="multipart/form-data")
    client.post(f"/tickets/{tid}/fuera-servicio/iniciar", data={"motivo": "Bomba apagada"})
    client.post(f"/tickets/{tid}/fuera-servicio/finalizar")

    entrar(client, "admin")
    client.post(f"/tickets/{tid}/clasificacion", data={
        "categoria": "Correctiva", "tipo_id": cfg["TIPO"],
        "responsable_id": cfg["U"]["otro_resp"], "motivo": "Vacaciones del responsable"})
    entrar(client, "otro_resp")
    client.post(f"/tickets/{tid}/estado", data={"estado": "En_espera",
                                                 "motivo": "Esperando repuesto"})
    return tid


def eventos(app, tid, quien="admin"):
    with app.app_context():
        return hist.historial(db.session.get(Ticket, tid),
                              db.session.get(Usuario, app.config["U"][quien]))


# --- Criterio 1: eventos relevantes del ciclo -----------------------------------------

def test_historial_reune_los_eventos_del_ciclo(app, client):
    tid = recorrido(client)
    tipos = {e.tipo for e in eventos(app, tid)}
    assert {"Registro", "Asignación", "Estado", "Comentario", "Evidencia",
            "Fuera de servicio"} <= tipos
    acciones = [e.accion for e in eventos(app, tid)]
    assert "Ticket registrado" in acciones
    assert "Cambio de estado: Asignado → En atención" in acciones
    assert "Cambio de estado: En atención → En espera" in acciones
    assert "Reasignación de responsable" in acciones
    assert "Fin de periodo fuera de servicio" in acciones


def test_historial_es_cronologico_y_empieza_con_el_registro(app, client):
    tid = recorrido(client)
    lista = eventos(app, tid)
    assert lista[0].tipo == "Registro"
    assert [e.fecha for e in lista] == sorted(e.fecha for e in lista)
    posicion = {e.accion: i for i, e in enumerate(lista)}
    assert posicion["Cambio de estado: Asignado → En atención"] \
        < posicion["Comentario registrado"] < posicion["Reasignación de responsable"] \
        < posicion["Cambio de estado: En atención → En espera"]


# --- Criterio 2: acción, momento y persona ---------------------------------------------

def test_cada_evento_identifica_accion_momento_y_persona(app, client):
    tid = recorrido(client)
    for e in eventos(app, tid):
        assert e.accion and e.fecha is not None
        if e.accion != "Fin de periodo fuera de servicio":  # lo cierra el sistema
            assert e.usuario and e.rol, e


def test_reasignacion_conserva_de_quien_a_quien_y_motivo(app, client):
    tid = recorrido(client)
    reasignacion = next(e for e in eventos(app, tid) if e.accion == "Reasignación de responsable")
    assert reasignacion.usuario == "Admin Prueba" and reasignacion.rol == "Administrador"
    assert "De: Responsable Prueba" in reasignacion.detalle
    assert "A: Otro_resp Prueba" in reasignacion.detalle
    assert "Vacaciones del responsable" in reasignacion.detalle


def test_espera_conserva_su_motivo_y_autor(app, client):
    tid = recorrido(client)
    espera = next(e for e in eventos(app, tid) if e.accion.endswith("→ En espera"))
    assert espera.detalle == "Esperando repuesto"
    assert espera.usuario == "Otro_resp Prueba"


def test_pagina_muestra_fecha_accion_y_persona(app, client):
    tid = recorrido(client)
    entrar(client, "solicitante")
    html = client.get(f"/tickets/{tid}/historial").get_data(as_text=True)
    assert "Ticket registrado" in html and "Reasignación de responsable" in html
    assert "Admin Prueba" in html and "Administrador" in html
    assert "Sistema" in html  # fin del fuera de servicio
    assert "Se cambió el sello &lt;b&gt;" in html  # el texto del usuario se escapa


def test_filtro_por_tipo_de_evento(app, client):
    tid = recorrido(client)
    entrar(client, "admin")
    html = client.get(f"/tickets/{tid}/historial?tipo=Comentario").get_data(as_text=True)
    assert "Comentario registrado" in html and "Ticket registrado" not in html
    html = client.get(f"/tickets/{tid}/historial?tipo=Inventado").get_data(as_text=True)
    assert "Ticket registrado" in html  # un tipo desconocido muestra todo


def test_detalle_enlaza_al_historial(app, client):
    tid = recorrido(client)
    entrar(client, "solicitante")
    html = client.get(f"/tickets/{tid}").get_data(as_text=True)
    assert f"/tickets/{tid}/historial" in html


# --- Criterio 3: los eventos no se editan ni se eliminan --------------------------------

@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_no_hay_rutas_para_modificar_el_historial(app, client, metodo):
    tid = recorrido(client)
    entrar(client, "admin")
    assert getattr(client, metodo)(f"/tickets/{tid}/historial").status_code == 405


def test_modelo_rechaza_editar_o_borrar_historial_de_estados(app, client):
    tid = recorrido(client)
    with app.app_context():
        registro = TicketHistorialEstado.query.filter_by(id_ticket=tid).first()
        registro.motivo = "alterado"
        with pytest.raises(ValueError, match="no pueden modificarse"):
            db.session.flush()
        db.session.rollback()
        db.session.delete(TicketHistorialEstado.query.filter_by(id_ticket=tid).first())
        with pytest.raises(ValueError, match="no pueden modificarse"):
            db.session.flush()
        db.session.rollback()


def test_modelo_rechaza_editar_o_borrar_asignaciones(app, client):
    tid = recorrido(client)
    with app.app_context():
        asignacion = TicketAsignacion.query.filter_by(id_ticket=tid).first()
        asignacion.motivo = "alterado"
        with pytest.raises(ValueError):
            db.session.flush()
        db.session.rollback()
        db.session.delete(TicketAsignacion.query.filter_by(id_ticket=tid).first())
        with pytest.raises(ValueError):
            db.session.flush()
        db.session.rollback()
        assert TicketAsignacion.query.filter_by(id_ticket=tid).count() == 2


# --- Criterio 4: respeta los permisos de consulta del ticket ----------------------------

@pytest.mark.parametrize("quien", ["solicitante", "responsable", "otro_resp", "admin"])
def test_participantes_autorizados_consultan(app, client, quien):
    tid = recorrido(client)
    entrar(client, quien)
    assert client.get(f"/tickets/{tid}/historial").status_code == 200


def test_responsable_reasignado_ya_no_consulta(app, client):
    tid = recorrido(client)  # "responsable" dejó de participar al ser reasignado
    entrar(client, "responsable")
    assert client.get(f"/tickets/{tid}/historial").status_code == 404


def test_usuario_ajeno_recibe_404(app, client):
    tid = recorrido(client)
    entrar(client, "ajeno")
    assert client.get(f"/tickets/{tid}/historial").status_code == 404


def test_ticket_inexistente_recibe_404(app, client):
    entrar(client, "admin")
    assert client.get("/tickets/9999/historial").status_code == 404


def test_sin_sesion_redirige_al_login(app, client):
    tid = recorrido(client)
    client.post("/logout")
    respuesta = client.get(f"/tickets/{tid}/historial")
    assert respuesta.status_code == 302 and "/login" in respuesta.headers["Location"]


def test_rol_sin_permiso_recibe_403_y_no_ve_el_enlace(app, client):
    tid = recorrido(client)
    with app.app_context():
        Rol.query.filter_by(nombre="Solicitante").one().permisos = []
        db.session.commit()
    entrar(client, "solicitante")
    assert client.get(f"/tickets/{tid}/historial").status_code == 403
    assert f"/tickets/{tid}/historial" not in client.get(f"/tickets/{tid}").get_data(as_text=True)
