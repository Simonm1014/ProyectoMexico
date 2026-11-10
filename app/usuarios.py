"""Endpoints administrativos de la HU-03: usuarios y consulta de roles."""
import re

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from . import db
from .auth import permiso_requerido, usuario_actual
from .models import Rol, Usuario

bp = Blueprint("usuarios", __name__)
CORREO_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROL_ADMIN = "Administrador"
CAMPOS_EDITABLES = {"nombre", "apellido", "correo", "contrasena", "id_rol"}


def _serializar_usuario(usuario):
    return {
        "id_usuario": usuario.id_usuario,
        "nombre": usuario.nombre,
        "apellido": usuario.apellido,
        "correo": usuario.correo,
        "estado": usuario.estado,
        "id_rol": usuario.id_rol,
        "rol": usuario.rol.nombre,
        "fecha_creacion": usuario.fecha_creacion.isoformat() if usuario.fecha_creacion else None,
    }


def _validar(datos, creando):
    errores, limpio = {}, {}
    for campo, maximo in (("nombre", 100), ("apellido", 100)):
        if campo in datos or creando:
            valor = str(datos.get(campo, "")).strip()
            if not valor:
                errores[campo] = "Es obligatorio."
            elif len(valor) > maximo:
                errores[campo] = f"Máximo {maximo} caracteres."
            else:
                limpio[campo] = valor

    if "correo" in datos or creando:
        correo = str(datos.get("correo", "")).strip().lower()
        if not correo:
            errores["correo"] = "Es obligatorio."
        elif len(correo) > 150 or not CORREO_RE.fullmatch(correo):
            errores["correo"] = "Formato de correo inválido."
        else:
            limpio["correo"] = correo

    if "contrasena" in datos or creando:
        contrasena = datos.get("contrasena")
        if not isinstance(contrasena, str) or len(contrasena) < 8:
            errores["contrasena"] = "Debe tener al menos 8 caracteres."
        elif len(contrasena) > 128:
            errores["contrasena"] = "Máximo 128 caracteres."
        else:
            limpio["contrasena_hash"] = generate_password_hash(contrasena)

    if "id_rol" in datos or creando:
        id_rol = datos.get("id_rol")
        if not isinstance(id_rol, int) or isinstance(id_rol, bool):
            errores["id_rol"] = "Debe ser un identificador de rol válido."
        else:
            limpio["id_rol"] = id_rol

    if creando and "estado" in datos:
        if not isinstance(datos["estado"], bool):
            errores["estado"] = "Debe ser true o false."
        else:
            limpio["estado"] = datos["estado"]
    return limpio, errores


def _rol_existe(id_rol):
    return db.session.get(Rol, id_rol) is not None


def _usuario(id_usuario, bloquear=False):
    consulta = Usuario.query.filter_by(id_usuario=id_usuario)
    if bloquear:
        consulta = consulta.with_for_update()
    return consulta.first()


def _es_ultimo_admin_activo(id_usuario):
    admins = (Usuario.query.join(Rol)
              .filter(Rol.nombre == ROL_ADMIN, Usuario.estado.is_(True))
              .all())
    return len(admins) == 1 and admins[0].id_usuario == id_usuario


def _bloquear_gestion_admins():
    # Serializa los cambios de rol/estado para no poder desactivar a la vez
    # los dos últimos administradores en solicitudes concurrentes.
    Rol.query.filter_by(nombre=ROL_ADMIN).with_for_update().first()


def _error_validacion(errores):
    return jsonify(error="Datos inválidos.", detalles=errores), 400


@bp.get("/roles")
@permiso_requerido("gestionar_usuarios")
def listar_roles():
    roles = Rol.query.order_by(Rol.id_rol).all()
    return jsonify(roles=[{
        "id_rol": rol.id_rol,
        "nombre": rol.nombre,
        "descripcion": rol.descripcion,
        "permisos": sorted(permiso.nombre for permiso in rol.permisos),
    } for rol in roles])


@bp.get("/usuarios")
@permiso_requerido("gestionar_usuarios")
def listar_usuarios():
    consulta = Usuario.query
    estado = request.args.get("estado")
    if estado is not None:
        if estado.lower() not in ("true", "false"):
            return jsonify(error="estado debe ser true o false."), 400
        consulta = consulta.filter(Usuario.estado.is_(estado.lower() == "true"))
    id_rol = request.args.get("id_rol")
    if id_rol is not None:
        if not id_rol.isdecimal():
            return jsonify(error="id_rol inválido."), 400
        consulta = consulta.filter_by(id_rol=int(id_rol))
    usuarios = consulta.order_by(Usuario.id_usuario).all()
    return jsonify(usuarios=[_serializar_usuario(usuario) for usuario in usuarios])


@bp.get("/usuarios/<int:id_usuario>")
@permiso_requerido("gestionar_usuarios")
def ver_usuario(id_usuario):
    usuario = _usuario(id_usuario)
    if not usuario:
        return jsonify(error="Usuario no encontrado."), 404
    return jsonify(_serializar_usuario(usuario))


@bp.post("/usuarios")
@permiso_requerido("gestionar_usuarios")
def crear_usuario():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify(error="Se esperaba un cuerpo JSON."), 400
    limpio, errores = _validar(datos, creando=True)
    if errores:
        return _error_validacion(errores)
    if not _rol_existe(limpio["id_rol"]):
        return _error_validacion({"id_rol": "El rol no existe."})

    usuario = Usuario(**limpio)
    db.session.add(usuario)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Ya existe un usuario con ese correo."), 409
    return jsonify(_serializar_usuario(usuario)), 201


@bp.put("/usuarios/<int:id_usuario>")
@permiso_requerido("gestionar_usuarios")
def actualizar_usuario(id_usuario):
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify(error="Se esperaba un cuerpo JSON."), 400
    if "estado" in datos:
        return jsonify(error="Para activar o desactivar usa PATCH /usuarios/<id>/estado."), 400
    desconocidos = set(datos) - CAMPOS_EDITABLES
    if desconocidos:
        return jsonify(error=f"Campos no permitidos: {sorted(desconocidos)}"), 400
    if not datos:
        return jsonify(error="No hay campos para actualizar."), 400
    limpio, errores = _validar(datos, creando=False)
    if errores:
        return _error_validacion(errores)

    _bloquear_gestion_admins()
    usuario = _usuario(id_usuario, bloquear=True)
    if not usuario:
        return jsonify(error="Usuario no encontrado."), 404
    if "id_rol" in limpio:
        rol_nuevo = db.session.get(Rol, limpio["id_rol"])
        if not rol_nuevo:
            return _error_validacion({"id_rol": "El rol no existe."})
        if (usuario.rol.nombre == ROL_ADMIN and rol_nuevo.nombre != ROL_ADMIN
                and usuario.estado and _es_ultimo_admin_activo(id_usuario)):
            return jsonify(error="No se puede quitar el rol al último administrador activo."), 409

    for campo, valor in limpio.items():
        setattr(usuario, campo, valor)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Ya existe un usuario con ese correo."), 409
    return jsonify(_serializar_usuario(usuario))


@bp.patch("/usuarios/<int:id_usuario>/estado")
@permiso_requerido("gestionar_usuarios")
def cambiar_estado(id_usuario):
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict) or not isinstance(datos.get("estado"), bool):
        return jsonify(error='Se esperaba {"estado": true|false}.'), 400
    _bloquear_gestion_admins()
    usuario = _usuario(id_usuario, bloquear=True)
    if not usuario:
        return jsonify(error="Usuario no encontrado."), 404
    estado = datos["estado"]
    if not estado and usuario.estado:
        if usuario.id_usuario == usuario_actual().id_usuario:
            return jsonify(error="No puedes desactivar tu propia cuenta."), 409
        if usuario.rol.nombre == ROL_ADMIN and _es_ultimo_admin_activo(id_usuario):
            return jsonify(error="No se puede desactivar al último administrador activo."), 409
    usuario.estado = estado
    db.session.commit()
    return jsonify(_serializar_usuario(usuario))
