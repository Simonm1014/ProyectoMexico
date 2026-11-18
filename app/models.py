from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text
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
    estado = db.Column(db.String(30), nullable=False, default="Abierto")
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


class TicketEvidencia(db.Model):
    """Archivo adjunto. `nombre_archivo` es el nombre original que ve el usuario y
    `ruta_archivo` el nombre aleatorio con el que se guarda fuera de static/."""
    __tablename__ = "ticket_evidencias"

    id_evidencia = db.Column(db.Integer, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    nombre_archivo = db.Column(db.String(255), nullable=False)
    ruta_archivo = db.Column(db.String(500), nullable=False)
    tipo_mime = db.Column(db.String(100))
    tamano_bytes = db.Column(db.BigInteger, nullable=False)
    fecha_subida = db.Column(db.DateTime, default=_ahora)

    ticket = db.relationship("Ticket", back_populates="evidencias")
    usuario = db.relationship("Usuario")


class TicketParticipante(db.Model):
    __tablename__ = "ticket_participantes"

    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), primary_key=True)
    tipo_participacion = db.Column(db.String(30), nullable=False)
    usuario = db.relationship("Usuario")


class TicketAsignacion(db.Model):
    """Historial de asignaciones (extensión de HU-07 sobre el esquema del Sprint 2)."""
    __tablename__ = "ticket_asignaciones"

    id_asignacion = db.Column(db.Integer, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    responsable_anterior_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"))
    responsable_nuevo_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    realizado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    motivo = db.Column(db.String(500))
    fecha_creacion = db.Column(db.DateTime, nullable=False, default=_ahora)
    ticket = db.relationship("Ticket", back_populates="asignaciones")
    responsable_anterior = db.relationship("Usuario", foreign_keys=[responsable_anterior_id])
    responsable_nuevo = db.relationship("Usuario", foreign_keys=[responsable_nuevo_id])
    realizado_por = db.relationship("Usuario", foreign_keys=[realizado_por_id])
