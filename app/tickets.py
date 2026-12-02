import os
from decimal import Decimal, InvalidOperation
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, session, url_for)
from sqlalchemy import and_
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.utils import secure_filename
from . import db, estados as est, historial as hist
from .auth import login_required
from .paginacion import paginar
from .models import (Equipo, Prioridad, Rol, Ticket, TicketComentario, TicketEvidencia,
                     TicketParticipante, TicketPeriodoFueraServicio, TicketResolucion,
                     TipoSolicitud, Usuario)

bp = Blueprint("tickets", __name__, url_prefix="/tickets")
ESTADOS = tuple(est.ESTADOS)  # Registrado, Asignado, En_atencion, ... (HU-08)
OPCIONES_ESTADO = tuple(est.ESTADOS.items())  # (valor guardado, etiqueta mostrada)
CATEGORIAS = ("Correctiva", "Preventiva", "Mejora")
MAX_EVIDENCIA = 10 * 1024 * 1024
TIPOS_EVIDENCIA = {
    ".jpg": ("image/jpeg", lambda contenido: contenido.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda contenido: contenido.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda contenido: contenido.startswith(b"\x89PNG\r\n\x1a\n")),
    ".pdf": ("application/pdf", lambda contenido: contenido.startswith(b"%PDF-")),
}


def usuario_actual():
    usuario = db.session.get(Usuario, session.get("id_usuario"))
    if not usuario or not usuario.estado:
        session.clear()
        abort(401)
    return usuario


def roles_requeridos(*nombres):
    """Comprueba el rol en servidor; nunca confía en el rol enviado por el cliente."""
    def decorar(vista):
        @wraps(vista)
        @login_required
        def protegida(*args, **kwargs):
            if usuario_actual().rol.nombre not in nombres:
                abort(403)
            return vista(*args, **kwargs)
        return protegida
    return decorar


def ticket_autorizado(id_ticket, acciones):
    ticket = db.session.get(Ticket, id_ticket)
    if ticket is None:
        abort(404)
    usuario = usuario_actual()
    if usuario.rol.nombre == "Administrador":
        return ticket
    participacion = TicketParticipante.query.filter_by(
        id_ticket=id_ticket, id_usuario=usuario.id_usuario
    ).first()
    if not participacion:
        abort(404)  # oculta la existencia de tickets ajenos
    if participacion.tipo_participacion not in acciones:
        abort(403)
    return ticket


# --- Catálogos ---------------------------------------------------------------------

def prioridades_activas():
    return Prioridad.query.filter_by(estado=True).order_by(Prioridad.nivel).all()


def tipos_activos():
    return TipoSolicitud.query.filter_by(estado=True).order_by(TipoSolicitud.nombre).all()


def responsables_activos():
    return Usuario.query.join(Rol).filter(
        Rol.nombre == "Responsable", Usuario.estado.is_(True)
    ).order_by(Usuario.apellido, Usuario.nombre).all()


def _tiene_permiso(usuario, nombre):
    return (usuario.rol.nombre == "Administrador"
            or any(permiso.nombre == nombre for permiso in usuario.rol.permisos))


def usuarios_activos():
    return Usuario.query.filter(Usuario.estado.is_(True)).order_by(
        Usuario.apellido, Usuario.nombre).all()


def equipos_activos():
    return (Equipo.query.options(joinedload(Equipo.area))
            .filter(Equipo.estado.is_(True)).order_by(Equipo.codigo).all())


# --- HU-06: consulta y filtrado -----------------------------------------------------

def tickets_visibles(usuario, filtros=None):
    """Tickets que el usuario puede ver.

    La autorización se aplica primero (administrador: todos; los demás: solo
    donde participan). Los filtros solo reducen ese conjunto y se combinan con AND.
    """
    query = Ticket.query
    if usuario.rol.nombre != "Administrador":
        query = query.filter(Ticket.participantes.any(
            TicketParticipante.id_usuario == usuario.id_usuario
        ))
    filtros = filtros or {}
    if filtros.get("folio"):
        patron = (filtros["folio"].replace("\\", "\\\\")
                  .replace("%", "\\%").replace("_", "\\_"))
        query = query.filter(Ticket.folio.ilike(f"%{patron}%", escape="\\"))
    if filtros.get("equipo_id"):
        query = query.filter(Ticket.id_equipo == filtros["equipo_id"])
    if filtros.get("area_id"):
        query = query.filter(Ticket.equipo.has(Equipo.id_area == filtros["area_id"]))
    for clave, tipo in (("solicitante_id", "Solicitante"),
                        ("responsable_id", "Responsable")):
        if filtros.get(clave):
            query = query.filter(Ticket.participantes.any(and_(
                TicketParticipante.tipo_participacion == tipo,
                TicketParticipante.id_usuario == filtros[clave],
            )))
    if filtros.get("prioridad_id"):
        query = query.filter(Ticket.id_prioridad == filtros["prioridad_id"])
    if filtros.get("estado"):
        query = query.filter(Ticket.estado == filtros["estado"])
    return (query
            .options(selectinload(Ticket.participantes).selectinload(TicketParticipante.usuario),
                     joinedload(Ticket.equipo).joinedload(Equipo.area),
                     joinedload(Ticket.prioridad))
            .order_by(Ticket.id_ticket.desc())
            .all())


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def leer_filtros(args):
    """Normaliza los filtros de la URL; los valores no válidos se ignoran."""
    estado = args.get("estado", "")
    return {
        "folio": args.get("folio", "").strip()[:20],
        "equipo_id": _entero(args.get("equipo_id")),
        "area_id": _entero(args.get("area_id")),
        "solicitante_id": _entero(args.get("solicitante_id")),
        "responsable_id": _entero(args.get("responsable_id")),
        "prioridad_id": _entero(args.get("prioridad_id")),
        "estado": estado if estado in ESTADOS else "",
    }


def opciones_filtro(tickets):
    """Opciones de los desplegables, tomadas solo de los tickets que el usuario puede ver."""
    equipos, areas, solicitantes, responsables = {}, {}, {}, {}
    for t in tickets:
        if t.equipo:
            equipos[t.equipo.id_equipo] = t.equipo
            areas[t.equipo.area.id_area] = t.equipo.area
        for p in t.participantes:
            destino = solicitantes if p.tipo_participacion == "Solicitante" else responsables
            destino[p.id_usuario] = p.usuario
    por_nombre = lambda u: (u.apellido, u.nombre)  # noqa: E731
    return {
        "equipos": sorted(equipos.values(), key=lambda e: e.codigo),
        "areas": sorted(areas.values(), key=lambda a: a.nombre),
        "solicitantes": sorted(solicitantes.values(), key=por_nombre),
        "responsables": sorted(responsables.values(), key=por_nombre),
    }


def responsable_actual(ticket):
    participacion = next(
        (p for p in ticket.participantes
         if p.tipo_participacion == "Responsable"),
        None,
    )
    return participacion.usuario if participacion else None


@bp.route("/")
@login_required
def lista():
    usuario = usuario_actual()
    filtros = leer_filtros(request.args)
    todos = tickets_visibles(usuario)
    filtrando = any(filtros.values())
    tickets = tickets_visibles(usuario, filtros) if filtrando else todos
    pagina_tickets, paginacion = paginar(tickets, "tickets.lista", por_pagina=15)
    resumen = {
        "total": len(todos),
        "pendientes": sum(t.estado in ("Registrado", "Asignado") for t in todos),
        "en_proceso": sum(t.estado in ("En_atencion", "En_espera") for t in todos),
        "urgentes": sum(bool(t.prioridad) and t.prioridad.nivel >= 3
                        and t.estado not in ("Resuelto", *est.TERMINALES)
                        for t in todos),
    }
    puede_crear = usuario.rol.nombre in ("Solicitante", "Administrador")
    return render_template("tickets.html", tickets=pagina_tickets, usuario=usuario,
                           puede_crear=puede_crear, filtros=filtros,
                           filtrando=filtrando, total_visibles=len(todos),
                           total_filtrados=len(tickets), resumen=resumen,
                           paginacion=paginacion,
                           opciones=opciones_filtro(todos),
                           prioridades=prioridades_activas(), estados=OPCIONES_ESTADO)


# --- Evidencias (HU-05 y HU-09) ------------------------------------------------------

def leer_evidencia(archivo):
    """Valida un archivo subido. Devuelve (mensaje de error | None, (contenido, nombre, mime) | None).

    Controla extensión, firma del contenido, tamaño (10 MB) y longitud del nombre."""
    if not archivo or not archivo.filename:
        return None, None
    nombre = secure_filename(archivo.filename)
    extension = Path(nombre).suffix.lower()
    tipo = TIPOS_EVIDENCIA.get(extension)
    if not nombre or not tipo:
        return "La evidencia debe ser una imagen JPG/PNG o un PDF.", None
    contenido = archivo.stream.read(MAX_EVIDENCIA + 1)
    mime, firma_valida = tipo
    if len(nombre) > 255:
        return "El nombre de la evidencia no puede superar 255 caracteres.", None
    if len(contenido) > MAX_EVIDENCIA:
        return "La evidencia no puede superar 10 MB.", None
    if not contenido:
        return "El archivo de evidencia está vacío.", None
    if not firma_valida(contenido):
        return "El contenido del archivo no coincide con su formato.", None
    return None, (contenido, nombre, mime)


def guardar_evidencia(ticket, usuario, contenido, nombre_original, tipo_mime, comentario=None,
                      resolucion=None):
    """Guarda el archivo fuera de static/ con nombre aleatorio y agrega su registro.

    Devuelve la ruta en disco para poder borrarla si la transacción falla."""
    nombre_guardado = f"{uuid4().hex}{Path(nombre_original).suffix.lower()}"
    ruta = Path(current_app.config["TICKET_UPLOAD_FOLDER"]) / nombre_guardado
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    db.session.add(TicketEvidencia(
        ticket=ticket, comentario=comentario, resolucion=resolucion,
        id_usuario=usuario.id_usuario,
        nombre_archivo=nombre_original, ruta_archivo=nombre_guardado,
        tipo_mime=tipo_mime, tamano_bytes=len(contenido), fecha_subida=est.ahora(),
    ))
    return ruta


# --- HU-05: registro de tickets -----------------------------------------------------

@bp.route("/nuevo", methods=["GET", "POST"])
@roles_requeridos("Solicitante", "Administrador")
def nuevo():
    usuario = usuario_actual()

    def formulario(codigo=200):
        return render_template("ticket_nuevo.html", responsables=responsables_activos(),
                               equipos=equipos_activos(), prioridades=prioridades_activas(),
                               personas=usuarios_activos(), usuario=usuario), codigo

    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        detectado = db.session.get(Usuario, _entero(request.form.get("detectado_por_id")) or 0)
        prioridad = db.session.get(Prioridad, _entero(request.form.get("prioridad_id")) or 0)
        responsable = db.session.get(Usuario, _entero(request.form.get("responsable_id")) or 0)
        equipo = db.session.get(Equipo, _entero(request.form.get("equipo_id")) or 0)
        errores = []
        if not titulo or len(titulo) > 150:
            errores.append("Ingresa un título de hasta 150 caracteres.")
        if not descripcion:
            errores.append("Describe la falla o necesidad reportada.")
        elif len(descripcion) > 5000:
            errores.append("La situación reportada no puede superar 5000 caracteres.")
        if not detectado or not detectado.estado:
            errores.append("Indica quién detectó el problema (un usuario activo).")
        if not prioridad or not prioridad.estado:
            errores.append("Selecciona una prioridad válida.")
        if not equipo or not equipo.estado:
            errores.append("Selecciona un equipo activo.")
        if not responsable or not responsable.estado or responsable.rol.nombre != "Responsable":
            errores.append("Selecciona un responsable activo.")

        error_archivo, archivo = leer_evidencia(request.files.get("evidencia"))
        if error_archivo:
            errores.append(error_archivo)
        contenido, nombre_original, tipo_mime = archivo or (None, None, None)

        if errores:
            for mensaje in errores:
                flash(mensaje)
            return formulario(400)

        est.contexto_bd(usuario)  # los triggers del Sprint 3 leen quién actúa
        ticket = Ticket(titulo=titulo, descripcion=descripcion,
                        detectado_por=detectado, prioridad=prioridad, equipo=equipo,
                        creador=usuario, solicitante=usuario, responsable=responsable)
        db.session.add(ticket)
        db.session.flush()
        db.session.add_all([
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=usuario.id_usuario,
                               tipo_participacion="Solicitante"),
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=responsable.id_usuario,
                               tipo_participacion="Responsable"),
        ])
        est.registrar_estado_inicial(ticket, usuario)
        est.registrar_asignacion(ticket, responsable, None, usuario, None)
        # Un ticket nuevo ya trae responsable: pasa de Registrado a Asignado.
        est.cambiar_estado(ticket, "Asignado", usuario, "Responsable asignado al registrar")
        ruta_evidencia = None
        if contenido is not None:
            ruta_evidencia = guardar_evidencia(ticket, usuario, contenido,
                                               nombre_original, tipo_mime)
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            if ruta_evidencia:
                os.remove(ruta_evidencia)
            raise
        return redirect(url_for("tickets.detalle", id_ticket=ticket.id_ticket))
    return formulario()


@bp.route("/<int:id_ticket>")
@login_required
def detalle(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    usuario = usuario_actual()
    participante = TicketParticipante.query.filter_by(
        id_ticket=id_ticket, id_usuario=usuario.id_usuario
    ).first()
    puede_gestionar = (usuario.rol.nombre == "Administrador" or (
        participante and participante.tipo_participacion == "Responsable"
    )) and ticket.estado not in (*est.TERMINALES, "Resuelto")
    puede_resolver = (
        ticket.estado in ("En_atencion", "En_espera")
        and ticket.resolucion is None
        and _tiene_permiso(usuario, "resolver_tickets")
        and (usuario.rol.nombre == "Administrador"
             or (usuario.rol.nombre == "Responsable"
                 and ticket.id_responsable == usuario.id_usuario))
    )
    puede_cerrar = (
        ticket.estado == "Resuelto"
        and _tiene_permiso(usuario, "confirmar_cierre_tickets")
        and (usuario.rol.nombre == "Administrador"
             or (usuario.rol.nombre == "Solicitante"
                 and usuario.id_usuario in (ticket.id_solicitante, ticket.creado_por)))
    )
    puede_crear_reincidencia = (
        ticket.estado == "Cerrado"
        and usuario.rol.nombre in ("Administrador", "Solicitante", "Responsable")
        and _tiene_permiso(usuario, "crear_atencion_relacionada")
    )
    puede_clasificar = (usuario.rol.nombre in ("Administrador", "Responsable")
                        and ticket.estado not in est.TERMINALES)
    periodo_abierto = next((p for p in ticket.periodos_fuera_servicio
                            if p.fecha_fin is None), None)
    return render_template(
        "ticket_detalle.html", ticket=ticket, puede_gestionar=puede_gestionar,
        puede_clasificar=puede_clasificar, responsables=responsables_activos(),
        categorias=CATEGORIAS, tipos_solicitud=tipos_activos(),
        responsable_actual=responsable_actual(ticket),
        transiciones=[(e, est.etiqueta(e)) for e in est.transiciones_disponibles(ticket)
                      if e not in ("Resuelto", "Cerrado")],
        tiempos=est.calcular_tiempos(ticket.historial, ticket.periodos_fuera_servicio,
                                     ticket.estado),
        periodo_abierto=periodo_abierto, usuario=usuario, seguimiento=seguimiento(ticket),
        puede_resolver=puede_resolver, puede_cerrar=puede_cerrar,
        puede_crear_reincidencia=puede_crear_reincidencia,
        puede_ver_historial=hist.puede_consultar(usuario))


# --- HU-11: historial cronológico -----------------------------------------------------

@bp.route("/<int:id_ticket>/historial")
@login_required
def historial(id_ticket):
    """Historial completo del ticket (solo lectura: no hay rutas para editarlo ni borrarlo).

    Un ticket ajeno responde 404 (no se revela que existe); un rol sin el permiso
    `consultar_historial_tickets` recibe 403. En PostgreSQL la función
    `fn_historial_ticket` vuelve a comprobar ambas cosas."""
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    usuario = usuario_actual()
    if not hist.puede_consultar(usuario):
        abort(403)
    try:
        eventos = hist.historial(ticket, usuario)
    except DBAPIError:
        db.session.rollback()
        abort(403)  # la base negó la consulta
    tipo = request.args.get("tipo", "")
    tipos_presentes = [t for t in hist.TIPOS_EVENTO if any(e.tipo == t for e in eventos)]
    visibles = [e for e in eventos if e.tipo == tipo] if tipo in tipos_presentes else eventos
    return render_template("ticket_historial.html", ticket=ticket, usuario=usuario,
                           eventos=visibles, total=len(eventos), tipos=tipos_presentes,
                           tipo=tipo if tipo in tipos_presentes else "")


# --- HU-09: comentarios, evidencias y seguimiento -----------------------------------

MAX_COMENTARIO = 2000


def seguimiento(ticket):
    """Línea de tiempo cronológica (de la más antigua a la más reciente) del ticket:
    comentarios con sus archivos, evidencias sueltas, estados, asignaciones y fuera de servicio."""
    eventos = []
    for c in ticket.comentarios:
        eventos.append({"fecha": c.fecha_creacion, "orden": 0, "tipo": "Comentario",
                        "usuario": c.usuario, "detalle": c.comentario,
                        "evidencias": c.evidencias})
    for e in ticket.evidencias:
        if e.id_comentario is None:
            eventos.append({"fecha": e.fecha_subida, "orden": 1, "tipo": "Evidencia",
                            "usuario": e.usuario, "detalle": None, "evidencias": [e]})
    for h in ticket.historial:
        texto = f"{est.etiqueta(h.estado_anterior) if h.estado_anterior else '—'} → {est.etiqueta(h.estado_nuevo)}"
        eventos.append({"fecha": h.fecha_cambio, "orden": 2, "tipo": "Estado",
                        "usuario": h.usuario, "detalle": texto + (f" · {h.motivo}" if h.motivo else ""),
                        "evidencias": []})
    for a in ticket.asignaciones:
        nuevo = f"{a.responsable_nuevo.nombre} {a.responsable_nuevo.apellido}"
        eventos.append({"fecha": a.fecha_creacion, "orden": 3, "tipo": "Asignación",
                        "usuario": a.realizado_por,
                        "detalle": f"Responsable: {nuevo}" + (f" · {a.motivo}" if a.motivo else ""),
                        "evidencias": []})
    for p in ticket.periodos_fuera_servicio:
        eventos.append({"fecha": p.fecha_inicio, "orden": 4, "tipo": "Fuera de servicio",
                        "usuario": p.usuario, "detalle": f"Inicio · {p.motivo}", "evidencias": []})
        if p.fecha_fin:
            eventos.append({"fecha": p.fecha_fin, "orden": 5, "tipo": "Fuera de servicio",
                            "usuario": None, "detalle": "Equipo de nuevo en servicio",
                            "evidencias": []})
    return sorted(eventos, key=lambda e: (e["fecha"], e["orden"]))


@bp.route("/<int:id_ticket>/comentarios", methods=["POST"])
@login_required
def agregar_comentario(id_ticket):
    # Solicitante, responsable o administrador; un ticket ajeno responde 404.
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    usuario = usuario_actual()
    if ticket.estado in est.TERMINALES:
        flash("El ticket está cerrado o en un estado final; no admite comentarios.")
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket) + "#seguimiento")
    texto = request.form.get("comentario", "").strip()
    error = None
    if not texto:
        error = "Escribe el comentario antes de guardarlo."
    elif len(texto) > MAX_COMENTARIO:
        error = f"El comentario no puede superar {MAX_COMENTARIO} caracteres."
    error_archivo, archivo = leer_evidencia(request.files.get("evidencia"))
    error = error or error_archivo
    if error:
        flash(error)
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket) + "#seguimiento")

    comentario = TicketComentario(ticket=ticket, id_usuario=usuario.id_usuario,
                                  comentario=texto, fecha_creacion=est.ahora())
    db.session.add(comentario)
    db.session.flush()
    ruta = None
    if archivo:
        ruta = guardar_evidencia(ticket, usuario, *archivo, comentario=comentario)
    try:
        db.session.commit()
    except SQLAlchemyError as error_bd:
        db.session.rollback()
        if ruta:
            os.remove(ruta)
        flash(est.mensaje_bd(error_bd))
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket) + "#seguimiento")
    flash("Comentario registrado.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket) + "#seguimiento")


# --- HU-07: clasificación y asignación ---------------------------------------------

@bp.route("/<int:id_ticket>/clasificacion", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def clasificar_y_asignar(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    usuario = usuario_actual()
    categoria = request.form.get("categoria", "").strip()
    tipo = db.session.get(TipoSolicitud, _entero(request.form.get("tipo_id")) or 0)
    motivo = request.form.get("motivo", "").strip()
    responsable_id = _entero(request.form.get("responsable_id"))

    responsable = db.session.get(Usuario, responsable_id) if responsable_id else None
    actual = responsable_actual(ticket)
    errores = []
    if ticket.estado in est.TERMINALES:
        errores.append("Un ticket cerrado, cancelado o duplicado ya no se puede reasignar.")
    if categoria not in CATEGORIAS:
        errores.append("Selecciona una categoría válida.")
    if not tipo or not tipo.estado:
        errores.append("Selecciona un tipo de solicitud válido.")
    if (not responsable or not responsable.estado
            or responsable.rol.nombre != "Responsable"):
        errores.append("Selecciona un responsable activo.")
    if actual and responsable and actual.id_usuario != responsable.id_usuario:
        if not motivo:
            errores.append("Indica el motivo de la reasignación.")
        elif len(motivo) > 500:
            errores.append("El motivo no puede superar 500 caracteres.")

    if errores:
        for mensaje in errores:
            flash(mensaje)
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))

    est.contexto_bd(usuario, motivo_asignacion=motivo)
    ticket.categoria = categoria
    ticket.tipo = tipo

    if not actual or actual.id_usuario != responsable.id_usuario:
        if actual:
            participacion = TicketParticipante.query.filter_by(
                id_ticket=ticket.id_ticket,
                id_usuario=actual.id_usuario,
                tipo_participacion="Responsable",
            ).first()
            if participacion:
                db.session.delete(participacion)

        nueva_participacion = TicketParticipante.query.filter_by(
            id_ticket=ticket.id_ticket,
            id_usuario=responsable.id_usuario,
        ).first()
        if nueva_participacion:
            nueva_participacion.tipo_participacion = "Responsable"
        else:
            db.session.add(TicketParticipante(
                id_ticket=ticket.id_ticket,
                id_usuario=responsable.id_usuario,
                tipo_participacion="Responsable",
            ))
        est.registrar_asignacion(ticket, responsable, actual, usuario,
                                 motivo if actual else None)
    ticket.responsable = responsable  # id_responsable siempre refleja a la participación
    db.session.flush()
    if ticket.estado == "Registrado":  # ya tiene responsable: queda Asignado
        est.cambiar_estado(ticket, "Asignado", usuario, "Responsable asignado")

    if not _confirmar():
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    flash("Clasificación y asignación actualizadas.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


def _confirmar():
    """Commit con el mensaje de un RAISE de los triggers si la base rechaza el cambio."""
    try:
        db.session.commit()
        return True
    except DBAPIError as error:
        db.session.rollback()
        flash(est.mensaje_bd(error))
        return False


def _leer_costo(valor, etiqueta):
    valor = (valor or "").strip()
    if not valor:
        return Decimal("0.00"), None
    try:
        costo = Decimal(valor)
    except InvalidOperation:
        return None, f"El costo de {etiqueta} debe ser un número válido."
    if not costo.is_finite() or costo < 0:
        return None, f"El costo de {etiqueta} debe ser un número no negativo."
    if costo > Decimal("9999999999.99") or costo.as_tuple().exponent < -2:
        return None, f"El costo de {etiqueta} admite hasta dos decimales."
    return costo, None


@bp.route("/<int:id_ticket>/resolver", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def resolver(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    usuario = usuario_actual()
    if not _tiene_permiso(usuario, "resolver_tickets"):
        abort(403)
    tipo = request.form.get("tipo_resolucion", "").strip()
    diagnostico = request.form.get("diagnostico", "").strip()
    solucion = request.form.get("solucion", "").strip()
    actividades = request.form.get("actividades_realizadas", "").strip()
    pruebas = request.form.get("pruebas_realizadas", "").strip()
    acciones = request.form.get("acciones_intentadas", "").strip()
    justificacion = request.form.get("justificacion", "").strip()
    costo_mano, error_mano = _leer_costo(request.form.get("costo_mano_obra"),
                                         "mano de obra")
    costo_repuestos, error_repuestos = _leer_costo(request.form.get("costo_repuestos"),
                                                   "repuestos")

    errores = []
    if ticket.estado not in ("En_atencion", "En_espera"):
        errores.append("Solo se puede resolver un ticket en atención o en espera.")
    if ticket.resolucion:
        errores.append("Este ticket ya tiene una resolución registrada.")
    if usuario.rol.nombre != "Administrador" and ticket.id_responsable != usuario.id_usuario:
        errores.append("Solo el responsable asignado puede resolver este ticket.")
    if tipo not in ("Con_solucion", "Sin_solucion"):
        errores.append("Selecciona si la resolución fue con o sin solución.")
    if not diagnostico:
        errores.append("Describe el diagnóstico.")
    if tipo == "Con_solucion" and not solucion:
        errores.append("Describe la solución aplicada.")
    if tipo == "Sin_solucion":
        if not acciones:
            errores.append("Describe las acciones que se intentaron.")
        if not justificacion:
            errores.append("Justifica por qué no fue posible solucionar el problema.")
    if error_mano:
        errores.append(error_mano)
    if error_repuestos:
        errores.append(error_repuestos)
    if (costo_mano is not None and costo_repuestos is not None
            and costo_mano + costo_repuestos > Decimal("9999999999.99")):
        errores.append("El costo total no puede superar 9,999,999,999.99.")
    error_archivo, archivo = leer_evidencia(request.files.get("evidencia"))
    if error_archivo:
        errores.append(error_archivo)
    if errores:
        for mensaje in errores:
            flash(mensaje)
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))

    resolucion = TicketResolucion(
        ticket=ticket, usuario=usuario, tipo_resolucion=tipo,
        diagnostico=diagnostico, solucion=solucion or None,
        actividades_realizadas=actividades or None, pruebas_realizadas=pruebas or None,
        acciones_intentadas=acciones or None, justificacion=justificacion or None,
        costo_mano_obra=costo_mano, costo_repuestos=costo_repuestos,
        fecha_resolucion=est.ahora(),
    )
    est.contexto_bd(usuario)
    ruta_evidencia = None
    try:
        db.session.add(resolucion)
        db.session.flush()
        est.cambiar_estado(ticket, "Resuelto", usuario, "Resolución registrada")
        if archivo:
            contenido, nombre, tipo_mime = archivo
            ruta_evidencia = guardar_evidencia(
                ticket, usuario, contenido, nombre, tipo_mime, resolucion=resolucion)
        db.session.commit()
    except (est.ErrorEstado, SQLAlchemyError) as error:
        db.session.rollback()
        if ruta_evidencia:
            os.remove(ruta_evidencia)
        flash(str(error) if isinstance(error, est.ErrorEstado) else est.mensaje_bd(error))
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    flash("Resolución registrada; el ticket quedó pendiente de confirmación de cierre.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


@bp.route("/<int:id_ticket>/cerrar", methods=["POST"])
@roles_requeridos("Solicitante", "Administrador")
def cerrar(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    usuario = usuario_actual()
    if not _tiene_permiso(usuario, "confirmar_cierre_tickets"):
        abort(403)
    if (ticket.estado != "Resuelto" or ticket.resolucion is None
            or (usuario.rol.nombre != "Administrador"
                and usuario.id_usuario not in (ticket.id_solicitante, ticket.creado_por))):
        abort(403)
    if request.form.get("confirmar") != "1":
        flash("Confirma explícitamente el cierre del ticket.")
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    try:
        est.cambiar_estado(ticket, "Cerrado", usuario, "Cierre confirmado")
    except est.ErrorEstado as error:
        db.session.rollback()
        flash(str(error))
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    if _confirmar():
        flash("Cierre confirmado. El ticket quedó protegido contra cambios ordinarios.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


@bp.route("/<int:id_ticket>/reincidencia", methods=["GET", "POST"])
@roles_requeridos("Solicitante", "Responsable", "Administrador")
def crear_reincidencia(id_ticket):
    anterior = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    usuario = usuario_actual()
    if not _tiene_permiso(usuario, "crear_atencion_relacionada"):
        abort(403)
    if anterior.estado != "Cerrado":
        flash("Solo se puede crear una atención relacionada a partir de un ticket cerrado.")
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))

    prioridades = prioridades_activas()
    responsables = responsables_activos()
    responsables_form = ([usuario] if usuario.rol.nombre == "Responsable"
                         and usuario.estado else responsables)
    prioridad_inicial = (anterior.id_prioridad if any(
        p.id_prioridad == anterior.id_prioridad for p in prioridades) else None)
    responsable_inicial = (
        usuario.id_usuario if usuario.rol.nombre == "Responsable"
        else (anterior.id_responsable if any(
            r.id_usuario == anterior.id_responsable for r in responsables) else None)
    )

    def formulario(codigo=200):
        return render_template(
            "ticket_reincidencia.html", anterior=anterior, usuario=usuario,
            prioridades=prioridades, responsables=responsables_form,
            prioridad_inicial=prioridad_inicial, responsable_inicial=responsable_inicial,
        ), codigo

    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        prioridad = db.session.get(Prioridad, _entero(request.form.get("prioridad_id")) or 0)
        responsable = db.session.get(
            Usuario, _entero(request.form.get("responsable_id")) or 0)
        errores = []
        if not titulo or len(titulo) > 150:
            errores.append("Ingresa un título de hasta 150 caracteres.")
        if not descripcion or len(descripcion) > 5000:
            errores.append("Describe la situación en hasta 5000 caracteres.")
        if not anterior.equipo or not anterior.equipo.estado:
            errores.append("El equipo del ticket anterior ya no está activo.")
        if not prioridad or not prioridad.estado:
            errores.append("Selecciona una prioridad activa.")
        if (not responsable or not responsable.estado
                or responsable.rol.nombre != "Responsable"):
            errores.append("Selecciona un responsable activo.")
        if (usuario.rol.nombre == "Responsable"
                and responsable and responsable.id_usuario != usuario.id_usuario):
            errores.append("Como responsable, la nueva atención debe asignarse a tu cuenta.")
        if errores:
            for mensaje in errores:
                flash(mensaje)
            return formulario(400)

        solicitante_nuevo = (anterior.solicitante
                             if anterior.solicitante and anterior.solicitante.estado
                             else usuario)
        nueva = Ticket(
            titulo=titulo, descripcion=descripcion, equipo=anterior.equipo,
            creador=usuario, solicitante=solicitante_nuevo, detectado_por=usuario,
            responsable=responsable, prioridad=prioridad,
            tipo=(anterior.tipo if anterior.tipo and anterior.tipo.estado else None),
            categoria=anterior.categoria, reincidencia_de=anterior,
        )
        try:
            est.contexto_bd(usuario)
            db.session.add(nueva)
            db.session.flush()
            db.session.add_all([
                TicketParticipante(id_ticket=nueva.id_ticket,
                                   id_usuario=solicitante_nuevo.id_usuario,
                                   tipo_participacion="Solicitante"),
                TicketParticipante(id_ticket=nueva.id_ticket,
                                   id_usuario=responsable.id_usuario,
                                   tipo_participacion="Responsable"),
            ])
            est.registrar_estado_inicial(nueva, usuario)
            est.registrar_asignacion(nueva, responsable, None, usuario, None)
            est.cambiar_estado(nueva, "Asignado", usuario,
                               "Responsable asignado al registrar")
            db.session.commit()
            flash(f"Nueva atención relacionada creada: {nueva.folio}.")
            return redirect(url_for("tickets.detalle", id_ticket=nueva.id_ticket))
        except (est.ErrorEstado, SQLAlchemyError) as error:
            db.session.rollback()
            flash(str(error) if isinstance(error, est.ErrorEstado) else est.mensaje_bd(error))
            return formulario(400)
    return formulario()


@bp.route("/<int:id_ticket>/evidencias/<int:id_evidencia>")
@login_required
def descargar_evidencia(id_ticket, id_evidencia):
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    evidencia = TicketEvidencia.query.filter_by(
        id_evidencia=id_evidencia, id_ticket=ticket.id_ticket
    ).first_or_404()
    return send_from_directory(
        current_app.config["TICKET_UPLOAD_FOLDER"],
        evidencia.ruta_archivo,
        as_attachment=True,
        download_name=evidencia.nombre_archivo,
        mimetype=evidencia.tipo_mime,
    )


# --- HU-08: estados, historial y fuera de servicio --------------------------------

def _ticket_relacionado(usuario, valor):
    """Ticket que continúa la atención de un duplicado: por folio (TCK-000012) o por id.

    Un responsable solo puede indicar tickets donde participa; si no, se trata como
    inexistente para no revelar tickets ajenos."""
    valor = (valor or "").strip()
    if not valor:
        return None
    ticket = Ticket.query.filter(Ticket.folio.ilike(valor)).first()
    if ticket is None and valor.isdigit():
        ticket = db.session.get(Ticket, int(valor))
    if ticket is None:
        return None
    if usuario.rol.nombre != "Administrador" and not TicketParticipante.query.filter_by(
            id_ticket=ticket.id_ticket, id_usuario=usuario.id_usuario).first():
        return None
    return ticket


@bp.route("/<int:id_ticket>/estado", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def actualizar_estado(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    usuario = usuario_actual()
    destino = request.form.get("estado", "")
    if destino not in est.ESTADOS:
        abort(400)
    if destino in ("Resuelto", "Cerrado"):
        flash("Usa el formulario de resolución o la confirmación de cierre correspondiente.")
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    motivo = request.form.get("motivo", "").strip()
    relacionado = None
    if destino == "Duplicado":
        relacionado = _ticket_relacionado(usuario, request.form.get("ticket_relacionado"))
        if relacionado is None:
            flash("Indica un ticket válido que continuará la atención (folio o id).")
            return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    try:
        est.cambiar_estado(ticket, destino, usuario, motivo, relacionado)
    except est.ErrorEstado as error:
        db.session.rollback()
        flash(str(error))
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    if _confirmar():
        flash(f"Estado actualizado: {est.etiqueta(destino)}.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


@bp.route("/<int:id_ticket>/fuera-servicio/iniciar", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def iniciar_fuera_servicio(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    usuario = usuario_actual()
    motivo = request.form.get("motivo", "").strip()
    error = None
    if ticket.estado != "En_atencion":
        error = "El fuera de servicio se registra durante la atención activa."
    elif any(p.fecha_fin is None for p in ticket.periodos_fuera_servicio):
        error = "El ticket ya tiene un periodo fuera de servicio abierto."
    elif not motivo or len(motivo) > est.MAX_MOTIVO:
        error = f"Indica un motivo de hasta {est.MAX_MOTIVO} caracteres."
    if error:
        flash(error)
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    est.contexto_bd(usuario)
    db.session.add(TicketPeriodoFueraServicio(
        ticket=ticket, id_usuario=usuario.id_usuario, motivo=motivo,
        fecha_inicio=est.ahora()))
    if _confirmar():
        flash("Periodo fuera de servicio iniciado.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


@bp.route("/<int:id_ticket>/fuera-servicio/finalizar", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def finalizar_fuera_servicio(id_ticket):
    ticket =     ticket = ticket_autorizado(id_ticket, ("Responsable",))
    if ticket.estado in est.TERMINALES:
        flash("El ticket está en un estado final y no admite cambios.")
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
    periodo = next((p for p in ticket.periodos_fuera_servicio if p.fecha_fin is None), None)
    if periodo is None:
        flash("No existe un periodo fuera de servicio abierto.")
    else:
        periodo.fecha_fin = est.ahora()
        if _confirmar():
            flash("Periodo fuera de servicio finalizado.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
