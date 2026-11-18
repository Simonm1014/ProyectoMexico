"""HU-08 adapter for Proyecto_IngSoft_Sprint1-2-3.sql.

The target PostgreSQL schema stores En_atencion and En_espera and uses
triggers to validate transitions and append the state history. Keep those
triggers enabled; this module supplies their transaction-local context.
"""
from datetime import datetime
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import text

from . import db
from .auth import login_required
from .models import Ticket, TicketHistorialEstado, TicketParticipante, Usuario

bp = Blueprint("hu08_sprint3", __name__, url_prefix="/tickets")

ESTADOS = {
    "Registrado": "Registrado",
    "Asignado": "Asignado",
    "En_atencion": "En atención",
    "En_espera": "En espera",
    "Resuelto": "Resuelto",
    "Cerrado": "Cerrado",
    "Duplicado": "Duplicado",
    "Cancelado": "Cancelado",
}
TRANSICIONES = {
    "Registrado": ("Asignado", "Cancelado", "Duplicado"),
    "Asignado": ("En_atencion", "Cancelado", "Duplicado"),
    "En_atencion": ("En_espera", "Resuelto", "Cancelado", "Duplicado"),
    "En_espera": ("En_atencion", "Resuelto", "Cancelado", "Duplicado"),
    "Resuelto": ("Cerrado",),
    "Cerrado": (),
    "Duplicado": (),
    "Cancelado": (),
}
ESTADOS_ABIERTOS_PARA_DUPLICAR = {"Registrado", "Asignado", "En_atencion", "En_espera"}


class TicketPeriodoFueraServicio(db.Model):
    """Mapped to the table supplied by Sprint 3; it is created by its SQL file."""
    __tablename__ = "ticket_periodos_fuera_servicio"

    id_periodo = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    fecha_inicio = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    fecha_fin = db.Column(db.DateTime)
    motivo = db.Column(db.Text, nullable=False)
    ticket = db.relationship("Ticket")
    usuario = db.relationship("Usuario")


def _usuario_actual():
    user_id = session.get("id_usuario")
    user = db.session.get(Usuario, user_id) if user_id else None
    if not user or not user.estado:
        session.clear()
        abort(401)
    return user


def _ticket_visible(ticket_id, user):
    ticket = db.session.get(Ticket, ticket_id)
    if ticket is None:
        abort(404)
    if user.rol.nombre == "Administrador":
        return ticket
    participant = TicketParticipante.query.filter_by(
        id_ticket=ticket_id, id_usuario=user.id_usuario,
    ).first()
    if not participant and user.id_usuario not in {
        ticket.creado_por, ticket.id_solicitante, ticket.id_responsable,
    }:
        abort(404)
    return ticket


def _puede_cambiar(user, ticket):
    permissions = {permission.nombre for permission in user.rol.permisos}
    return user.rol.nombre == "Administrador" or (
        "cambiar_estado_tickets" in permissions
        and ticket.id_responsable == user.id_usuario
    )


def _set_contexto_trigger(user, reason=""):
    """Set values read by the PostgreSQL triggers in the supplied SQL schema."""
    values = {"app.usuario_id": str(user.id_usuario), "app.motivo_estado": reason}
    for setting, value in values.items():
        db.session.execute(
            text("SELECT set_config(:setting, :value, true)"),
            {"setting": setting, "value": value},
        )


def _ahora():
    # Match the timestamp without time zone written by the PostgreSQL triggers.
    value = db.session.execute(text("SELECT CURRENT_TIMESTAMP")).scalar()
    return value.replace(tzinfo=None) if value.tzinfo else value


def _duracion(seconds):
    minutes = max(0, int(seconds // 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def calcular_tiempos(historial, periodos, estado_actual, ahora=None):
    """Count active and wait intervals, subtracting downtime from active work."""
    ahora = ahora or _ahora()
    def field(row, name):
        return row[name] if isinstance(row, dict) else getattr(row, name)

    eventos = sorted(historial, key=lambda row: (field(row, "fecha_cambio"), field(row, "id_historial") or 0))
    intervals = {"En_atencion": [], "En_espera": []}
    for index, event in enumerate(eventos):
        state = field(event, "estado_nuevo")
        if state not in intervals:
            continue
        start = field(event, "fecha_cambio")
        end = field(eventos[index + 1], "fecha_cambio") if index + 1 < len(eventos) else ahora
        if index + 1 < len(eventos) or estado_actual == state:
            if end > start:
                intervals[state].append((start, end))

    seconds = {"En_atencion": 0.0, "En_espera": 0.0, "Fuera de servicio": 0.0}
    downtime = []
    for period in periodos:
        end = period.fecha_fin or ahora
        if end > period.fecha_inicio:
            downtime.append((period.fecha_inicio, end))
            seconds["Fuera de servicio"] += (end - period.fecha_inicio).total_seconds()

    for state, segments in intervals.items():
        for start, end in segments:
            duration = (end - start).total_seconds()
            if state == "En_atencion":
                for down_start, down_end in downtime:
                    overlap_start, overlap_end = max(start, down_start), min(end, down_end)
                    if overlap_end > overlap_start:
                        duration -= (overlap_end - overlap_start).total_seconds()
            seconds[state] += max(0, duration)

    return {
        "En_atencion": _duracion(seconds["En_atencion"]),
        "En_espera": _duracion(seconds["En_espera"]),
        "Fuera de servicio": _duracion(seconds["Fuera de servicio"]),
    }


@bp.get("/<int:ticket_id>")
@login_required
def detalle(ticket_id):
    user = _usuario_actual()
    ticket = _ticket_visible(ticket_id, user)
    history = db.session.execute(text("""
        SELECT h.id_historial, h.estado_anterior, h.estado_nuevo, h.motivo,
               h.id_ticket_relacionado, h.id_usuario, h.fecha_cambio,
               u.nombre AS actor_nombre, u.apellido AS actor_apellido
          FROM ticket_historial_estados h
          LEFT JOIN usuarios u ON u.id_usuario = h.id_usuario
         WHERE h.id_ticket = :ticket_id
         ORDER BY h.fecha_cambio, h.id_historial
    """), {"ticket_id": ticket_id}).mappings().all()
    periodos = TicketPeriodoFueraServicio.query.filter_by(id_ticket=ticket_id).order_by(
        TicketPeriodoFueraServicio.fecha_inicio,
    ).all()
    abierto = next((period for period in reversed(periodos) if period.fecha_fin is None), None)
    tiempos = calcular_tiempos(history, periodos, ticket.estado)
    return render_template(
        "hu08_sprint3.html", ticket=ticket, estados=TRANSICIONES.get(ticket.estado, ()),
        etiquetas_estado=ESTADOS, historial=history,
        puede_cambiar=_puede_cambiar(user, ticket), periodos=periodos,
        periodo_abierto=abierto, tiempos=tiempos,
    )


@bp.post("/<int:ticket_id>/estado")
@login_required
def transicion(ticket_id):
    user = _usuario_actual()
    ticket = _ticket_visible(ticket_id, user)
    if not _puede_cambiar(user, ticket):
        abort(403)
    target = request.form.get("estado", "")
    if target not in TRANSICIONES.get(ticket.estado, ()):
        abort(409, description="Transición no permitida para el estado actual.")

    reason = request.form.get("motivo", "").strip()
    if len(reason) > 2000:
        abort(400, description="El motivo admite hasta 2000 caracteres.")
    if target in {"En_espera", "Duplicado", "Cancelado"} and not reason:
        abort(400, description="Esta transición requiere un motivo.")

    related = None
    if target == "Duplicado":
        try:
            related_id = int(request.form.get("ticket_relacionado_id", ""))
        except (TypeError, ValueError):
            abort(400, description="Indica el ticket que continuará la atención.")
        related = db.session.get(Ticket, related_id)
        if not related or related.id_ticket == ticket_id:
            abort(400, description="El ticket relacionado no es válido.")
        if related.estado not in ESTADOS_ABIERTOS_PARA_DUPLICAR:
            abort(409, description="El ticket relacionado debe seguir activo.")
        if user.rol.nombre != "Administrador" and related.id_responsable != user.id_usuario:
            abort(404)

    _set_contexto_trigger(user, reason)
    if target == "Duplicado":
        ticket.duplicado_de_ticket_id = related.id_ticket
    ticket.estado = target
    ticket.fecha_actualizacion = _ahora()
    try:
        # PostgreSQL triggers validate the transition and append exactly one history row.
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    flash("Estado actualizado: " + ESTADOS[target] + ".")
    return redirect(url_for("hu08_sprint3.detalle", ticket_id=ticket_id))


@bp.post("/<int:ticket_id>/fuera-servicio/iniciar")
@login_required
def iniciar_fuera_servicio(ticket_id):
    user = _usuario_actual()
    ticket = _ticket_visible(ticket_id, user)
    if not _puede_cambiar(user, ticket):
        abort(403)
    if ticket.estado != "En_atencion":
        abort(409, description="Registra fuera de servicio durante la atención activa.")
    if TicketPeriodoFueraServicio.query.filter_by(
        id_ticket=ticket_id, fecha_fin=None,
    ).first():
        abort(409, description="El ticket ya tiene un periodo fuera de servicio abierto.")
    reason = request.form.get("motivo", "").strip()
    if not reason or len(reason) > 2000:
        abort(400, description="Indica un motivo de hasta 2000 caracteres.")
    db.session.add(TicketPeriodoFueraServicio(
        id_ticket=ticket_id, id_usuario=user.id_usuario, motivo=reason, fecha_inicio=_ahora(),
    ))
    db.session.commit()
    return redirect(url_for("hu08_sprint3.detalle", ticket_id=ticket_id))


@bp.post("/<int:ticket_id>/fuera-servicio/finalizar")
@login_required
def finalizar_fuera_servicio(ticket_id):
    user = _usuario_actual()
    ticket = _ticket_visible(ticket_id, user)
    if not _puede_cambiar(user, ticket):
        abort(403)
    period = TicketPeriodoFueraServicio.query.filter_by(
        id_ticket=ticket_id, fecha_fin=None,
    ).with_for_update().first()
    if not period:
        abort(409, description="No existe un periodo fuera de servicio abierto.")
    period.fecha_fin = _ahora()
    db.session.commit()
    return redirect(url_for("hu08_sprint3.detalle", ticket_id=ticket_id))
