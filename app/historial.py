"""HU-11: historial cronológico del ticket.

En PostgreSQL el historial sale de la base: `fn_historial_ticket(id)` (Sprint 4)
comprueba de nuevo el permiso `consultar_historial_tickets` y que el usuario
pueda ver el ticket, y devuelve la vista `vw_ticket_historial`, que une en una
sola línea de tiempo:

* registro y cambios de estado (`ticket_historial_estados`),
* asignaciones y reasignaciones (`ticket_asignaciones`),
* comentarios y evidencias,
* periodos fuera de servicio (inicio y fin),
* resolución con o sin solución (HU-10),
* nueva atención relacionada / reincidencia (HU-10),
* cambios de clasificación (desde `audit_log`).

Todas esas tablas son de solo inserción: los triggers del esquema rechazan
UPDATE, DELETE y TRUNCATE. La aplicación tampoco ofrece rutas para editarlas.

En otros motores (SQLite de las pruebas) no existen la función ni la vista, así
que el mismo historial se arma desde los modelos con las tablas disponibles.
"""
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text

from . import db, estados as est
from .models import Prioridad, TipoSolicitud

PERMISO = "consultar_historial_tickets"

# Orden dentro de un mismo instante: lo que ocurre en la misma transacción se
# lee en el orden lógico (se registra, se asigna, cambia de estado...).
_PRIORIDAD_TIPO = {
    "Registro": 0, "Reincidencia": 1, "Asignación": 2, "Clasificación": 3, "Resolución": 4,
    "Estado": 5, "Fuera de servicio": 6, "Comentario": 7, "Evidencia": 8,
}

TIPOS_EVENTO = tuple(_PRIORIDAD_TIPO)


@dataclass
class Evento:
    fecha: datetime
    tipo: str          # Registro, Estado, Asignación, Comentario, Evidencia, ...
    accion: str        # qué pasó
    detalle: str       # datos del cambio (motivo, de/a, texto del comentario...)
    usuario: str       # quién lo hizo; vacío si lo hizo el sistema
    rol: str
    orden: int = 0


def puede_consultar(usuario):
    """Permiso persistido del rol (el mismo que exige la base de datos)."""
    return any(p.nombre == PERMISO for p in usuario.rol.permisos)


def historial(ticket, usuario):
    """Eventos del ticket de la más antigua a la más reciente.

    Quien llama ya comprobó que el usuario participa en el ticket y tiene el permiso.
    """
    if est.es_postgres():
        eventos = _desde_postgres(ticket, usuario)
    else:
        eventos = _desde_modelos(ticket)
    return sorted(eventos, key=lambda e: (e.fecha, _PRIORIDAD_TIPO.get(e.tipo, 9), e.orden))


# --- PostgreSQL ------------------------------------------------------------------------

_ESTADO_CRUDO = re.compile(r"\b(" + "|".join(est.ESTADOS) + r")\b")
_ID_CATALOGO = re.compile(r"(Tipo|Prioridad): (\S+) -> (\S+)")


def _legible(texto, tipos, prioridades):
    """Cambia los valores internos de la vista por los que ve el usuario."""
    if not texto:
        return ""

    def catalogo(m):
        nombres = tipos if m.group(1) == "Tipo" else prioridades
        return (f"{m.group(1)}: {nombres.get(m.group(2), m.group(2))} → "
                f"{nombres.get(m.group(3), m.group(3))}")

    texto = _ID_CATALOGO.sub(catalogo, texto)
    texto = _ESTADO_CRUDO.sub(lambda m: est.etiqueta(m.group(1)), texto)
    return texto.replace(" -> ", " → ")


def _desde_postgres(ticket, usuario):
    est.contexto_bd(usuario)  # fn_historial_ticket identifica al usuario con app.usuario_id
    filas = db.session.execute(
        text("SELECT fecha, tipo_evento, accion, detalle, usuario, rol_usuario, orden "
             "FROM fn_historial_ticket(:id)"),
        {"id": ticket.id_ticket},
    ).mappings().all()
    tipos = {str(t.id_tipo): t.nombre for t in TipoSolicitud.query.all()}
    prioridades = {str(p.id_prioridad): p.nombre for p in Prioridad.query.all()}
    eventos = []
    for f in filas:
        accion, detalle = f["accion"] or "", f["detalle"] or ""
        if f["tipo_evento"] in ("Estado", "Clasificación"):  # el texto de los usuarios no se toca
            accion = _legible(accion, tipos, prioridades)
            detalle = _legible(detalle, tipos, prioridades)
        eventos.append(Evento(fecha=f["fecha"], tipo=f["tipo_evento"], accion=accion,
                              detalle=detalle, usuario=f["usuario"] or "",
                              rol=f["rol_usuario"] or "", orden=f["orden"] or 0))
    return eventos


# --- Otros motores (pruebas) -------------------------------------------------------------

def _persona(usuario):
    if usuario is None:
        return "", ""
    return f"{usuario.nombre} {usuario.apellido}", usuario.rol.nombre if usuario.rol else ""


def _desde_modelos(ticket):
    eventos = []

    def agregar(fecha, tipo, accion, detalle, usuario, orden):
        nombre, rol = _persona(usuario)
        eventos.append(Evento(fecha, tipo, accion, detalle or "", nombre, rol, orden or 0))

    for h in ticket.historial:
        if h.estado_anterior is None:
            agregar(h.fecha_cambio, "Registro", "Ticket registrado", h.motivo, h.usuario,
                    h.id_historial)
        else:
            agregar(h.fecha_cambio, "Estado",
                    f"Cambio de estado: {est.etiqueta(h.estado_anterior)} → "
                    f"{est.etiqueta(h.estado_nuevo)}", h.motivo, h.usuario, h.id_historial)
    for a in ticket.asignaciones:
        anterior = _persona(a.responsable_anterior)[0] or "-"
        nuevo = _persona(a.responsable_nuevo)[0] or "-"
        accion = ("Reasignación de responsable" if a.responsable_anterior_id
                  else "Asignación de responsable")
        agregar(a.fecha_creacion, "Asignación", accion,
                f"De: {anterior} | A: {nuevo} | Motivo: {a.motivo}", a.realizado_por,
                a.id_asignacion)
    for c in ticket.comentarios:
        agregar(c.fecha_creacion, "Comentario", "Comentario registrado", c.comentario,
                c.usuario, c.id_comentario)
    for e in ticket.evidencias:
        agregar(e.fecha_subida, "Evidencia", "Evidencia adjuntada", e.nombre_archivo,
                e.usuario, e.id_evidencia)
    for p in ticket.periodos_fuera_servicio:
        agregar(p.fecha_inicio, "Fuera de servicio", "Inicio de periodo fuera de servicio",
                p.motivo, p.usuario, p.id_periodo)
        if p.fecha_fin:
            agregar(p.fecha_fin, "Fuera de servicio", "Fin de periodo fuera de servicio",
                    None, None, p.id_periodo)
    if ticket.resolucion:
        r = ticket.resolucion
        detalle = (f"Tipo: {r.tipo_resolucion} | Diagnóstico: {r.diagnostico}"
                   + (f" | Solución: {r.solucion}" if r.solucion else "")
                   + (f" | Acciones intentadas: {r.acciones_intentadas}"
                      if r.acciones_intentadas else "")
                   + (f" | Justificación: {r.justificacion}" if r.justificacion else ""))
        agregar(r.fecha_resolucion, "Resolución", "Resolución registrada", detalle,
                r.usuario, r.id_resolucion)
    if ticket.reincidencia_de:
        anterior = ticket.reincidencia_de
        agregar(ticket.fecha_creacion, "Reincidencia", "Nueva atención relacionada",
                f"Ticket anterior: {anterior.folio}", ticket.creador, ticket.id_ticket)
    for relacionada in ticket.reincidencias:
        agregar(relacionada.fecha_creacion, "Reincidencia", "Problema reincidente",
                f"Nueva atención: {relacionada.folio}", relacionada.creador,
                relacionada.id_ticket)
    return eventos
