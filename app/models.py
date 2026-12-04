from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Computed, event, text
from sqlalchemy.dialects.postgresql import JSONB
from werkzeug.security import generate_password_hash, check_password_hash
from . import db

rol_permisos = db.Table(
    "rol_permisos",
    db.Column("id_rol", db.Integer, db.ForeignKey("roles.id_rol"), primary_key=True),
    db.Column("id_permiso", db.Integer, db.ForeignKey("permisos.id_permiso"), primary_key=True),
)


class Rol(db.Model):
    __tablename__ = "roles"

    id_rol = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False, unique=True)
    descripcion = db.Column(db.String(200))
    permisos = db.relationship("Permiso", secondary=rol_permisos, lazy="selectin")


class Permiso(db.Model):
    __tablename__ = "permisos"

    id_permiso = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    descripcion = db.Column(db.String(200))


class Usuario(db.Model):
    __tablename__ = "usuarios"

    id_usuario = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    correo = db.Column(db.String(150), nullable=False, unique=True)
    contrasena_hash = db.Column(db.String(255), nullable=False)
    estado = db.Column(db.Boolean, nullable=False, default=True)
    id_rol = db.Column(db.Integer, db.ForeignKey("roles.id_rol"), nullable=False)
    fecha_creacion = db.Column(
        db.DateTime, nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    rol = db.relationship("Rol")

    def set_password(self, password):
        self.contrasena_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.contrasena_hash, password)


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _generar_folio(context):
    """Folio TCK-000001. En PostgreSQL usa la misma secuencia que el esquema SQL."""
    conexion = context.connection
    if conexion.dialect.name == "postgresql":
        numero = conexion.execute(text("SELECT nextval('secuencia_folio_ticket')")).scalar_one()
        return f"TCK-{numero:06d}"
    return f"TCK-{uuid4().int % 1_000_000:06d}"  # respaldo para SQLite en pruebas


def _solicitante_por_defecto(context):
    """El solicitante es quien crea el ticket, salvo que se indique otro."""
    return context.get_current_parameters().get("creado_por")


class Area(db.Model):
    __tablename__ = "areas"

    id_area = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    descripcion = db.Column(db.Text)
    estado = db.Column(db.Boolean, nullable=False, default=True)
    fecha_creacion = db.Column(db.DateTime, default=_ahora)


class CategoriaEquipo(db.Model):
    __tablename__ = "categorias_equipo"

    id_categoria = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    descripcion = db.Column(db.Text)
    estado = db.Column(db.Boolean, nullable=False, default=True)


class Equipo(db.Model):
    __tablename__ = "equipos"

    id_equipo = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(50), nullable=False, unique=True)
    nombre = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    marca = db.Column(db.String(100))
    modelo = db.Column(db.String(100))
    numero_serie = db.Column(db.String(100))
    ubicacion = db.Column(db.String(150))
    id_area = db.Column(db.Integer, db.ForeignKey("areas.id_area"), nullable=False)
    id_categoria = db.Column(db.Integer, db.ForeignKey("categorias_equipo.id_categoria"),
                             nullable=False)
    estado = db.Column(db.Boolean, nullable=False, default=True)
    requiere_preventivo = db.Column(db.Boolean, nullable=False, default=False)
    periodicidad_valor = db.Column(db.Integer)
    periodicidad_unidad = db.Column(db.String(20))
    fecha_registro = db.Column(db.DateTime, default=_ahora)

    area = db.relationship("Area")
    categoria = db.relationship("CategoriaEquipo")


class TipoSolicitud(db.Model):
    __tablename__ = "tipos_solicitud"

    id_tipo = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    descripcion = db.Column(db.Text)
    estado = db.Column(db.Boolean, nullable=False, default=True)


class Prioridad(db.Model):
    __tablename__ = "prioridades"

    id_prioridad = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False, unique=True)
    descripcion = db.Column(db.Text)
    nivel = db.Column(db.Integer, nullable=False, unique=True)
    estado = db.Column(db.Boolean, nullable=False, default=True)


class Ticket(db.Model):
    __tablename__ = "tickets"

    id_ticket = db.Column(db.Integer, primary_key=True)
    folio = db.Column(db.String(20), nullable=False, unique=True, default=_generar_folio)
    titulo = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    estado = db.Column(db.String(30), nullable=False, default="Registrado")
    fecha_creacion = db.Column(db.DateTime, nullable=False, default=_ahora)
    fecha_actualizacion = db.Column(db.DateTime, default=_ahora, onupdate=_ahora)
    creado_por = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    id_equipo = db.Column(db.Integer, db.ForeignKey("equipos.id_equipo"))
    id_solicitante = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"),
                               nullable=False, default=_solicitante_por_defecto)
    id_detectado_por = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"))
    id_responsable = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"))
    id_tipo = db.Column(db.Integer, db.ForeignKey("tipos_solicitud.id_tipo"))
    id_prioridad = db.Column(db.Integer, db.ForeignKey("prioridades.id_prioridad"))
    # Extensión de HU-07 (no está en el SQL del Sprint 2): categoría del mantenimiento.
    categoria = db.Column(db.String(30))
    # HU-08 (Sprint 3): ticket que continúa la atención de un duplicado y motivo de cancelación.
    duplicado_de_ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"))
    motivo_cancelacion = db.Column(db.Text)
    # HU-10: nueva atención relacionada si el problema reaparece tras el cierre.
    reincidencia_de_ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"))

    creador = db.relationship("Usuario", foreign_keys=[creado_por])
    solicitante = db.relationship("Usuario", foreign_keys=[id_solicitante])
    detectado_por = db.relationship("Usuario", foreign_keys=[id_detectado_por])
    responsable = db.relationship("Usuario", foreign_keys=[id_responsable])
    equipo = db.relationship("Equipo")
    tipo = db.relationship("TipoSolicitud")
    prioridad = db.relationship("Prioridad")
    participantes = db.relationship("TicketParticipante", cascade="all, delete-orphan")
    evidencias = db.relationship("TicketEvidencia", back_populates="ticket",
                                 cascade="all, delete-orphan")
    asignaciones = db.relationship("TicketAsignacion", back_populates="ticket",
                                   cascade="all, delete-orphan",
                                   order_by="TicketAsignacion.fecha_creacion.desc()")
    duplicado_de = db.relationship("Ticket", remote_side=[id_ticket],
                                   foreign_keys=[duplicado_de_ticket_id])
    reincidencia_de = db.relationship(
        "Ticket", remote_side=[id_ticket], foreign_keys=[reincidencia_de_ticket_id],
        back_populates="reincidencias")
    reincidencias = db.relationship(
        "Ticket", foreign_keys=[reincidencia_de_ticket_id], back_populates="reincidencia_de")
    resolucion = db.relationship("TicketResolucion", back_populates="ticket", uselist=False)
    historial = db.relationship("TicketHistorialEstado", back_populates="ticket",
                                foreign_keys="TicketHistorialEstado.id_ticket",
                                order_by="TicketHistorialEstado.fecha_cambio, "
                                         "TicketHistorialEstado.id_historial")
    comentarios = db.relationship("TicketComentario", back_populates="ticket",
                                  order_by="TicketComentario.fecha_creacion, "
                                           "TicketComentario.id_comentario")
    periodos_fuera_servicio = db.relationship(
        "TicketPeriodoFueraServicio", back_populates="ticket",
        order_by="TicketPeriodoFueraServicio.fecha_inicio")


class TicketResolucion(db.Model):
    """Resolución inmutable, con o sin solución (HU-10)."""
    __tablename__ = "ticket_resoluciones"

    id_resolucion = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"),
                              primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"),
                          nullable=False, unique=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    tipo_resolucion = db.Column(db.String(20), nullable=False)
    diagnostico = db.Column(db.Text, nullable=False)
    solucion = db.Column(db.Text)
    actividades_realizadas = db.Column(db.Text)
    pruebas_realizadas = db.Column(db.Text)
    acciones_intentadas = db.Column(db.Text)
    justificacion = db.Column(db.Text)
    costo_mano_obra = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    costo_repuestos = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    costo_total = db.Column(
        db.Numeric(12, 2),
        Computed("costo_mano_obra + costo_repuestos", persisted=True),
    )
    fecha_resolucion = db.Column(db.DateTime, nullable=False, default=_ahora)

    ticket = db.relationship("Ticket", back_populates="resolucion")
    usuario = db.relationship("Usuario")
    evidencias = db.relationship("TicketEvidencia", back_populates="resolucion")


class TicketEvidencia(db.Model):
    """Archivo adjunto. `nombre_archivo` es el nombre original que ve el usuario y
    `ruta_archivo` el nombre aleatorio con el que se guarda fuera de static/."""
    __tablename__ = "ticket_evidencias"

    id_evidencia = db.Column(db.Integer, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    # HU-09: comentario al que se adjuntó el archivo (opcional).
    id_comentario = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"),
                              db.ForeignKey("ticket_comentarios.id_comentario"))
    id_resolucion = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        db.ForeignKey("ticket_resoluciones.id_resolucion"))
    nombre_archivo = db.Column(db.String(255), nullable=False)
    ruta_archivo = db.Column(db.String(500), nullable=False)
    tipo_mime = db.Column(db.String(100))
    tamano_bytes = db.Column(db.BigInteger, nullable=False)
    fecha_subida = db.Column(db.DateTime, default=_ahora)

    ticket = db.relationship("Ticket", back_populates="evidencias")
    usuario = db.relationship("Usuario")
    comentario = db.relationship("TicketComentario", back_populates="evidencias")
    resolucion = db.relationship("TicketResolucion", back_populates="evidencias")


class TicketParticipante(db.Model):
    __tablename__ = "ticket_participantes"

    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), primary_key=True)
    tipo_participacion = db.Column(db.String(30), nullable=False)
    usuario = db.relationship("Usuario")


_BIGSERIAL = db.BigInteger().with_variant(db.Integer, "sqlite")


class TicketAsignacion(db.Model):
    """Historial de asignaciones (tabla del Sprint 3). En PostgreSQL lo escriben los
    triggers; los nombres de atributo se conservan de HU-07."""
    __tablename__ = "ticket_asignaciones"

    id_asignacion = db.Column(_BIGSERIAL, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    responsable_anterior_id = db.Column("id_responsable_anterior", db.Integer,
                                        db.ForeignKey("usuarios.id_usuario"))
    responsable_nuevo_id = db.Column("id_responsable_nuevo", db.Integer,
                                     db.ForeignKey("usuarios.id_usuario"), nullable=False)
    realizado_por_id = db.Column("id_usuario_asignador", db.Integer,
                                 db.ForeignKey("usuarios.id_usuario"))
    motivo = db.Column(db.Text, nullable=False, default="Asignación inicial")
    fecha_creacion = db.Column("fecha_asignacion", db.DateTime, nullable=False, default=_ahora)
    ticket = db.relationship("Ticket", back_populates="asignaciones")
    responsable_anterior = db.relationship("Usuario", foreign_keys=[responsable_anterior_id])
    responsable_nuevo = db.relationship("Usuario", foreign_keys=[responsable_nuevo_id])
    realizado_por = db.relationship("Usuario", foreign_keys=[realizado_por_id])


class TicketHistorialEstado(db.Model):
    """Cada cambio de estado (HU-08). En PostgreSQL lo escribe el trigger
    `trg_historial_estado_*`; no se modifica ni se borra."""
    __tablename__ = "ticket_historial_estados"

    id_historial = db.Column(_BIGSERIAL, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    estado_anterior = db.Column(db.String(30))
    estado_nuevo = db.Column(db.String(30), nullable=False)
    motivo = db.Column(db.Text)
    id_ticket_relacionado = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"))
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"))
    fecha_cambio = db.Column(db.DateTime, nullable=False, default=_ahora)

    ticket = db.relationship("Ticket", back_populates="historial", foreign_keys=[id_ticket])
    ticket_relacionado = db.relationship("Ticket", foreign_keys=[id_ticket_relacionado])
    usuario = db.relationship("Usuario")


class TicketPeriodoFueraServicio(db.Model):
    """Periodos en que el equipo estuvo fuera de servicio por el ticket (HU-08)."""
    __tablename__ = "ticket_periodos_fuera_servicio"

    id_periodo = db.Column(_BIGSERIAL, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    fecha_inicio = db.Column(db.DateTime, nullable=False, default=_ahora)
    fecha_fin = db.Column(db.DateTime)
    motivo = db.Column(db.Text, nullable=False)

    ticket = db.relationship("Ticket", back_populates="periodos_fuera_servicio")
    usuario = db.relationship("Usuario")


class TicketComentario(db.Model):
    """Comentario del seguimiento (HU-09). Ticket, autor y fecha no se pueden modificar y
    el comentario no se borra: el trigger `trg_proteger_comentario` lo exige en PostgreSQL y
    los eventos de abajo hacen lo mismo en cualquier motor."""
    __tablename__ = "ticket_comentarios"

    id_comentario = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"),
                              primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    comentario = db.Column(db.Text, nullable=False)
    fecha_creacion = db.Column(db.DateTime, nullable=False, default=_ahora)

    ticket = db.relationship("Ticket", back_populates="comentarios")
    usuario = db.relationship("Usuario")
    evidencias = db.relationship("TicketEvidencia", back_populates="comentario")


@event.listens_for(TicketComentario, "before_delete")
def _bloquear_borrado_comentario(mapper, connection, target):
    raise ValueError("Los comentarios no pueden eliminarse")


class RegistroExportacion(db.Model):
    """Cada exportación CSV del panel (HU-12): quién, cuándo, con qué filtros y cuántas filas."""
    __tablename__ = "registro_exportaciones"

    id_exportacion = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"),
                               primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    fecha = db.Column(db.DateTime, nullable=False, default=_ahora)
    formato = db.Column(db.String(10), nullable=False, default="CSV")
    filtros = db.Column(db.JSON().with_variant(JSONB, "postgresql"), nullable=False,
                        default=dict)
    filas = db.Column(db.Integer, nullable=False, default=0)

    usuario = db.relationship("Usuario")


@event.listens_for(TicketComentario, "before_update")
def _proteger_comentario(mapper, connection, target):
    estado = db.inspect(target)
    for campo, mensaje in (("id_ticket", "No se puede cambiar el ticket del comentario"),
                           ("id_usuario", "No se puede modificar el autor del comentario"),
                           ("fecha_creacion", "No se puede modificar la fecha del comentario")):
        if estado.attrs[campo].history.has_changes():
            raise ValueError(mensaje)


# HU-11: el historial es de solo inserción. En PostgreSQL lo exigen los triggers
# (trg_proteger_asignaciones, trg_proteger_historial_estados); estos eventos hacen
# lo mismo en cualquier motor para que ningún código de la aplicación los altere.
def _registro_inmutable(nombre):
    def rechazar(mapper, connection, target):
        raise ValueError(f"Los registros de {nombre} no pueden modificarse ni eliminarse")
    return rechazar


def _proteger_resolucion(mapper, connection, target):
    estado = db.inspect(target)
    if any(estado.attrs[columna.key].history.has_changes()
           for columna in TicketResolucion.__table__.columns):
        raise ValueError("Los registros de ticket_resoluciones no pueden modificarse")


for _modelo, _nombre in ((TicketHistorialEstado, "ticket_historial_estados"),
                         (TicketAsignacion, "ticket_asignaciones")):
    event.listen(_modelo, "before_update", _registro_inmutable(_nombre))
    event.listen(_modelo, "before_delete", _registro_inmutable(_nombre))

event.listen(TicketResolucion, "before_update", _proteger_resolucion)
event.listen(TicketResolucion, "before_delete", _registro_inmutable("ticket_resoluciones"))

# HU-12: la bitácora de exportaciones también es de solo inserción.
event.listen(RegistroExportacion, "before_update", _registro_inmutable("registro_exportaciones"))
event.listen(RegistroExportacion, "before_delete", _registro_inmutable("registro_exportaciones"))
