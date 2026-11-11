from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from . import db
from .auth import login_required
from .models import Rol, Ticket, TicketParticipante, Usuario

bp = Blueprint("tickets", __name__, url_prefix="/tickets")
ESTADOS = ("Abierto", "En progreso", "Resuelto", "Cerrado")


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
    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        try:
            responsable_id = int(request.form.get("responsable_id", ""))
        except ValueError:
            responsable_id = None
        responsable = db.session.get(Usuario, responsable_id) if responsable_id else None
        if not titulo or len(titulo) > 150 or not responsable or not responsable.estado or responsable.rol.nombre != "Responsable":
            flash("Ingresa un título válido y selecciona un responsable activo.")
            return render_template("ticket_nuevo.html", responsables=responsables, usuario=usuario), 400
        ticket = Ticket(titulo=titulo, descripcion=descripcion, creador=usuario)
        db.session.add(ticket)
        db.session.flush()
        db.session.add_all([
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=usuario.id_usuario,
                               tipo_participacion="Solicitante"),
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=responsable.id_usuario,
                               tipo_participacion="Responsable"),
        ])
        db.session.commit()
        return redirect(url_for("tickets.detalle", id_ticket=ticket.id_ticket))
    return render_template("ticket_nuevo.html", responsables=responsables, usuario=usuario)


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
    return render_template("ticket_detalle.html", ticket=ticket, puede_gestionar=puede_gestionar,
                           estados=ESTADOS, usuario=usuario)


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
