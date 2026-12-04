"""HU-08: estados del ticket, transiciones, historial y tiempos.

En PostgreSQL (Sprint 3) los triggers del SQL validan cada transición, escriben
`ticket_historial_estados` y cierran los periodos fuera de servicio. Esta capa:

* valida primero en Python con las mismas reglas, para dar mensajes claros;
* en PostgreSQL solo informa el contexto a los triggers (`set_config`, local a la
  transacción) y deja que ellos registren el historial y la asignación;
* en otros motores (SQLite de las pruebas) replica ese registro, porque allí no hay triggers.
"""
from datetime import datetime, timezone

from sqlalchemy import text

from . import db
from .models import TicketAsignacion, TicketHistorialEstado, TicketResolucion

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
TERMINALES = ("Cerrado", "Duplicado", "Cancelado")
CON_RESPONSABLE = ("Asignado", "En_atencion", "En_espera", "Resuelto", "Cerrado")
REQUIERE_MOTIVO = ("En_espera", "Cancelado", "Duplicado")
# Un duplicado debe apuntar a un ticket que siga en atención.
ACTIVOS_PARA_DUPLICAR = ("Registrado", "Asignado", "En_atencion", "En_espera")
MAX_MOTIVO = 2000


class ErrorEstado(Exception):
    """Cambio de estado o periodo rechazado; el mensaje se muestra al usuario."""


def etiqueta(estado):
    return ESTADOS.get(estado, estado or "—")


def es_postgres():
    return db.engine.dialect.name == "postgresql"


def ahora():
    """Hora que usan los triggers: CURRENT_TIMESTAMP de la base (sin zona horaria)."""
    if es_postgres():
        valor = db.session.execute(text("SELECT CURRENT_TIMESTAMP")).scalar()
        return valor.replace(tzinfo=None) if valor.tzinfo else valor
    return datetime.now(timezone.utc).replace(tzinfo=None)


def contexto_bd(usuario, motivo_estado="", motivo_asignacion=""):
    """Valores que leen los triggers; `true` los limita a la transacción actual."""
    if not es_postgres():
        return
    for nombre, valor in (("app.usuario_id", str(usuario.id_usuario)),
                          ("app.motivo_estado", motivo_estado or ""),
                          ("app.motivo_asignacion", motivo_asignacion or "")):
        db.session.execute(text("SELECT set_config(:n, :v, true)"), {"n": nombre, "v": valor})


def mensaje_bd(error):
    """Texto limpio de una excepción RAISE de PostgreSQL."""
    original = getattr(error, "orig", None)
    diag = getattr(original, "diag", None)
    return (getattr(diag, "message_primary", None) or str(original or error)).strip()


def registrar_asignacion(ticket, nuevo, anterior, usuario, motivo):
    """En PostgreSQL lo hace el trigger al cambiar `id_responsable`; en SQLite, aquí."""
    if es_postgres():
        return
    db.session.add(TicketAsignacion(
        ticket=ticket, responsable_nuevo_id=nuevo.id_usuario,
        responsable_anterior_id=anterior.id_usuario if anterior else None,
        realizado_por_id=usuario.id_usuario, motivo=motivo or "Asignación inicial",
    ))


def transiciones_disponibles(ticket):
    return TRANSICIONES.get(ticket.estado, ())


def validar_transicion(ticket, destino, motivo, relacionado=None):
    if destino not in ESTADOS:
        raise ErrorEstado("El estado indicado no es válido.")
    if destino not in TRANSICIONES.get(ticket.estado, ()):
        raise ErrorEstado(f"Transición no permitida: {etiqueta(ticket.estado)} → {etiqueta(destino)}.")
    if destino in CON_RESPONSABLE and not ticket.id_responsable:
        raise ErrorEstado(f"El ticket debe tener un responsable para pasar a {etiqueta(destino)}.")
    if destino in REQUIERE_MOTIVO and not motivo:
        raise ErrorEstado("Debes indicar el motivo del cambio de estado.")
    if len(motivo or "") > MAX_MOTIVO:
        raise ErrorEstado(f"El motivo admite hasta {MAX_MOTIVO} caracteres.")
    if destino == "Duplicado":
        if relacionado is None:
            raise ErrorEstado("Indica el ticket que continuará la atención.")
        if relacionado.id_ticket == ticket.id_ticket:
            raise ErrorEstado("Un ticket no puede ser duplicado de sí mismo.")
        if relacionado.estado not in ACTIVOS_PARA_DUPLICAR:
            raise ErrorEstado("El ticket que continuará la atención debe seguir activo.")
    if destino == "Resuelto" and TicketResolucion.query.filter_by(
            id_ticket=ticket.id_ticket).first() is None:
        raise ErrorEstado("Registra la resolución antes de marcar el ticket como resuelto.")


def cambiar_estado(ticket, destino, usuario, motivo="", relacionado=None):
    """Aplica una transición. No hace commit: lo hace quien llama, en la misma transacción."""
    motivo = (motivo or "").strip()
    validar_transicion(ticket, destino, motivo, relacionado)
    anterior = ticket.estado
    contexto_bd(usuario, motivo_estado=motivo)
    if destino == "Duplicado":
        ticket.duplicado_de_ticket_id = relacionado.id_ticket
    ticket.estado = destino
    if destino == "Cancelado":
        ticket.motivo_cancelacion = motivo
    if es_postgres():
        return  # los triggers escriben el historial y cierran el periodo fuera de servicio
    ticket.fecha_actualizacion = ahora()
    db.session.add(TicketHistorialEstado(
        ticket=ticket, estado_anterior=anterior, estado_nuevo=destino,
        motivo=motivo or None, id_ticket_relacionado=ticket.duplicado_de_ticket_id,
        id_usuario=usuario.id_usuario, fecha_cambio=ahora(),
    ))
    if destino in TERMINALES or destino == "Resuelto":
        for periodo in ticket.periodos_fuera_servicio:
            if periodo.fecha_fin is None:
                periodo.fecha_fin = ahora()


def registrar_estado_inicial(ticket, usuario):
    """Historial del alta del ticket (en PostgreSQL lo escribe el trigger AFTER INSERT)."""
    if es_postgres():
        return
    db.session.add(TicketHistorialEstado(
        ticket=ticket, estado_anterior=None, estado_nuevo=ticket.estado,
        motivo="Registro inicial del ticket", id_usuario=usuario.id_usuario,
        fecha_cambio=ahora(),
    ))


# --- Tiempos ---------------------------------------------------------------------------

def _duracion(segundos):
    minutos = max(0, int(segundos // 60))
    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos} min" if horas else f"{minutos} min"


def calcular_tiempos(historial, periodos, estado_actual, ahora_=None):
    """Tiempo en atención (neto de fuera de servicio), en espera y fuera de servicio."""
    s = calcular_segundos(historial, periodos, estado_actual, ahora_)
    return {"atencion": _duracion(s["atencion"]), "espera": _duracion(s["espera"]),
            "fuera_servicio": _duracion(s["fuera_servicio"])}


def calcular_segundos(historial, periodos, estado_actual, ahora_=None):
    """Igual que calcular_tiempos, pero en segundos (para exportaciones)."""
    ahora_ = ahora_ or ahora()
    eventos = sorted(historial, key=lambda e: (e.fecha_cambio, e.id_historial or 0))
    tramos = {"En_atencion": [], "En_espera": []}
    for i, evento in enumerate(eventos):
        if evento.estado_nuevo not in tramos:
            continue
        inicio = evento.fecha_cambio
        ultimo = i + 1 == len(eventos)
        fin = ahora_ if ultimo else eventos[i + 1].fecha_cambio
        if (not ultimo or estado_actual == evento.estado_nuevo) and fin > inicio:
            tramos[evento.estado_nuevo].append((inicio, fin))

    segundos = {"En_atencion": 0.0, "En_espera": 0.0, "fuera": 0.0}
    caidas = []
    for periodo in periodos:
        fin = periodo.fecha_fin or ahora_
        if fin > periodo.fecha_inicio:
            caidas.append((periodo.fecha_inicio, fin))
            segundos["fuera"] += (fin - periodo.fecha_inicio).total_seconds()
    for estado, lista in tramos.items():
        for inicio, fin in lista:
            duracion = (fin - inicio).total_seconds()
            if estado == "En_atencion":
                for c_ini, c_fin in caidas:
                    solape = min(fin, c_fin) - max(inicio, c_ini)
                    if solape.total_seconds() > 0:
                        duracion -= solape.total_seconds()
            segundos[estado] += max(0, duracion)
    return {"atencion": segundos["En_atencion"], "espera": segundos["En_espera"],
            "fuera_servicio": segundos["fuera"]}
