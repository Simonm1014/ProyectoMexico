"""HU-09: comentarios y evidencias con seguimiento cronológico y permisos."""
import io
from datetime import datetime, timedelta

import pytest

from app import create_app, db
from app.models import (Rol, Ticket, TicketComentario, TicketEvidencia,
                        TicketParticipante, Usuario)
from catalogos import crear_catalogos, crear_equipo

PNG = b"\x89PNG\r\n\x1a\n" + b"contenido"
MB = 1024 * 1024


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        roles = {n: Rol(nombre=n) for n in ("Administrador", "Solicitante", "Responsable")}
        db.session.add_all(roles.values())
        db.session.flush()
        users = {}
        for key, rol in (("admin", "Administrador"), ("solicitante", "Solicitante"),
                         ("responsable", "Responsable"), ("ajeno", "Solicitante"),
                         ("ajeno_resp", "Responsable")):
            u = Usuario(nombre=key, apellido="Prueba", correo=f"{key}@test.com",
                        estado=True, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
            users[key] = u
        cat = crear_catalogos(db)
        equipo = crear_equipo(db, cat, "EQ-001", "Bomba", "Servicios")
        tickets = {}
        for clave, sol, resp in (("t1", "solicitante", "responsable"),
                                 ("t2", "ajeno", "ajeno_resp")):
            t = Ticket(titulo=clave, descripcion="d", creador=users[sol], equipo=equipo,
                       responsable=users[resp])
            db.session.add(t)
            db.session.flush()
            db.session.add_all([
                TicketParticipante(id_ticket=t.id_ticket, id_usuario=users[sol].id_usuario,
                                   tipo_participacion="Solicitante"),
                TicketParticipante(id_ticket=t.id_ticket, id_usuario=users[resp].id_usuario,
                                   tipo_participacion="Responsable")])
            tickets[clave] = t.id_ticket
        db.session.commit()
        app.config["T"] = tickets
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def entrar(client, quien):
    client.post("/logout")
    client.post("/login", data={"correo": f"{quien}@test.com", "password": "Clave123"})


def comentar(client, texto="Se revisó la bomba", clave="t1", archivo=None, **extra):
    data = {"comentario": texto, **extra}
    if archivo:
        data["evidencia"] = archivo
    return client.post(f"/tickets/{client.application.config['T'][clave]}/comentarios",
                       data=data, content_type="multipart/form-data")


def comentarios(client, clave="t1"):
    with client.application.app_context():
        tid = client.application.config["T"][clave]
        return [(c.comentario, c.usuario.correo) for c in
                TicketComentario.query.filter_by(id_ticket=tid).order_by(TicketComentario.id_comentario)]


# --- Criterio 1: participantes autorizados pueden comentar ----------------------------

@pytest.mark.parametrize("quien", ["solicitante", "responsable", "admin"])
def test_participante_autorizado_agrega_comentario(client, quien):
    entrar(client, quien)
    assert comentar(client).status_code == 302
    assert comentarios(client) == [("Se revisó la bomba", f"{quien}@test.com")]


def test_usuario_ajeno_recibe_404_y_no_crea_nada(client):
    for quien in ("ajeno", "ajeno_resp"):
        entrar(client, quien)
        assert comentar(client).status_code == 404
    assert comentarios(client) == []


def test_sin_sesion_no_puede_comentar(client):
    assert comentar(client).status_code == 302
    assert comentarios(client) == []


@pytest.mark.parametrize("texto", ["", "    ", "x" * 2001])
def test_comentario_invalido_se_rechaza(client, texto):
    entrar(client, "responsable")
    r = comentar(client, texto, )
    assert r.status_code == 302
    assert comentarios(client) == []


def test_comentario_de_2000_caracteres_se_acepta(client):
    entrar(client, "responsable")
    comentar(client, "x" * 2000)
    assert len(comentarios(client)[0][0]) == 2000


def test_ticket_cerrado_acepta_comentarios_de_cierre(client):
    entrar(client, "admin")
    with client.application.app_context():
        t = db.session.get(Ticket, client.application.config["T"]["t1"])
        t.estado = "Cerrado"
        db.session.commit()
    comentar(client, "Nota posterior al cierre")
    assert comentarios(client)[0][0] == "Nota posterior al cierre"


def test_el_texto_se_escapa_en_pantalla(client):
    entrar(client, "responsable")
    comentar(client, "<script>alert(1)</script>")
    tid = client.application.config["T"]["t1"]
    html = client.get(f"/tickets/{tid}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


# --- Criterio 2: autor y fecha inmutables -------------------------------------------

def test_autor_y_fecha_salen_del_servidor_no_del_formulario(client):
    entrar(client, "solicitante")
    with client.application.app_context():
        otro = Usuario.query.filter_by(correo="admin@test.com").one().id_usuario
    comentar(client, id_usuario=otro, fecha_creacion="2001-01-01", id_ticket=999)
    with client.application.app_context():
        c = TicketComentario.query.one()
        assert c.usuario.correo == "solicitante@test.com"
        assert c.fecha_creacion.year >= 2026
        assert c.id_ticket == client.application.config["T"]["t1"]


def test_no_existen_rutas_para_editar_ni_borrar(client):
    entrar(client, "admin")
    tid = client.application.config["T"]["t1"]
    comentar(client)
    for metodo in (client.put, client.patch, client.delete):
        assert metodo(f"/tickets/{tid}/comentarios").status_code == 405
    assert client.delete(f"/tickets/{tid}/comentarios/1").status_code == 404


def test_modelo_protege_autor_fecha_ticket_y_borrado(client):
    entrar(client, "responsable")
    comentar(client)
    with client.application.app_context():
        c = TicketComentario.query.one()
        otro = Usuario.query.filter_by(correo="admin@test.com").one().id_usuario
        for campo, valor in (("id_usuario", otro), ("fecha_creacion", datetime(2000, 1, 1)),
                             ("id_ticket", client.application.config["T"]["t2"])):
            setattr(c, campo, valor)
            with pytest.raises(ValueError):
                db.session.flush()
            db.session.rollback()
            c = TicketComentario.query.one()
        db.session.delete(c)
        with pytest.raises(ValueError):
            db.session.flush()
        db.session.rollback()
        assert TicketComentario.query.count() == 1


# --- Criterio 3: orden cronológico -----------------------------------------------------

def test_seguimiento_en_orden_cronologico(client):
    entrar(client, "responsable")
    base = datetime(2026, 5, 1, 9, 0)
    with client.application.app_context():
        tid = client.application.config["T"]["t1"]
        uid = Usuario.query.filter_by(correo="responsable@test.com").one().id_usuario
        # Insertados fuera de orden: la consulta debe ordenarlos por fecha.
        for minutos, texto in ((30, "tercero"), (0, "primero"), (10, "segundo")):
            db.session.add(TicketComentario(id_ticket=tid, id_usuario=uid, comentario=texto,
                                            fecha_creacion=base + timedelta(minutes=minutos)))
        db.session.commit()
    html = client.get(f"/tickets/{tid}").get_data(as_text=True)
    assert html.index("primero") < html.index("segundo") < html.index("tercero")


def test_seguimiento_integra_comentarios_estados_y_evidencias(client):
    entrar(client, "responsable")
    tid = client.application.config["T"]["t1"]
    comentar(client, "Diagnóstico inicial", archivo=(io.BytesIO(PNG), "foto.png"))
    client.post(f"/tickets/{tid}/estado", data={"estado": "Asignado"})
    comentar(client, "Se pidió el repuesto")
    html = client.get(f"/tickets/{tid}").get_data(as_text=True)
    seg = html[html.index('id="seguimiento"'):]
    assert seg.index("Diagnóstico inicial") < seg.index("Registrado → Asignado") < seg.index("Se pidió el repuesto")
    assert "foto.png" in seg


# --- Criterio 4: evidencias (tamaño y permisos) ---------------------------------------

def evidencias(client):
    with client.application.app_context():
        return [(e.nombre_archivo, e.id_comentario is not None) for e in TicketEvidencia.query.all()]


def test_comentario_con_evidencia_valida(client, tmp_path):
    entrar(client, "responsable")
    comentar(client, archivo=(io.BytesIO(PNG), "foto.png"))
    assert evidencias(client) == [("foto.png", True)]
    with client.application.app_context():
        e = TicketEvidencia.query.one()
        assert e.ruta_archivo != "foto.png" and e.tipo_mime == "image/png"
        assert (tmp_path / "up" / e.ruta_archivo).read_bytes() == PNG
        assert e.comentario.usuario.correo == "responsable@test.com"


def test_evidencia_de_exactamente_10_mb_se_acepta(client):
    entrar(client, "responsable")
    contenido = PNG + b"0" * (10 * MB - len(PNG))
    comentar(client, archivo=(io.BytesIO(contenido), "grande.png"))
    assert evidencias(client) == [("grande.png", True)]


@pytest.mark.parametrize("nombre,contenido", [
    ("grande.png", PNG + b"0" * (10 * MB)),            # más de 10 MB
    ("virus.exe", b"MZ contenido"),                    # extensión no permitida
    ("falso.png", b"esto no es una imagen"),           # firma que no coincide
    ("vacio.pdf", b""),                                # archivo vacío
])
def test_evidencia_invalida_no_guarda_comentario_ni_archivo(client, tmp_path, nombre, contenido):
    entrar(client, "responsable")
    r = comentar(client, archivo=(io.BytesIO(contenido), nombre))
    assert r.status_code == 302
    assert comentarios(client) == [] and evidencias(client) == []
    assert not (tmp_path / "up").exists() or not list((tmp_path / "up").iterdir())


def descargar(client, clave, id_ev):
    return client.get(f"/tickets/{client.application.config['T'][clave]}/evidencias/{id_ev}")


def test_descarga_solo_para_participantes_y_admin(client):
    entrar(client, "responsable")
    comentar(client, archivo=(io.BytesIO(PNG), "foto.png"))
    with client.application.app_context():
        id_ev = TicketEvidencia.query.one().id_evidencia
    for quien in ("responsable", "solicitante", "admin"):
        entrar(client, quien)
        r = descargar(client, "t1", id_ev)
        assert r.status_code == 200 and r.data == PNG
    for quien in ("ajeno", "ajeno_resp"):
        entrar(client, quien)
        assert descargar(client, "t1", id_ev).status_code == 404
    client.post("/logout")
    assert descargar(client, "t1", id_ev).status_code == 302


def test_evidencia_no_se_descarga_desde_otro_ticket(client):
    entrar(client, "admin")
    comentar(client, archivo=(io.BytesIO(PNG), "foto.png"))
    with client.application.app_context():
        id_ev = TicketEvidencia.query.one().id_evidencia
    assert descargar(client, "t2", id_ev).status_code == 404


def test_los_archivos_no_quedan_en_static(client):
    entrar(client, "admin")
    comentar(client, archivo=(io.BytesIO(PNG), "foto.png"))
    with client.application.app_context():
        e = TicketEvidencia.query.one()
        assert client.get(f"/static/{e.ruta_archivo}").status_code == 404
