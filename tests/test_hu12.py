"""HU-12: panel de tickets, mantenimientos preventivos y exportación CSV.

Datos ficticios: seis tickets en distintos estados, un administrador, dos responsables,
un solicitante, un usuario ajeno y un lector (puede ver el panel pero no exportar).
"""
import csv
import io
import re
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app, db
from app.models import (Equipo, Permiso, RegistroExportacion, Rol, Ticket,
                        TicketHistorialEstado, TicketParticipante, TicketResolucion, Usuario)
from catalogos import crear_catalogos, crear_equipo


def utc_ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "SECRET_KEY": "test", "TICKET_UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        db.create_all()
        permisos = {n: Permiso(nombre=n) for n in ("ver_panel", "exportar_tickets")}
        roles = {
            "Administrador": Rol(nombre="Administrador", permisos=list(permisos.values())),
            "Responsable": Rol(nombre="Responsable", permisos=list(permisos.values())),
            "Lector": Rol(nombre="Lector", permisos=[permisos["ver_panel"]]),
            "Solicitante": Rol(nombre="Solicitante"),
        }
        db.session.add_all(roles.values())
        db.session.flush()
        usuarios = {}
        for clave, rol in (("admin", "Administrador"), ("resp1", "Responsable"),
                           ("resp2", "Responsable"), ("solicitante", "Solicitante"),
                           ("ajeno", "Solicitante"), ("lector", "Lector")):
            u = Usuario(nombre=clave.capitalize(), apellido="Prueba", correo=f"{clave}@test.com",
                        estado=True, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
            db.session.flush()
            usuarios[clave] = u

        cat = crear_catalogos(db)
        ahora = utc_ahora()

        def equipo(codigo, area, valor=None, unidad=None, dias_registro=0):
            e = crear_equipo(db, cat, codigo, f"Equipo {codigo}", area)
            if valor:
                e.requiere_preventivo, e.periodicidad_valor, e.periodicidad_unidad = True, valor, unidad
            e.fecha_registro = ahora - timedelta(days=dias_registro)
            return e

        equipos = {
            "vencido": equipo("EQ-001", "Servicios", 1, "Meses", 60),
            "proximo": equipo("EQ-002", "Administración", 2, "Semanas", 10),
            "vigente": equipo("EQ-003", "Servicios", 6, "Meses", 0),
            "sin": equipo("EQ-004", "Administración"),
        }

        def ticket(clave, estado, prioridad, resp, tipo, equipo_, dias, categoria="Correctiva",
                   actualizado=None, **extra):
            t = Ticket(titulo=f"Ticket {clave}", descripcion="Descripción", estado=estado,
                       creador=usuarios["solicitante"], equipo=equipos[equipo_],
                       prioridad=cat["prioridades"][prioridad], tipo=cat["tipos"][tipo],
                       categoria=categoria, responsable=usuarios[resp] if resp else None,
                       fecha_creacion=ahora - timedelta(days=dias),
                       fecha_actualizacion=actualizado or ahora - timedelta(days=dias), **extra)
            db.session.add(t)
            db.session.flush()
            db.session.add(TicketParticipante(id_ticket=t.id_ticket,
                                              id_usuario=usuarios["solicitante"].id_usuario,
                                              tipo_participacion="Solicitante"))
            if resp:
                db.session.add(TicketParticipante(id_ticket=t.id_ticket,
                                                  id_usuario=usuarios[resp].id_usuario,
                                                  tipo_participacion="Responsable"))
            return t

        t1 = ticket("1", "En_atencion", "Alta", "resp1", "Correctivo", "vencido", 2,
                    actualizado=ahora)
        t2 = ticket("2", "En_espera", "Media", "resp2", "Correctivo", "proximo", 3,
                    actualizado=ahora - timedelta(days=10))
        t3 = ticket("3", "Registrado", "Critica", None, "Preventivo", "proximo", 1,
                    categoria="Preventiva", actualizado=ahora)
        t4 = ticket("4", "Resuelto", "Baja", "resp1", "Correctivo", "vigente", 5,
                    actualizado=ahora)
        t5 = ticket("5", "Cerrado", "Alta", "resp2", "Correctivo", "vencido", 20,
                    actualizado=ahora - timedelta(days=15))
        t6 = ticket("6", "Asignado", "Alta", "resp1", "Correctivo", "vencido", 1,
                    actualizado=ahora, reincidencia_de_ticket_id=t5.id_ticket)

        # Historial: t1 lleva 4 horas en atención; t5 se resolvió y cerró.
        db.session.add_all([
            TicketHistorialEstado(id_ticket=t1.id_ticket, estado_anterior="Asignado",
                                  estado_nuevo="En_atencion",
                                  fecha_cambio=ahora - timedelta(hours=4)),
            TicketHistorialEstado(id_ticket=t5.id_ticket, estado_anterior="En_atencion",
                                  estado_nuevo="Resuelto", fecha_cambio=ahora - timedelta(days=16)),
            TicketHistorialEstado(id_ticket=t5.id_ticket, estado_anterior="Resuelto",
                                  estado_nuevo="Cerrado", fecha_cambio=ahora - timedelta(days=15)),
            TicketResolucion(id_ticket=t5.id_ticket, id_usuario=usuarios["resp2"].id_usuario,
                             tipo_resolucion="Con_solucion", diagnostico="Sello",
                             solucion="Cambio", costo_mano_obra=100, costo_repuestos=50),
        ])
        db.session.commit()
        app.config.update(
            U={k: u.id_usuario for k, u in usuarios.items()},
            T={k: t.id_ticket for k, t in (("1", t1), ("2", t2), ("3", t3), ("4", t4),
                                            ("5", t5), ("6", t6))},
            AREAS={n: a.id_area for n, a in cat["areas"].items()},
            PRIORIDADES={n: p.id_prioridad for n, p in cat["prioridades"].items()},
            TIPOS={n: t.id_tipo for n, t in cat["tipos"].items()},
            EQUIPOS={k: e.id_equipo for k, e in equipos.items()},
            CAT=cat,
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


def indicadores(html):
    """Lee las tarjetas del panel: {'Tickets': 6, 'Abiertos': 4, ...}."""
    return {n: int(v) for n, v in re.findall(r"<span>([^<]+)</span><strong[^>]*>(\d+)</strong>", html)}


def panel(client, quien="admin", **filtros):
    entrar(client, quien)
    return client.get("/panel/", query_string=filtros)


def exportar(client, quien="admin", **filtros):
    entrar(client, quien)
    return client.get("/panel/exportar.csv", query_string=filtros)


def exportar_excel(client, quien="admin", **filtros):
    entrar(client, quien)
    return client.get("/panel/exportar.xlsx", query_string=filtros)


def filas_csv(respuesta):
    texto = respuesta.get_data(as_text=True)
    assert texto.startswith("﻿")
    return list(csv.DictReader(io.StringIO(texto.lstrip("﻿"))))


# --- Indicadores y conteos ---------------------------------------------------------------

def test_administrador_ve_los_indicadores_de_todos_los_tickets(client):
    r = panel(client)
    assert r.status_code == 200
    assert indicadores(r.get_data(as_text=True)) == {
        "Tickets": 6, "Abiertos": 4, "Sin responsable": 1, "Críticos abiertos": 1,
        "En espera": 1, "Resueltos por cerrar": 1, "Sin actividad reciente": 1,
        "Reincidencias": 1}


def test_el_resumen_distingue_estado_prioridad_area_responsable_y_tipo(client):
    html = panel(client).get_data(as_text=True)
    for texto in ("Por estado", "Por prioridad", "Por área", "Responsables (tickets abiertos)",
                  "Por tipo de solicitud", "En atención", "Crítica" if "Crítica" in html else "Critica",
                  "Sin asignar", "Preventivo", "Correctivo"):
        assert texto in html


def test_responsable_solo_cuenta_los_tickets_donde_participa(client):
    r = panel(client, "resp1")
    assert r.status_code == 200
    assert indicadores(r.get_data(as_text=True)) == {
        "Tickets": 3, "Abiertos": 2, "Sin responsable": 0, "Críticos abiertos": 0,
        "En espera": 0, "Resueltos por cerrar": 1, "Sin actividad reciente": 0,
        "Reincidencias": 1}
    html = r.get_data(as_text=True)
    assert "Ticket 3" not in html and "Ticket 2" not in html  # ajenos


@pytest.mark.parametrize("filtros,total", [
    ({"estado": "En_atencion"}, 1),
    ({"estado": "Registrado"}, 1),
    ({"prioridad": "Alta"}, 3),
    ({"tipo": "Preventivo"}, 1),
    ({"tipo": "Correctivo"}, 5),
    ({"area": "Servicios"}, 4),
    ({"area": "Administración"}, 2),
    ({"equipo": "vencido"}, 3),
    ({"responsable": "resp1"}, 3),
    ({"responsable": "resp2"}, 2),
    ({"estado": "Cerrado", "prioridad": "Alta"}, 1),                 # AND entre filtros
    ({"estado": "Cerrado", "prioridad": "Baja"}, 0),
    ({"area": "Servicios", "tipo": "Correctivo", "responsable": "resp1"}, 3),
])
def test_los_conteos_coinciden_con_los_tickets_que_cumplen_los_filtros(app, client, filtros, total):
    mapa = {"area": ("area_id", app.config["AREAS"]), "prioridad": ("prioridad_id", app.config["PRIORIDADES"]),
            "tipo": ("tipo_id", app.config["TIPOS"]), "equipo": ("equipo_id", app.config["EQUIPOS"]),
            "responsable": ("responsable_id", app.config["U"])}
    consulta = {}
    for clave, valor in filtros.items():
        if clave == "estado":
            consulta["estado"] = valor
        else:
            nombre, ids = mapa[clave]
            consulta[nombre] = ids[valor]
    html = panel(client, **consulta).get_data(as_text=True)
    assert indicadores(html)["Tickets"] == total
    # lo que se exporta es exactamente lo que se cuenta
    assert len(filas_csv(exportar(client, **consulta))) == total
    assert f"{total} de 6 ticket" in html


def test_la_tabla_lista_los_tickets_contados(client):
    html = panel(client).get_data(as_text=True)
    for n in range(1, 7):
        assert f"Ticket {n}" in html


def test_filtros_invalidos_se_ignoran_sin_error(client):
    r = panel(client, estado="nada", area_id="abc", prioridad_id="9999x", desde="no-es-fecha")
    assert r.status_code == 200
    assert indicadores(r.get_data(as_text=True))["Tickets"] == 6


def test_filtro_por_valor_inexistente_devuelve_cero_y_mensaje(client):
    html = panel(client, area_id=99999).get_data(as_text=True)
    assert indicadores(html)["Tickets"] == 0
    assert "No se encontraron tickets con los filtros aplicados" in html


def test_los_filtros_se_conservan_en_el_formulario(app, client):
    html = panel(client, estado="En_espera", desde="2020-01-02").get_data(as_text=True)
    assert 'value="2020-01-02"' in html
    assert re.search(r'<option value="En_espera"\s+selected', html)


# --- Fechas ----------------------------------------------------------------------------------

def test_el_filtro_de_fechas_usa_el_dia_de_la_zona_de_la_empresa(app, client):
    with app.app_context():
        t = Ticket(titulo="Noche", estado="Registrado", creador=db.session.get(Usuario, app.config["U"]["solicitante"]),
                   fecha_creacion=datetime(2020, 3, 10, 2, 0))  # 9/mar 21:00 en Bogotá
        db.session.add(t)
        db.session.commit()
    assert indicadores(panel(client, desde="2020-03-09", hasta="2020-03-09").get_data(as_text=True))["Tickets"] == 1
    assert indicadores(panel(client, desde="2020-03-10", hasta="2020-03-10").get_data(as_text=True))["Tickets"] == 0
    assert indicadores(panel(client, desde="2020-03-09", hasta="2020-03-10").get_data(as_text=True))["Tickets"] == 1


def test_el_rango_de_fechas_incluye_el_dia_final(client):
    hoy = (utc_ahora() - timedelta(hours=5)).date()
    assert indicadores(panel(client, hasta=hoy.isoformat()).get_data(as_text=True))["Tickets"] == 6
    ayer = (hoy - timedelta(days=1)).isoformat()
    assert indicadores(panel(client, desde=ayer).get_data(as_text=True))["Tickets"] >= 2


def test_fecha_inicial_posterior_a_la_final_avisa_e_ignora_las_fechas(client):
    html = panel(client, desde="2026-12-31", hasta="2026-01-01").get_data(as_text=True)
    assert "posterior a la final" in html
    assert indicadores(html)["Tickets"] == 6


# --- Permisos ----------------------------------------------------------------------------------

@pytest.mark.parametrize("quien", ["solicitante", "ajeno"])
def test_sin_permiso_de_panel_no_se_ve_ni_se_exporta(client, quien):
    assert panel(client, quien).status_code == 403
    assert exportar(client, quien).status_code == 403


def test_sin_sesion_se_redirige_al_login(client):
    for ruta in ("/panel/", "/panel/exportar.csv"):
        r = client.get(ruta)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_quien_solo_puede_ver_el_panel_no_exporta(client):
    r = panel(client, "lector")
    assert r.status_code == 200
    assert "Exportar CSV" not in r.get_data(as_text=True)
    assert exportar(client, "lector").status_code == 403


def test_responsable_exporta_solo_sus_tickets(client):
    filas = filas_csv(exportar(client, "resp1"))
    assert {f["titulo"] for f in filas} == {"Ticket 1", "Ticket 4", "Ticket 6"}


def test_filtrar_por_un_responsable_ajeno_no_amplia_lo_visible(app, client):
    consulta = {"responsable_id": app.config["U"]["resp2"]}
    assert indicadores(panel(client, "resp1", **consulta).get_data(as_text=True))["Tickets"] == 0
    assert filas_csv(exportar(client, "resp1", **consulta)) == []


def test_los_desplegables_no_ofrecen_datos_ajenos(client):
    html = panel(client, "resp1").get_data(as_text=True)
    assert "EQ-004" not in html          # solo aparece en tickets que no ve
    assert "Resp2 Prueba" not in html


def test_el_menu_muestra_el_panel_solo_a_quien_tiene_permiso(client):
    entrar(client, "admin")
    assert 'href="/panel/"' in client.get("/tickets/").get_data(as_text=True)
    entrar(client, "solicitante")
    assert 'href="/panel/"' not in client.get("/tickets/").get_data(as_text=True)


# --- Exportación CSV --------------------------------------------------------------------------

def test_la_exportacion_es_un_csv_descargable_con_las_columnas_esperadas(client):
    r = exportar(client)
    assert r.status_code == 200
    assert r.mimetype == "text/csv"
    assert re.match(r'attachment; filename="tickets_\d{8}_\d{4}\.csv"',
                    r.headers["Content-Disposition"])
    encabezado = r.get_data(as_text=True).lstrip("﻿").splitlines()[0].split(",")
    assert encabezado[:3] == ["folio", "titulo", "estado"]
    assert "horas_atencion" in encabezado and "costo_total" in encabezado
    assert len(filas_csv(r)) == 6


def test_el_csv_incluye_resolucion_costos_reincidencia_y_tiempos(client):
    filas = {f["titulo"]: f for f in filas_csv(exportar(client))}
    cerrado = filas["Ticket 5"]
    assert cerrado["estado"] == "Cerrado" and cerrado["tipo_resolucion"] == "Con_solucion"
    assert cerrado["costo_total"] == "150.00"
    assert cerrado["fecha_resolucion"] and cerrado["fecha_cierre"]
    assert filas["Ticket 6"]["reincidencia_de"] == cerrado["folio"]
    assert filas["Ticket 1"]["horas_atencion"].startswith("4.0")
    assert filas["Ticket 1"]["responsable"] == "Resp1 Prueba"
    assert filas["Ticket 3"]["responsable"] == ""           # sin responsable


def _ticket_con_titulo(app, titulo):
    with app.app_context():
        db.session.add(Ticket(titulo=titulo, estado="Registrado",
                              creador=db.session.get(Usuario, app.config["U"]["solicitante"])))
        db.session.commit()


def test_el_csv_neutraliza_formulas_de_hoja_de_calculo(app, client):
    _ticket_con_titulo(app, '=HYPERLINK("http://x","clic")')
    titulos = [f["titulo"] for f in filas_csv(exportar(client))]
    assert not any(t.startswith("=") for t in titulos)
    assert '\'=HYPERLINK("http://x","clic")' in titulos


def test_el_csv_conserva_tildes_y_comas(app, client):
    texto = 'Fuga, válvula "principal" — reparación'
    _ticket_con_titulo(app, texto)
    assert texto in [f["titulo"] for f in filas_csv(exportar(client))]


def test_cada_exportacion_queda_registrada_con_sus_filtros(app, client):
    exportar(client, estado="Cerrado", area_id=app.config["AREAS"]["Servicios"])
    with app.app_context():
        registro = RegistroExportacion.query.one()
        assert registro.id_usuario == app.config["U"]["admin"]
        assert registro.formato == "CSV" and registro.filas == 1
        assert registro.filtros["estado"] == "Cerrado"
        assert registro.filtros["area_id"] == app.config["AREAS"]["Servicios"]
        registro.filas = 5
        with pytest.raises(ValueError):
            db.session.commit()
        db.session.rollback()


def test_el_enlace_de_exportar_conserva_los_filtros_del_panel(client):
    html = panel(client, estado="Cerrado", desde="2020-01-01").get_data(as_text=True)
    enlace = re.search(r'href="(/panel/exportar\.csv[^"]*)"', html).group(1)
    assert "estado=Cerrado" in enlace and "desde=2020-01-01" in enlace


# --- Mantenimientos preventivos --------------------------------------------------------------

def situaciones(html):
    """{'EQ-001': 'Vencido', ...} a partir de la tabla de preventivos."""
    seccion = html.split('id="preventivos"')[1].split("Tickets incluidos")[0]
    return dict(re.findall(r"(EQ-\d{3}) · .*?badge situacion-[a-z]+\">([^<]+)<", seccion, re.S))


def test_el_panel_distingue_mantenimientos_proximos_y_vencidos(client):
    html = panel(client).get_data(as_text=True)
    assert situaciones(html) == {"EQ-001": "Vencido", "EQ-002": "Próximo", "EQ-003": "Vigente"}
    assert "EQ-004" not in html.split('id="preventivos"')[1].split("Tickets incluidos")[0]


def test_los_preventivos_se_ordenan_por_proxima_fecha(client):
    seccion = panel(client).get_data(as_text=True).split('id="preventivos"')[1]
    assert seccion.index("EQ-001") < seccion.index("EQ-002") < seccion.index("EQ-003")


def test_se_puede_filtrar_los_preventivos_por_situacion(client):
    assert situaciones(panel(client, situacion="Vencido").get_data(as_text=True)) == {"EQ-001": "Vencido"}
    assert situaciones(panel(client, situacion="Próximo").get_data(as_text=True)) == {"EQ-002": "Próximo"}
    html = panel(client, situacion="Vigente").get_data(as_text=True)
    assert situaciones(html) == {"EQ-003": "Vigente"}


def test_los_preventivos_respetan_los_filtros_de_area_y_equipo(app, client):
    por_area = panel(client, area_id=app.config["AREAS"]["Administración"]).get_data(as_text=True)
    assert situaciones(por_area) == {"EQ-002": "Próximo"}
    por_equipo = panel(client, equipo_id=app.config["EQUIPOS"]["vigente"]).get_data(as_text=True)
    assert situaciones(por_equipo) == {"EQ-003": "Vigente"}


def test_el_dato_de_ticket_preventivo_abierto_solo_cuenta_tickets_visibles(client):
    def abierto(html, codigo):
        fila = re.search(codigo + r" · .*?</tr>", html.split('id="preventivos"')[1], re.S).group(0)
        return "Abierto" in fila
    assert abierto(panel(client, "admin").get_data(as_text=True), "EQ-002") is True    # ticket 3
    assert abierto(panel(client, "resp1").get_data(as_text=True), "EQ-002") is False   # no lo ve


def test_resolver_un_preventivo_con_solucion_reinicia_el_plazo(app, client):
    with app.app_context():
        t = Ticket(titulo="Preventivo hecho", estado="Resuelto", categoria="Preventiva",
                   creador=db.session.get(Usuario, app.config["U"]["solicitante"]),
                   id_equipo=app.config["EQUIPOS"]["vencido"],
                   id_tipo=app.config["TIPOS"]["Preventivo"])
        db.session.add(t)
        db.session.flush()
        db.session.add(TicketHistorialEstado(id_ticket=t.id_ticket, estado_anterior="En_atencion",
                                             estado_nuevo="Resuelto",
                                             fecha_cambio=utc_ahora() - timedelta(days=2)))
        db.session.add(TicketResolucion(id_ticket=t.id_ticket,
                                        id_usuario=app.config["U"]["admin"],
                                        tipo_resolucion="Con_solucion", diagnostico="ok",
                                        solucion="Mantenimiento hecho"))
        db.session.commit()
    assert situaciones(panel(client).get_data(as_text=True))["EQ-001"] == "Vigente"


def test_un_preventivo_resuelto_sin_solucion_no_reinicia_el_plazo(app, client):
    with app.app_context():
        t = Ticket(titulo="Preventivo fallido", estado="Resuelto", categoria="Preventiva",
                   creador=db.session.get(Usuario, app.config["U"]["solicitante"]),
                   id_equipo=app.config["EQUIPOS"]["vencido"])
        db.session.add(t)
        db.session.flush()
        db.session.add(TicketHistorialEstado(id_ticket=t.id_ticket, estado_anterior="En_atencion",
                                             estado_nuevo="Resuelto",
                                             fecha_cambio=utc_ahora() - timedelta(days=2)))
        db.session.add(TicketResolucion(id_ticket=t.id_ticket,
                                        id_usuario=app.config["U"]["admin"],
                                        tipo_resolucion="Sin_solucion", diagnostico="ok",
                                        justificacion="No se pudo", acciones_intentadas="Intento"))
        db.session.commit()
    assert situaciones(panel(client).get_data(as_text=True))["EQ-001"] == "Vencido"


def test_sin_datos_preventivos_el_panel_lo_indica(app, client):
    html = panel(client, equipo_id=app.config["EQUIPOS"]["sin"]).get_data(as_text=True)
    assert "No hay equipos con mantenimiento preventivo programado" in html


def test_equipos_inactivos_no_aparecen_en_los_preventivos(app, client):
    with app.app_context():
        db.session.get(Equipo, app.config["EQUIPOS"]["vencido"]).estado = False
        db.session.commit()
    assert "EQ-001" not in situaciones(panel(client).get_data(as_text=True))


@pytest.mark.parametrize("valor,unidad,desde,esperada", [
    (10, "Dias", datetime(2026, 1, 25), datetime(2026, 2, 4)),
    (2, "Semanas", datetime(2026, 1, 1), datetime(2026, 1, 15)),
    (1, "Meses", datetime(2026, 1, 31), datetime(2026, 2, 28)),   # mes más corto
    (6, "Meses", datetime(2026, 8, 15), datetime(2027, 2, 15)),   # cruza de año
])
def test_calculo_de_la_proxima_fecha(valor, unidad, desde, esperada):
    from app.panel import _sumar
    assert _sumar(desde, valor, unidad) == esperada


# --- Gráficos y tarjetas clicables ---------------------------------------------------------------

def datos_graficos(html):
    import json
    return json.loads(re.search(r'id="datos-graficos" type="application/json">(.*?)</script>', html, re.S).group(1))


def test_los_graficos_usan_los_mismos_conteos_que_el_resumen(client):
    html = panel(client).get_data(as_text=True)
    g = datos_graficos(html)
    assert sum(f["valor"] for f in g["estado"]) == 6
    assert {f["clave"]: f["valor"] for f in g["estado"]} == {
        "Registrado": 1, "Asignado": 1, "En_atencion": 1, "En_espera": 1, "Resuelto": 1, "Cerrado": 1}
    assert sum(f["valor"] for f in g["prioridad"]) == 6
    assert sum(f["valor"] for f in g["area"]) == 6
    for id_ in ("g-estado", "g-prioridad", "g-area"):
        assert f'id="{id_}"' in html


def test_los_graficos_respetan_filtros_y_permisos(client):
    assert sum(f["valor"] for f in datos_graficos(panel(client, "resp1").get_data(as_text=True))["estado"]) == 3
    g = datos_graficos(panel(client, estado="Cerrado").get_data(as_text=True))
    assert [f["clave"] for f in g["estado"]] == ["Cerrado"]


def test_cada_seccion_del_grafico_trae_el_filtro_que_la_representa(app, client):
    g = datos_graficos(panel(client).get_data(as_text=True))
    assert all(f["param"] == "prioridad_id" and f["clave"] for f in g["prioridad"])
    assert {f["clave"] for f in g["area"]} == set(app.config["AREAS"].values())


def test_sin_tickets_no_se_dibujan_graficos(client):
    html = panel(client, area_id=99999).get_data(as_text=True)
    assert 'id="g-estado"' not in html and "Sin tickets." in html


def test_chart_js_se_sirve_desde_el_proyecto(client):
    html = panel(client).get_data(as_text=True)
    assert "cdn" not in html.lower() and "http://" not in html
    for ruta in re.findall(r'<script src="(/static/[^"]+)"', html):
        assert client.get(ruta).status_code == 200


def test_las_tarjetas_de_espera_y_por_cerrar_filtran_el_panel(client):
    html = panel(client).get_data(as_text=True)
    assert 'href="/panel/?estado=En_espera"' in html and 'href="/panel/?estado=Resuelto"' in html
    assert indicadores(panel(client, estado="En_espera").get_data(as_text=True))["Tickets"] == 1
    assert indicadores(panel(client, estado="Resuelto").get_data(as_text=True))["Tickets"] == 1


# --- Exportación a Excel (misma información que el CSV) ---------------------------------------------

def filas_excel(respuesta):
    from openpyxl import load_workbook
    hoja = load_workbook(io.BytesIO(respuesta.data)).active
    filas = list(hoja.iter_rows(values_only=True))
    return filas[0], filas[1:]


def test_el_excel_trae_las_mismas_filas_que_el_csv_y_el_panel(client):
    r = exportar_excel(client)
    assert r.status_code == 200
    assert r.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert re.match(r'attachment; filename="tickets_\d{8}_\d{4}\.xlsx"', r.headers["Content-Disposition"])
    encabezado, filas = filas_excel(r)
    assert len(filas) == len(filas_csv(exportar(client))) == 6
    assert encabezado[0] == "Folio" and "Horas atencion" in encabezado


def test_el_excel_guarda_numeros_y_fechas_como_tales(client):
    from datetime import datetime as dt
    encabezado, filas = filas_excel(exportar_excel(client))
    fila = next(f for f in filas if f[1] == "Ticket 5")
    assert isinstance(fila[11], dt) and isinstance(fila[19], (int, float)) and fila[19] == 150
    assert isinstance(next(f for f in filas if f[1] == "Ticket 1")[15], (int, float))


def test_el_excel_respeta_filtros_y_permisos(app, client):
    assert len(filas_excel(exportar_excel(client, estado="Cerrado"))[1]) == 1
    assert {f[1] for f in filas_excel(exportar_excel(client, "resp1"))[1]} == {"Ticket 1", "Ticket 4", "Ticket 6"}
    assert exportar_excel(client, "lector").status_code == 403
    assert exportar_excel(client, "solicitante").status_code == 403
    client.post("/logout")
    assert client.get("/panel/exportar.xlsx").status_code == 302


def test_el_excel_no_interpreta_formulas_y_se_registra(app, client):
    _ticket_con_titulo(app, '=1+1')
    _, filas = filas_excel(exportar_excel(client))
    celda = next(f[1] for f in filas if f[1] and "1+1" in str(f[1]))
    assert celda == "=1+1"            # se guarda como texto, no como fórmula
    from openpyxl import load_workbook
    hoja = load_workbook(io.BytesIO(exportar_excel(client).data)).active
    assert all(c.data_type != "f" for fila in hoja.iter_rows() for c in fila)
    with app.app_context():
        assert RegistroExportacion.query.filter_by(formato="XLSX").count() == 2


def test_el_panel_ofrece_excel_y_csv_con_los_filtros(client):
    html = panel(client, estado="Cerrado").get_data(as_text=True)
    assert "/panel/exportar.xlsx?estado=Cerrado" in html and "/panel/exportar.csv?estado=Cerrado" in html
