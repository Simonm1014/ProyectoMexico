from datetime import datetime, timezone
from uuid import uuid4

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


class Ticket(db.Model):
    __tablename__ = "tickets"

    id_ticket = db.Column(db.Integer, primary_key=True)
    folio = db.Column(db.String(40), nullable=False, unique=True,
                       default=lambda: f"MT-{uuid4().hex.upper()}")
    titulo = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    detectado_por = db.Column(db.String(100))
    prioridad = db.Column(db.String(20))
    categoria = db.Column(db.String(30))
    tipo_solicitud = db.Column(db.String(30))
    estado = db.Column(db.String(30), nullable=False, default="Abierto")
    fecha_creacion = db.Column(
        db.DateTime, nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    creado_por = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    id_equipo = db.Column(db.Integer, db.ForeignKey("equipos.id_equipo"))
    creador = db.relationship("Usuario", foreign_keys=[creado_por])
    equipo = db.relationship("Equipo")
    participantes = db.relationship("TicketParticipante", cascade="all, delete-orphan")
    evidencias = db.relationship("TicketAdjunto", back_populates="ticket",
                                cascade="all, delete-orphan")
    asignaciones = db.relationship("TicketAsignacion", back_populates="ticket",
                                   cascade="all, delete-orphan",
                                   order_by="TicketAsignacion.fecha_creacion.desc()")


class Equipo(db.Model):
    __tablename__ = "equipos"

    id_equipo = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), nullable=False, unique=True)
    nombre = db.Column(db.String(120), nullable=False)
    area = db.Column(db.String(100), nullable=False)
    ubicacion = db.Column(db.String(150), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)


class TicketAdjunto(db.Model):
    __tablename__ = "ticket_adjuntos"

    id_adjunto = db.Column(db.Integer, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    nombre_original = db.Column(db.String(255), nullable=False)
    nombre_archivo = db.Column(db.String(80), nullable=False, unique=True)
    tipo_mime = db.Column(db.String(40), nullable=False)
    tamano = db.Column(db.Integer, nullable=False)
    fecha_creacion = db.Column(
        db.DateTime, nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    ticket = db.relationship("Ticket", back_populates="evidencias")


class TicketParticipante(db.Model):
    __tablename__ = "ticket_participantes"

    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), primary_key=True)
    tipo_participacion = db.Column(db.String(30), nullable=False)
    usuario = db.relationship("Usuario")


class TicketAsignacion(db.Model):
    __tablename__ = "ticket_asignaciones"

    id_asignacion = db.Column(db.Integer, primary_key=True)
    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), nullable=False)
    responsable_anterior_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"))
    responsable_nuevo_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    realizado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    motivo = db.Column(db.String(500))
    fecha_creacion = db.Column(
        db.DateTime, nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    ticket = db.relationship("Ticket", back_populates="asignaciones")
    responsable_anterior = db.relationship("Usuario", foreign_keys=[responsable_anterior_id])
    responsable_nuevo = db.relationship("Usuario", foreign_keys=[responsable_nuevo_id])
    realizado_por = db.relationship("Usuario", foreign_keys=[realizado_por_id])
