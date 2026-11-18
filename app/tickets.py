import os
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, session, url_for)
from sqlalchemy import and_
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.utils import secure_filename
from . import db, estados as est
from .auth import login_required
from .paginacion import paginar
from .models import (Equipo, Prioridad, Rol, Ticket, TicketEvidencia,
                     TicketParticipante, TicketPeriodoFueraServicio, TipoSolicitud, Usuario)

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

        evidencia = request.files.get("evidencia")
        contenido = None
        nombre_original = None
        tipo_mime = None
        if evidencia and evidencia.filename:
            nombre_original = secure_filename(evidencia.filename)
            extension = Path(nombre_original).suffix.lower()
            tipo = TIPOS_EVIDENCIA.get(extension)
            if not tipo:
                errores.append("La evidencia debe ser una imagen JPG/PNG o un PDF.")
            else:
                contenido = evidencia.stream.read(MAX_EVIDENCIA + 1)
                tipo_mime, validar_firma = tipo
                if len(nombre_original) > 255:
                    errores.append("El nombre de la evidencia no puede superar 255 caracteres.")
                elif len(contenido) > MAX_EVIDENCIA:
                    errores.append("La evidencia no puede superar 10 MB.")
                elif not validar_firma(contenido):
                    errores.append("El contenido del archivo no coincide con su formato.")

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
            nombre_guardado = f"{uuid4().hex}{Path(nombre_original).suffix.lower()}"
            ruta_evidencia = Path(current_app.config["TICKET_UPLOAD_FOLDER"]) / nombre_guardado
            ruta_evidencia.parent.mkdir(parents=True, exist_ok=True)
            ruta_evidencia.write_bytes(contenido)
            db.session.add(TicketEvidencia(
                ticket=ticket,
                id_usuario=usuario.id_usuario,
                nombre_archivo=nombre_original,
                ruta_archivo=nombre_guardado,
                tipo_mime=tipo_mime,
                tamano_bytes=len(contenido),
            ))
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
    puede_gestionar = usuario.rol.nombre == "Administrador" or (
        participante and participante.tipo_participacion == "Responsable"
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
        transiciones=[(e, est.etiqueta(e)) for e in est.transiciones_disponibles(ticket)],
        tiempos=est.calcular_tiempos(ticket.historial, ticket.periodos_fuera_servicio,
                                     ticket.estado),
        periodo_abierto=periodo_abierto, usuario=usuario)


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
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    periodo = next((p for p in ticket.periodos_fuera_servicio if p.fecha_fin is None), None)
    if periodo is None:
        flash("No existe un periodo fuera de servicio abierto.")
    else:
        periodo.fecha_fin = est.ahora()
        if _confirmar():
            flash("Periodo fuera de servicio finalizado.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
