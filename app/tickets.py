import os
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, session, url_for)
from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.utils import secure_filename
from . import db
from .auth import login_required
from .paginacion import paginar
from .models import (Equipo, Prioridad, Rol, Ticket, TicketAsignacion,
                     TicketEvidencia, TicketParticipante, TipoSolicitud, Usuario)

bp = Blueprint("tickets", __name__, url_prefix="/tickets")
ESTADOS = ("Abierto", "En progreso", "Resuelto", "Cerrado")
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
        "pendientes": sum(t.estado == "Abierto" for t in todos),
        "en_proceso": sum(t.estado == "En progreso" for t in todos),
        "urgentes": sum(bool(t.prioridad) and t.prioridad.nivel >= 3 and t.estado not in ("Resuelto", "Cerrado")
                        for t in todos),
    }
    puede_crear = usuario.rol.nombre in ("Solicitante", "Administrador")
    return render_template("tickets.html", tickets=pagina_tickets, usuario=usuario,
                           puede_crear=puede_crear, filtros=filtros,
                           filtrando=filtrando, total_visibles=len(todos),
                           total_filtrados=len(tickets), resumen=resumen,
                           paginacion=paginacion,
                           opciones=opciones_filtro(todos),
                           prioridades=prioridades_activas(), estados=ESTADOS)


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
        db.session.add(TicketAsignacion(
            id_ticket=ticket.id_ticket,
            responsable_anterior_id=None,
            responsable_nuevo_id=responsable.id_usuario,
            realizado_por_id=usuario.id_usuario,
            motivo=None,
        ))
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
    puede_clasificar = usuario.rol.nombre in ("Administrador", "Responsable")
    return render_template("ticket_detalle.html", ticket=ticket, puede_gestionar=puede_gestionar,
                           puede_clasificar=puede_clasificar, responsables=responsables_activos(),
                           categorias=CATEGORIAS, tipos_solicitud=tipos_activos(),
                           responsable_actual=responsable_actual(ticket),
                           estados=ESTADOS, usuario=usuario)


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
        db.session.add(TicketAsignacion(
            id_ticket=ticket.id_ticket,
            responsable_anterior_id=actual.id_usuario if actual else None,
            responsable_nuevo_id=responsable.id_usuario,
            realizado_por_id=usuario.id_usuario,
            motivo=motivo if actual else None,
        ))
    ticket.responsable = responsable  # id_responsable siempre refleja a la participación

    db.session.commit()
    flash("Clasificación y asignación actualizadas.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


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


@bp.route("/<int:id_ticket>/estado", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def actualizar_estado(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    estado = request.form.get("estado")
    if estado not in ESTADOS:
        abort(400)
    ticket.estado = estado
    db.session.commit()
    flash("Estado actualizado.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
