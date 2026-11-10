from datetime import datetime, timezone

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
    titulo = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    estado = db.Column(db.String(30), nullable=False, default="Abierto")
    fecha_creacion = db.Column(
        db.DateTime, nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    creado_por = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), nullable=False)
    creador = db.relationship("Usuario", foreign_keys=[creado_por])
    participantes = db.relationship("TicketParticipante", cascade="all, delete-orphan")


class TicketParticipante(db.Model):
    __tablename__ = "ticket_participantes"

    id_ticket = db.Column(db.Integer, db.ForeignKey("tickets.id_ticket"), primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey("usuarios.id_usuario"), primary_key=True)
    tipo_participacion = db.Column(db.String(30), nullable=False)
    usuario = db.relationship("Usuario")
