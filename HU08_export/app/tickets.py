from functools import wraps
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import text
from . import db
from .auth import login_required
from .models import (Area, CategoriaEquipo, Equipo, Prioridad, Rol, Ticket,
                     TicketParticipante, TipoSolicitud, Usuario)

bp = Blueprint("tickets", __name__, url_prefix="/tickets")
ESTADOS = (
    "Registrado", "Asignado", "En atención", "En espera",
    "Fuera de servicio", "Resuelto", "Cerrado", "Duplicado", "Cancelado",
)
TRANSICIONES = {
    "Registrado": ("Asignado", "Cancelado"),
    "Asignado": ("En atención", "En espera", "Duplicado", "Cancelado"),
    "En atención": ("En espera", "Fuera de servicio", "Resuelto", "Duplicado", "Cancelado"),
    "En espera": ("En atención", "Fuera de servicio", "Duplicado", "Cancelado"),
    "Fuera de servicio": ("En atención", "En espera", "Duplicado", "Cancelado"),
    "Resuelto": ("Cerrado", "En atención"),
    "Cerrado": (),
    "Duplicado": (),
    "Cancelado": (),
}
TIPOS_ESPERA = ("Cliente", "Proveedor", "Repuesto", "Aprobación", "Información", "Otro")
ESTADOS_TERMINALES = {"Cerrado", "Duplicado", "Cancelado"}
ESTADOS_MEDIBLES = {"En atención", "En espera", "Fuera de servicio"}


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


def _ahora_utc():
    # The Sprint 3 schema stores timestamp without time zone using the
    # PostgreSQL session timezone, so use its clock for matching timestamps.
    value = db.session.execute(text("SELECT CURRENT_TIMESTAMP")).scalar()
    return value.replace(tzinfo=None) if value.tzinfo else value


def _formatear_duracion(segundos):
    minutos = max(0, int(segundos // 60))
    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos} min" if horas else f"{minutos} min"


def calcular_tiempos(historial, estado_actual, ahora=None):
    """Suma intervalos del historial; el estado activo llega hasta ahora."""
    ahora = ahora or _ahora_utc()
    eventos = sorted(historial, key=lambda evento: (evento.fecha_cambio, evento.id_historial or 0))
    segundos = {estado: 0 for estado in ESTADOS_MEDIBLES}
    for indice, evento in enumerate(eventos):
        estado = evento.estado_nuevo
        if estado not in segundos:
            continue
        inicio = evento.fecha_cambio
        if indice + 1 < len(eventos):
            fin = eventos[indice + 1].fecha_cambio
        elif estado_actual == estado:
            fin = ahora
        else:
            continue
        segundos[estado] += max(0, (fin - inicio).total_seconds())
    return {estado: _formatear_duracion(valor) for estado, valor in segundos.items()}


@bp.route("/")
@login_required
def lista():
    usuario = usuario_actual()
    query = Ticket.query
    if usuario.rol.nombre != "Administrador":
        query = query.join(TicketParticipante).filter(
            TicketParticipante.id_usuario == usuario.id_usuario
        )
    tickets = query.order_by(Ticket.id_ticket.desc()).all()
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
    tipos = TipoSolicitud.query.filter_by(estado=True).order_by(TipoSolicitud.nombre).all()
    prioridades = Prioridad.query.filter_by(estado=True).order_by(Prioridad.nivel).all()
    equipos = (Equipo.query.join(Area).join(CategoriaEquipo)
               .filter(Equipo.estado.is_(True), Area.estado.is_(True),
                       CategoriaEquipo.estado.is_(True)).order_by(Equipo.codigo).all())
    contexto = {"responsables": responsables, "tipos": tipos,
                "prioridades": prioridades, "equipos": equipos}
    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        try:
            responsable_id = int(request.form.get("responsable_id", ""))
        except ValueError:
            responsable_id = None
        responsable = db.session.get(Usuario, responsable_id) if responsable_id else None
        try:
            id_tipo = int(request.form.get("tipo_id", ""))
            id_prioridad = int(request.form.get("prioridad_id", ""))
            id_equipo = int(request.form["equipo_id"]) if request.form.get("equipo_id") else None
        except ValueError:
            id_tipo, id_prioridad, id_equipo = None, None, None
        tipo = db.session.get(TipoSolicitud, id_tipo) if id_tipo else None
        prioridad = db.session.get(Prioridad, id_prioridad) if id_prioridad else None
        equipo = db.session.get(Equipo, id_equipo) if id_equipo else None
        equipo_valido = equipo is None or (
            equipo.estado and equipo.area.estado and equipo.categoria.estado
        )
        if (not titulo or len(titulo) > 150 or not responsable or not responsable.estado
                or responsable.rol.nombre != "Responsable" or not tipo or not tipo.estado
                or not prioridad or not prioridad.estado or not equipo_valido
                or (tipo.nombre.casefold() == "preventivo" and
                    (not equipo or not equipo.requiere_preventivo))):
            flash("Revisa el título, el responsable, el tipo, la prioridad y el equipo requerido.")
            return render_template("ticket_nuevo.html", **contexto), 400
        ticket = Ticket(
            titulo=titulo, descripcion=descripcion, creador=usuario,
            estado="Registrado",
            fecha_creacion=_ahora_utc(),
            id_solicitante=usuario.id_usuario, id_detectado_por=usuario.id_usuario,
            id_responsable=responsable.id_usuario, id_tipo=tipo.id_tipo,
            id_prioridad=prioridad.id_prioridad,
            id_equipo=equipo.id_equipo if equipo else None,
        )
        # The Sprint 3 PostgreSQL triggers own initial history/assignment rows.
        db.session.execute(
            text("SELECT set_config('app.usuario_id', :actor, true)"),
            {"actor": str(usuario.id_usuario)},
        )
        db.session.add(ticket)
        db.session.flush()
        fecha = _ahora_utc()
        db.session.execute(
            text("SELECT set_config('app.motivo_estado', :reason, true)"),
            {"reason": "Asignación inicial al crear el ticket."},
        )
        ticket.estado = "Asignado"
        ticket.fecha_actualizacion = fecha
        db.session.add_all([
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=usuario.id_usuario,
                               tipo_participacion="Solicitante"),
            TicketParticipante(id_ticket=ticket.id_ticket, id_usuario=responsable.id_usuario,
                               tipo_participacion="Responsable"),
        ])
        db.session.commit()
        return redirect(url_for("tickets.detalle", id_ticket=ticket.id_ticket))
    return render_template("ticket_nuevo.html", **contexto)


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
    return render_template(
        "ticket_detalle.html", ticket=ticket, puede_gestionar=puede_gestionar,
        estados=TRANSICIONES.get(ticket.estado, ()), tipos_espera=TIPOS_ESPERA,
        tiempos=calcular_tiempos(ticket.historial_estados, ticket.estado),
    )


@bp.route("/<int:id_ticket>/estado", methods=["POST"])
@roles_requeridos("Responsable", "Administrador")
def actualizar_estado(id_ticket):
    ticket = ticket_autorizado(id_ticket, ("Responsable",))
    estado = request.form.get("estado")
    if estado not in TRANSICIONES.get(ticket.estado, ()):
        abort(409, description="Transición no permitida para el estado actual.")
    usuario = usuario_actual()
    motivo = request.form.get("motivo", "").strip()
    tipo_espera = request.form.get("tipo_espera", "").strip() or None
    motivo_obligatorio = estado in {"En espera", "Fuera de servicio", "Duplicado", "Cancelado"} or (
        ticket.estado == "Resuelto" and estado == "En atención"
    )
    if len(motivo) > 2000:
        abort(400, description="El motivo admite hasta 2000 caracteres.")
    if motivo_obligatorio and not motivo:
        abort(400, description="Esta transición requiere un motivo.")
    if estado == "En espera" and tipo_espera not in TIPOS_ESPERA:
        abort(400, description="Selecciona una clasificación de espera válida.")

    relacionado = None
    if estado == "Duplicado":
        try:
            id_relacionado = int(request.form.get("ticket_relacionado_id", ""))
        except (TypeError, ValueError):
            abort(400, description="Indica el ticket que continuará la atención.")
        relacionado = db.session.get(Ticket, id_relacionado)
        if not relacionado or relacionado.id_ticket == ticket.id_ticket:
            abort(400, description="El ticket relacionado no es válido.")
        if relacionado.estado not in {"Asignado", "En atención", "En espera", "Fuera de servicio"}:
            abort(409, description="El ticket relacionado debe seguir activo.")
        if usuario.rol.nombre != "Administrador":
            participacion = TicketParticipante.query.filter_by(
                id_ticket=relacionado.id_ticket, id_usuario=usuario.id_usuario,
                tipo_participacion="Responsable",
            ).first()
            if not participacion:
                abort(404)

    fecha = _ahora_utc()
    estado_anterior = ticket.estado
    ticket.estado = estado
    ticket.fecha_actualizacion = fecha
    if estado == "Duplicado":
        ticket.duplicado_de_ticket_id = relacionado.id_ticket
    if estado == "Cancelado":
        ticket.motivo_cancelacion = motivo
    db.session.add(TicketHistorialEstado(
        id_ticket=ticket.id_ticket, estado_anterior=estado_anterior, estado_nuevo=estado,
        motivo=motivo or None, tipo_espera=tipo_espera,
        id_ticket_relacionado=relacionado.id_ticket if relacionado else None,
        id_usuario=usuario.id_usuario, fecha_cambio=fecha,
    ))
    db.session.commit()
    flash(f"Estado actualizado: {estado}.")
    return redirect(url_for("tickets.detalle", id_ticket=id_ticket))
