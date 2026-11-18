from datetime import datetime
from functools import wraps
from flask import (Blueprint, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from . import db
from .models import Usuario

bp = Blueprint("auth", __name__)

MENSAJE_ERROR = "Credenciales inválidas."


def login_required(vista):
    """Protege una ruta: sin sesión activa redirige al login."""
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if "id_usuario" not in session:
            return redirect(url_for("auth.login"))
        return vista(*args, **kwargs)
    return envoltura


def usuario_actual():
    """Devuelve el usuario activo de la sesión o responde 401."""
    id_usuario = session.get("id_usuario")
    usuario = db.session.get(Usuario, id_usuario) if id_usuario else None
    if not usuario or not usuario.estado:
        session.clear()
        abort(401)
    return usuario


def permiso_requerido(nombre_permiso):
    """Autoriza usando la asignación de permisos persistida para el rol."""
    def decorar(vista):
        @wraps(vista)
        def protegida(*args, **kwargs):
            usuario = usuario_actual()
            permisos = {permiso.nombre for permiso in usuario.rol.permisos}
            if nombre_permiso not in permisos:
                abort(403)
            return vista(*args, **kwargs)
        return protegida
    return decorar


_DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")


def _fecha_larga():
    hoy = datetime.now()
    return f"{_DIAS[hoy.weekday()]}, {hoy.day} de {_MESES[hoy.month - 1]} de {hoy.year}"


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        es_json = request.is_json
        datos = request.get_json(silent=True) or {} if es_json else request.form
        correo = str(datos.get("correo", "")).strip().lower()
        password = datos.get("contrasena", datos.get("password", "")) if es_json else datos.get("password", "")

        if not correo or not password:
            if es_json:
                return jsonify(error=MENSAJE_ERROR), 401
            flash("Ingresa tu correo y tu contraseña.")
            return render_template("login.html"), 400

        usuario = Usuario.query.filter_by(correo=correo).first()

        # Mismo mensaje si el correo no existe, la clave es incorrecta
        # o la cuenta está inactiva (criterios 2 y 3).
        if not usuario or not usuario.check_password(password) or not usuario.estado:
            if es_json:
                return jsonify(error=MENSAJE_ERROR), 401
            flash(MENSAJE_ERROR)
            return render_template("login.html"), 401

        session.clear()
        session["id_usuario"] = usuario.id_usuario
        if es_json:
            return jsonify(mensaje="Sesión iniciada", id_usuario=usuario.id_usuario), 200
        return redirect(url_for("auth.home"))

    return render_template("login.html")


@bp.post("/auth/login")
def api_login():
    return login()


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()  # criterio 4: se pierde el acceso
    return redirect(url_for("auth.login"))


@bp.route("/")
@login_required
def home():
    from .tickets import tickets_visibles  # import local: evita el ciclo auth <-> tickets

    usuario = usuario_actual()
    tickets = tickets_visibles(usuario)
    resumen = {
        "abiertos": sum(t.estado in ("Registrado", "Asignado") for t in tickets),
        "en_progreso": sum(t.estado in ("En_atencion", "En_espera") for t in tickets),
        "resueltos": sum(t.estado in ("Resuelto", "Cerrado") for t in tickets),
    }
    puede_crear = usuario.rol.nombre in ("Solicitante", "Administrador")
    return render_template("home.html", usuario=usuario, tickets=tickets,
                           recientes=tickets[:5], resumen=resumen, fecha_hoy=_fecha_larga(),
                           puede_crear=puede_crear)
