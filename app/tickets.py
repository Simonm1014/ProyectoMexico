import os
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, session, url_for)
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.utils import secure_filename
from . import db
from .auth import login_required
from .models import (Equipo, Rol, Ticket, TicketAdjunto, TicketAsignacion,
                     TicketParticipante, Usuario)

bp = Blueprint("tickets", __name__, url_prefix="/tickets")
ESTADOS = ("Abierto", "En progreso", "Resuelto", "Cerrado")
PRIORIDADES = ("Baja", "Media", "Alta", "Urgente")
CATEGORIAS = ("Correctiva", "Preventiva", "Mejora")
TIPOS_SOLICITUD = ("Falla", "Incidente", "Servicio", "Requerimiento")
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


def tickets_visibles(usuario):
    query = Ticket.query
    if usuario.rol.nombre != "Administrador":
        query = query.join(TicketParticipante).filter(
            TicketParticipante.id_usuario == usuario.id_usuario
        )
    return query.order_by(Ticket.id_ticket.desc()).all()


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
    tickets = tickets_visibles(usuario)
    puede_crear = usuario.rol.nombre in ("Solicitante", "Administrador")
    return render_template("tickets.html", tickets=tickets, usuario=usuario,
                           puede_crear=puede_crear)


@bp.route("/nuevo", methods=["GET", "POST"])
@roles_requeridos("Solicitante", "Administrador")
def nuevo():
    usuario = usuario_actual()
    responsables = Usuario.query.join(Rol).filter(
        Rol.nombre == "Responsable", Usuario.estado.is_(True)
    ).order_by(Usuario.apellido, Usuario.nombre).all()
    equipos = Equipo.query.filter_by(activo=True).order_by(Equipo.codigo).all()
    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        detectado_por = request.form.get("detectado_por", "").strip()
        prioridad = request.form.get("prioridad", "")
        try:
            responsable_id = int(request.form.get("responsable_id", ""))
        except ValueError:
            responsable_id = None
        try:
            equipo_id = int(request.form.get("equipo_id", ""))
        except ValueError:
            equipo_id = None
        responsable = db.session.get(Usuario, responsable_id) if responsable_id else None
        equipo = db.session.get(Equipo, equipo_id) if equipo_id else None
        errores = []
        if not titulo or len(titulo) > 150:
            errores.append("Ingresa un título de hasta 150 caracteres.")
        if not descripcion:
            errores.append("Describe la falla o necesidad reportada.")
        elif len(descripcion) > 5000:
            errores.append("La situación reportada no puede superar 5000 caracteres.")
        if not detectado_por or len(detectado_por) > 100:
            errores.append("Indica quién detectó el problema (máximo 100 caracteres).")
        if prioridad not in PRIORIDADES:
            errores.append("Selecciona una prioridad válida.")
        if not equipo or not equipo.activo:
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
            return render_template("ticket_nuevo.html", responsables=responsables,
                                   equipos=equipos, prioridades=PRIORIDADES,
                                   usuario=usuario), 400

        ticket = Ticket(titulo=titulo, descripcion=descripcion,
                        detectado_por=detectado_por, prioridad=prioridad,
                        equipo=equipo, creador=usuario)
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
            nombre_archivo = f"{uuid4().hex}{Path(nombre_original).suffix.lower()}"
            ruta_evidencia = Path(current_app.config["TICKET_UPLOAD_FOLDER"]) / nombre_archivo
            ruta_evidencia.parent.mkdir(parents=True, exist_ok=True)
            ruta_evidencia.write_bytes(contenido)
            db.session.add(TicketAdjunto(
                ticket=ticket,
                nombre_original=nombre_original,
                nombre_archivo=nombre_archivo,
                tipo_mime=tipo_mime,
                tamano=len(contenido),
            ))
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            if ruta_evidencia:
                os.remove(ruta_evidencia)
            raise
        return redirect(url_for("tickets.detalle", id_ticket=ticket.id_ticket))
    return render_template("ticket_nuevo.html", responsables=responsables,
                           equipos=equipos, prioridades=PRIORIDADES, usuario=usuario)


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
    responsables = Usuario.query.join(Rol).filter(
        Rol.nombre == "Responsable", Usuario.estado.is_(True)
    ).order_by(Usuario.apellido, Usuario.nombre).all()
    return render_template("ticket_detalle.html", ticket=ticket, puede_gestionar=puede_gestionar,
                           puede_clasificar=puede_clasificar, responsables=responsables,
                           categorias=CATEGORIAS, tipos_solicitud=TIPOS_SOLICITUD,
                           responsable_actual=responsable_actual(ticket),
                           estados=ESTADOS, usuario=usuario)


@bp.route("/<int:id_ticket>/clasificacion", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def clasificar_y_asignar(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    usuario = usuario_actual()
    categoria = request.form.get("categoria", "").strip()
    tipo_solicitud = request.form.get("tipo_solicitud", "").strip()
    motivo = request.form.get("motivo", "").strip()

    try:
        responsable_id = int(request.form.get("responsable_id", ""))
    except ValueError:
        responsable_id = None

    responsable = db.session.get(Usuario, responsable_id) if responsable_id else None
    actual = responsable_actual(ticket)
    errores = []
    if categoria not in CATEGORIAS:
        errores.append("Selecciona una categoría válida.")
    if tipo_solicitud not in TIPOS_SOLICITUD:
        errores.append("Selecciona un tipo de solicitud válido.")
    if (not responsable or not responsable.estado
            or responsable.rol.nombre != "Responsable"):
        errores.append("Selecciona un responsable activo.")
    if actual and actual.id_usuario != responsable_id:
        if not motivo:
            errores.append("Indica el motivo de la reasignación.")
        elif len(motivo) > 500:
            errores.append("El motivo no puede superar 500 caracteres.")

    if errores:
        for mensaje in errores:
            flash(mensaje)
        return redirect(url_for("tickets.detalle", id_ticket=id_ticket))

    ticket.categoria = categoria
    ticket.tipo_solicitud = tipo_solicitud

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

    db.session.commit()
    flash("Clasificación y asignación actualizadas.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))


@bp.route("/<int:id_ticket>/evidencias/<int:id_adjunto>")
@login_required
def descargar_evidencia(id_ticket, id_adjunto):
    ticket = ticket_autorizado(id_ticket, ("Solicitante", "Responsable"))
    evidencia = TicketAdjunto.query.filter_by(
        id_adjunto=id_adjunto, id_ticket=ticket.id_ticket
    ).first_or_404()
    return send_from_directory(
        current_app.config["TICKET_UPLOAD_FOLDER"],
        evidencia.nombre_archivo,
        as_attachment=True,
        download_name=evidencia.nombre_original,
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
