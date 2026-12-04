"""HU-12: panel de seguimiento, mantenimientos preventivos y exportación CSV.

Una sola función (`tickets_del_panel`) decide qué tickets entran: primero la
autorización (administrador: todos; los demás: solo donde participan) y después los
filtros. De ahí salen el resumen, las distribuciones, la tabla de tickets incluidos
y el CSV, así que los conteos siempre coinciden con las filas que se ven y se exportan.

Las fechas del filtro son días de la zona horaria de la empresa (`APP_TIMEZONE`) y se
comparan contra la fecha de creación, que se guarda en UTC.
"""
import csv
import io
import os
from calendar import monthrange
from datetime import datetime, time, timedelta, timezone

from flask import Blueprint, Response, flash, render_template, request, url_for
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from . import _zona, db, estados as est
from .auth import login_required, permiso_requerido
from .models import (Equipo, RegistroExportacion, Ticket, TicketHistorialEstado,
                     TicketResolucion, TipoSolicitud)
from .paginacion import paginar
from .tickets import (_entero, opciones_filtro, prioridades_activas, responsable_actual,
                      tickets_visibles, tipos_activos, usuario_actual)

bp = Blueprint("panel", __name__, url_prefix="/panel")

PERMISO_PANEL = "ver_panel"
PERMISO_EXPORTAR = "exportar_tickets"
DIAS_SIN_ACTIVIDAD = 7      # un ticket abierto sin cambios en estos días se marca como desatendido
DIAS_PROXIMO = 7            # un preventivo que vence en estos días es "próximo"
NIVEL_CRITICO = 4           # prioridad Crítica
FINALES = ("Resuelto", *est.TERMINALES)
SITUACIONES = ("Vencido", "Próximo", "Vigente")


def _zona_empresa():
    return _zona(os.getenv("APP_TIMEZONE", "America/Bogota"))


def _local(valor):
    """Fecha guardada en UTC -> fecha y hora de la zona de la empresa."""
    return valor.replace(tzinfo=timezone.utc).astimezone(_zona_empresa())


def abierto(ticket):
    return ticket.estado not in FINALES


def _fecha(valor):
    try:
        return datetime.strptime((valor or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def leer_filtros(args):
    """Normaliza los filtros de la URL; los valores no válidos se ignoran."""
    estado = args.get("estado", "")
    situacion = args.get("situacion", "")
    return {
        "desde": _fecha(args.get("desde")),
        "hasta": _fecha(args.get("hasta")),
        "area_id": _entero(args.get("area_id")),
        "equipo_id": _entero(args.get("equipo_id")),
        "prioridad_id": _entero(args.get("prioridad_id")),
        "responsable_id": _entero(args.get("responsable_id")),
        "tipo_id": _entero(args.get("tipo_id")),
        "estado": estado if estado in est.ESTADOS else "",
        "situacion": situacion if situacion in SITUACIONES else "",
    }


def _filtros_en_url(filtros):
    """Filtros activos como parámetros de URL (para el enlace de exportación)."""
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v)
            for k, v in filtros.items() if v not in (None, "")}


def tickets_del_panel(usuario, filtros):
    """Tickets que el usuario puede ver y que cumplen los filtros (AND)."""
    lista = tickets_visibles(usuario, {
        k: filtros[k] for k in ("equipo_id", "area_id", "responsable_id",
                                "prioridad_id", "estado")})
    zona = _zona_empresa()

    def limite_utc(dia):
        return datetime.combine(dia, time.min, tzinfo=zona).astimezone(
            timezone.utc).replace(tzinfo=None)

    if filtros["desde"]:
        inicio = limite_utc(filtros["desde"])
        lista = [t for t in lista if t.fecha_creacion >= inicio]
    if filtros["hasta"]:
        fin = limite_utc(filtros["hasta"] + timedelta(days=1))  # el día final se incluye
        lista = [t for t in lista if t.fecha_creacion < fin]
    if filtros["tipo_id"]:
        lista = [t for t in lista if t.id_tipo == filtros["tipo_id"]]
    return lista


# --- Indicadores -----------------------------------------------------------------------

def resumen(tickets, ahora=None):
    """Indicadores principales de los tickets incluidos."""
    ahora = ahora or est.ahora()
    limite = ahora - timedelta(days=DIAS_SIN_ACTIVIDAD)
    abiertos = [t for t in tickets if abierto(t)]
    return {
        "total": len(tickets),
        "abiertos": len(abiertos),
        "sin_responsable": sum(responsable_actual(t) is None for t in abiertos),
        "criticos": sum(bool(t.prioridad) and t.prioridad.nivel >= NIVEL_CRITICO
                        for t in abiertos),
        "en_espera": sum(t.estado == "En_espera" for t in tickets),
        "por_cerrar": sum(t.estado == "Resuelto" for t in tickets),
        "sin_actividad": sum(bool(t.fecha_actualizacion) and t.fecha_actualizacion < limite
                             for t in abiertos),
        "reincidencias": sum(t.reincidencia_de_ticket_id is not None for t in tickets),
    }


def _contar(tickets, clave):
    conteo = {}
    for t in tickets:
        conteo[clave(t)] = conteo.get(clave(t), 0) + 1
    return conteo


def distribuciones(tickets):
    """Conteos por estado, prioridad, área, responsable (abiertos) y tipo."""
    por_estado = _contar(tickets, lambda t: t.estado)
    por_prioridad = _contar(tickets, lambda t: t.prioridad.nombre if t.prioridad else "Sin prioridad")
    orden_prioridad = {p.nombre: p.nivel for p in prioridades_activas()}
    por_area = _contar(tickets, lambda t: t.equipo.area.nombre if t.equipo else "Sin área")
    por_responsable = _contar(
        [t for t in tickets if abierto(t)],
        lambda t: (f"{responsable_actual(t).nombre} {responsable_actual(t).apellido}"
                   if responsable_actual(t) else "Sin asignar"))
    por_tipo = _contar(tickets, lambda t: t.tipo.nombre if t.tipo else "Sin tipo")

    def ordenar(conteo):  # de mayor a menor; empates por nombre
        return sorted(conteo.items(), key=lambda par: (-par[1], par[0]))

    return {
        "estado": [(est.etiqueta(e), por_estado[e]) for e in est.ESTADOS if e in por_estado],
        "prioridad": sorted(por_prioridad.items(),
                            key=lambda par: (-orden_prioridad.get(par[0], 0), par[0])),
        "area": ordenar(por_area),
        "responsable": ordenar(por_responsable),
        "tipo": ordenar(por_tipo),
    }


def graficos(tickets):
    """Datos de los gráficos: lo mismo que las listas de distribución, con la clave para filtrar."""
    ids_prioridad = {p.nombre: p.id_prioridad for p in prioridades_activas()}
    ids_area = {t.equipo.area.nombre: t.equipo.area.id_area for t in tickets if t.equipo}
    dist = distribuciones(tickets)
    por_codigo = _contar(tickets, lambda t: t.estado)
    return {
        "estado": [{"etiqueta": est.etiqueta(e), "valor": por_codigo[e], "param": "estado", "clave": e}
                   for e in est.ESTADOS if e in por_codigo],
        "prioridad": [{"etiqueta": n, "valor": v, "param": "prioridad_id", "clave": ids_prioridad.get(n)}
                      for n, v in dist["prioridad"]],
        "area": [{"etiqueta": n, "valor": v, "param": "area_id", "clave": ids_area.get(n)}
                 for n, v in dist["area"]],
    }


# --- Mantenimientos preventivos ----------------------------------------------------------

def _sumar(fecha, valor, unidad):
    if unidad == "Dias":
        return fecha + timedelta(days=valor)
    if unidad == "Semanas":
        return fecha + timedelta(weeks=valor)
    meses = fecha.month - 1 + valor  # Meses: se ajusta al último día si el mes es más corto
    anio, mes = fecha.year + meses // 12, meses % 12 + 1
    return fecha.replace(year=anio, month=mes, day=min(fecha.day, monthrange(anio, mes)[1]))


def _ultimo_preventivo(ids_equipo):
    """Última vez que se resolvió con solución un ticket preventivo de cada equipo."""
    filas = (db.session.query(Ticket.id_equipo, func.max(TicketHistorialEstado.fecha_cambio))
             .join(TicketHistorialEstado, TicketHistorialEstado.id_ticket == Ticket.id_ticket)
             .outerjoin(TipoSolicitud, TipoSolicitud.id_tipo == Ticket.id_tipo)
             .filter(Ticket.id_equipo.in_(ids_equipo),
                     TicketHistorialEstado.estado_nuevo == "Resuelto",
                     or_(TipoSolicitud.nombre == "Preventivo", Ticket.categoria == "Preventiva"),
                     ~Ticket.resolucion.has(TicketResolucion.tipo_resolucion == "Sin_solucion"))
             .group_by(Ticket.id_equipo).all())
    return dict(filas)


def preventivos(visibles, filtros, ahora=None):
    """Equipos con mantenimiento preventivo, con su próxima fecha y su situación.

    La última fecha es la última resolución con solución de un ticket preventivo del
    equipo; si nunca ocurrió, la fecha de registro del equipo. Situación: Vencido si la
    próxima fecha ya pasó, Próximo si llega en `DIAS_PROXIMO` días o menos, Vigente en
    otro caso. Si el ticket preventivo abierto del equipo es de otra persona, no se
    cuenta: solo se consideran los tickets que el usuario puede ver.
    """
    ahora = ahora or est.ahora()
    consulta = (Equipo.query.options(joinedload(Equipo.area))
                .filter(Equipo.estado.is_(True), Equipo.requiere_preventivo.is_(True)))
    if filtros["area_id"]:
        consulta = consulta.filter(Equipo.id_area == filtros["area_id"])
    if filtros["equipo_id"]:
        consulta = consulta.filter(Equipo.id_equipo == filtros["equipo_id"])
    equipos = consulta.all()
    if not equipos:
        return []
    ultimas = _ultimo_preventivo([e.id_equipo for e in equipos])
    con_abierto = {t.id_equipo for t in visibles
                   if abierto(t) and ((t.tipo and t.tipo.nombre == "Preventivo")
                                      or t.categoria == "Preventiva")}
    hoy = _local(ahora).date()
    filas = []
    for e in equipos:
        ultima = ultimas.get(e.id_equipo) or e.fecha_registro or ahora
        proxima = _local(_sumar(ultima, e.periodicidad_valor, e.periodicidad_unidad)).date()
        dias = (proxima - hoy).days
        situacion = "Vencido" if dias < 0 else "Próximo" if dias <= DIAS_PROXIMO else "Vigente"
        if filtros["situacion"] and situacion != filtros["situacion"]:
            continue
        filas.append({
            "equipo": e, "periodicidad": f"{e.periodicidad_valor} {e.periodicidad_unidad}",
            "ultima": _local(ultima).date(), "proxima": proxima, "dias": dias,
            "situacion": situacion, "ticket_abierto": e.id_equipo in con_abierto,
        })
    return sorted(filas, key=lambda f: (f["proxima"], f["equipo"].codigo))


# --- Rutas ---------------------------------------------------------------------------------

def _tiene_permiso(usuario, nombre):
    return any(p.nombre == nombre for p in usuario.rol.permisos)


@bp.route("/")
@login_required
@permiso_requerido(PERMISO_PANEL)
def panel():
    usuario = usuario_actual()
    filtros = leer_filtros(request.args)
    if filtros["desde"] and filtros["hasta"] and filtros["desde"] > filtros["hasta"]:
        flash("La fecha inicial es posterior a la final; se ignoraron las fechas.")
        filtros["desde"] = filtros["hasta"] = None
    visibles = tickets_visibles(usuario)
    tickets = tickets_del_panel(usuario, filtros)
    filtrando = any(v not in (None, "") for v in filtros.values())
    pagina, paginacion = paginar(tickets, "panel.panel", por_pagina=10)
    lista_preventivos = preventivos(visibles, filtros)
    sin_filtro_situacion = preventivos(visibles, {**filtros, "situacion": ""}) \
        if filtros["situacion"] else lista_preventivos
    return render_template(
        "panel.html", usuario=usuario, filtros=filtros, filtrando=filtrando,
        resumen=resumen(tickets), dist=distribuciones(tickets), graficos=graficos(tickets),
        enlaces={e: url_for('panel.panel', **{**_filtros_en_url(filtros), 'estado': e})
                 for e in ('En_espera', 'Resuelto')}, tickets=pagina,
        total=len(tickets), total_visibles=len(visibles), paginacion=paginacion,
        preventivos=lista_preventivos,
        hay_preventivos=bool(sin_filtro_situacion), situaciones=SITUACIONES,
        opciones=opciones_filtro(visibles), prioridades=prioridades_activas(),
        tipos=tipos_activos(), estados=tuple(est.ESTADOS.items()),
        puede_exportar=_tiene_permiso(usuario, PERMISO_EXPORTAR),
        parametros=_filtros_en_url(filtros))


def _hora(valor):
    return _local(valor).strftime("%Y-%m-%d %H:%M:%S") if valor else ""


def _horas(segundos):
    return f"{segundos / 3600:.2f}"


def _seguro(texto):
    """Neutraliza la inyección de fórmulas al abrir el CSV en una hoja de cálculo."""
    texto = "" if texto is None else str(texto)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


COLUMNAS = ("folio", "titulo", "estado", "tipo", "categoria", "prioridad", "equipo_codigo",
            "equipo", "area", "solicitante", "responsable", "fecha_creacion",
            "fecha_actualizacion", "fecha_resolucion", "fecha_cierre", "horas_atencion",
            "horas_espera", "horas_fuera_servicio", "tipo_resolucion", "costo_total",
            "reincidencia_de")


def _fila(t, ahora, seguro=True):
    _seguro_ = _seguro if seguro else (lambda x: "" if x is None else str(x))
    def fecha_de(estado):
        fechas = [h.fecha_cambio for h in t.historial if h.estado_nuevo == estado]
        return max(fechas) if fechas else None

    tiempos = est.calcular_segundos(t.historial, t.periodos_fuera_servicio, t.estado, ahora)
    nombre = lambda u: f"{u.nombre} {u.apellido}" if u else ""  # noqa: E731
    r = t.resolucion
    return [
        t.folio, _seguro_(t.titulo), est.etiqueta(t.estado), t.tipo.nombre if t.tipo else "",
        t.categoria or "", t.prioridad.nombre if t.prioridad else "",
        t.equipo.codigo if t.equipo else "", _seguro_(t.equipo.nombre if t.equipo else ""),
        t.equipo.area.nombre if t.equipo else "", _seguro_(nombre(t.solicitante)),
        _seguro_(nombre(responsable_actual(t))), _hora(t.fecha_creacion),
        _hora(t.fecha_actualizacion), _hora(fecha_de("Resuelto")), _hora(fecha_de("Cerrado")),
        _horas(tiempos["atencion"]), _horas(tiempos["espera"]),
        _horas(tiempos["fuera_servicio"]), r.tipo_resolucion if r else "",
        f"{r.costo_total:.2f}" if r and r.costo_total is not None else "",
        t.reincidencia_de.folio if t.reincidencia_de else "",
    ]


def _preparar_exportacion(formato):
    """Tickets autorizados con los filtros del panel; deja registrada la exportación."""
    usuario = usuario_actual()
    filtros = leer_filtros(request.args)
    if filtros["desde"] and filtros["hasta"] and filtros["desde"] > filtros["hasta"]:
        filtros["desde"] = filtros["hasta"] = None
    tickets = tickets_del_panel(usuario, filtros)
    db.session.add(RegistroExportacion(
        id_usuario=usuario.id_usuario, formato=formato, filas=len(tickets),
        filtros=_filtros_en_url({k: v for k, v in filtros.items() if k != "situacion"})))
    db.session.commit()
    return tickets, est.ahora()


@bp.route("/exportar.csv")
@login_required
@permiso_requerido(PERMISO_EXPORTAR)
def exportar():
    """CSV con los mismos tickets (y filtros) del panel; cada exportación queda registrada."""
    tickets, ahora = _preparar_exportacion("CSV")
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\r\n")
    escritor.writerow(COLUMNAS)
    for t in tickets:
        escritor.writerow(_fila(t, ahora))

    nombre = f"tickets_{_local(ahora).strftime('%Y%m%d_%H%M')}.csv"
    return Response(
        "\ufeff" + salida.getvalue(),  # BOM: Excel abre bien las tildes
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                 "Cache-Control": "no-store"})


_FECHAS = (11, 12, 13, 14)       # columnas de fecha en COLUMNAS
_NUMEROS = (15, 16, 17, 19)      # horas y costo


@bp.route("/exportar.xlsx")
@login_required
@permiso_requerido(PERMISO_EXPORTAR)
def exportar_excel():
    """Mismo contenido que el CSV, en un libro de Excel con formato (encabezado, anchos, filtros)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    tickets, ahora = _preparar_exportacion("XLSX")
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Tickets"
    hoja.append([c.replace("_", " ").capitalize() for c in COLUMNAS])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="127C72")
        celda.alignment = Alignment(vertical="center", wrap_text=True)

    for t in tickets:
        fila = _fila(t, ahora, seguro=False)
        for i in _FECHAS:
            fila[i] = datetime.strptime(fila[i], "%Y-%m-%d %H:%M:%S") if fila[i] else None
        for i in _NUMEROS:
            fila[i] = float(fila[i]) if fila[i] != "" else None
        hoja.append(fila)
        for celda in hoja[hoja.max_row]:      # el texto nunca se interpreta como fórmula
            if isinstance(celda.value, str):
                celda.data_type = "s"
        for i in _FECHAS:
            hoja.cell(row=hoja.max_row, column=i + 1).number_format = "yyyy-mm-dd hh:mm"
        hoja.cell(row=hoja.max_row, column=_NUMEROS[-1] + 1).number_format = "#,##0.00"

    anchos = {"titulo": 38, "equipo": 24, "area": 18, "solicitante": 20, "responsable": 20}
    for i, nombre_col in enumerate(COLUMNAS, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = anchos.get(
            nombre_col, 18 if i - 1 in _FECHAS else 14)
    hoja.freeze_panes = "C2"
    hoja.auto_filter.ref = hoja.dimensions
    hoja.row_dimensions[1].height = 32

    salida = io.BytesIO()
    libro.save(salida)
    nombre = f"tickets_{_local(ahora).strftime('%Y%m%d_%H%M')}.xlsx"
    return Response(
        salida.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                 "Cache-Control": "no-store"})
