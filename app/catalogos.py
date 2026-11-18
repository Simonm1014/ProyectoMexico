"""Catálogos del MVP y consulta/mantenimiento de inventario."""
from functools import wraps

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from . import db
from .auth import login_required, permiso_requerido, usuario_actual
from .models import Area, CategoriaEquipo, Equipo, Prioridad, Ticket, TipoSolicitud
from .paginacion import paginar

bp = Blueprint("catalogos", __name__)
UNIDADES_PREVENTIVO = ("Dias", "Semanas", "Meses")
CATALOGOS = {
    "areas": (Area, "id_area"),
    "categorias": (CategoriaEquipo, "id_categoria"),
    "tipos": (TipoSolicitud, "id_tipo"),
    "prioridades": (Prioridad, "id_prioridad"),
}
ETIQUETAS = {"areas": "Áreas", "categorias": "Categorías",
             "tipos": "Tipos de solicitud", "prioridades": "Prioridades"}
SINGULARES = {"areas": "área", "categorias": "categoría",
              "tipos": "tipo de solicitud", "prioridades": "prioridad"}


def _quiere_json():
    """Los clientes de API piden JSON; los navegadores reciben las páginas HTML."""
    return request.is_json or request.accept_mimetypes.best == "application/json"


def _datos():
    return request.get_json(silent=True) or {} if request.is_json else request.form


def _es_admin():
    return any(p.nombre == "gestionar_catalogos" for p in usuario_actual().rol.permisos)


def _responder_ok(mensaje, datos, status=200, destino=None):
    if request.is_json:
        return jsonify(mensaje=mensaje, datos=datos), status
    flash(mensaje)
    return redirect(destino or url_for("catalogos.admin" if _es_admin() else "catalogos.buscar_equipos"))


def _error(mensaje, status=400, detalles=None, destino=None):
    if request.is_json:
        payload = {"error": mensaje}
        if detalles:
            payload["detalles"] = detalles
        return jsonify(payload), status
    flash(mensaje)
    return redirect(destino or request.referrer or url_for("catalogos.admin"))


def _leer_bool(valor):
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str) and valor.lower() in ("true", "false"):
        return valor.lower() == "true"
    return None


def _incluir_inactivos():
    solicitado = request.args.get("incluir_inactivos", "false").lower() == "true"
    if solicitado and not _es_admin():
        abort(403)
    return solicitado


def _area_categoria_activa(id_area, id_categoria):
    area = db.session.get(Area, id_area)
    categoria = db.session.get(CategoriaEquipo, id_categoria)
    if not area or not area.estado or not categoria or not categoria.estado:
        return None, None
    return area, categoria


def serializar_equipo(equipo):
    return {
        "id_equipo": equipo.id_equipo,
        "codigo": equipo.codigo,
        "nombre": equipo.nombre,
        "descripcion": equipo.descripcion,
        "marca": equipo.marca,
        "modelo": equipo.modelo,
        "numero_serie": equipo.numero_serie,
        "ubicacion": equipo.ubicacion,
        "id_area": equipo.id_area,
        "area": equipo.area.nombre,
        "id_categoria": equipo.id_categoria,
        "categoria": equipo.categoria.nombre,
        "estado": equipo.estado,
        "requiere_preventivo": equipo.requiere_preventivo,
        "periodicidad_valor": equipo.periodicidad_valor,
        "periodicidad_unidad": equipo.periodicidad_unidad,
        "fecha_registro": equipo.fecha_registro.isoformat() if equipo.fecha_registro else None,
    }


def _filtro_equipos(consulta):
    termino = request.args.get("q", "").strip()
    if termino:
        patron = f"%{termino}%"
        consulta = consulta.filter(or_(
            Equipo.codigo.ilike(patron), Equipo.nombre.ilike(patron),
            Equipo.marca.ilike(patron), Equipo.modelo.ilike(patron),
            Equipo.numero_serie.ilike(patron), Equipo.ubicacion.ilike(patron),
        ))
    return consulta


@bp.get("/inventario")
@login_required
@permiso_requerido("consultar_equipos")
def inventario():
    return redirect(url_for("catalogos.buscar_equipos", **request.args))


@bp.get("/equipos")
@login_required
@permiso_requerido("consultar_equipos")
def buscar_equipos():
    if _quiere_json():
        incluir = _incluir_inactivos()
        consulta = Equipo.query.join(Area).join(CategoriaEquipo)
        if not incluir:
            consulta = consulta.filter(
                Equipo.estado.is_(True), Area.estado.is_(True), CategoriaEquipo.estado.is_(True)
            )
        consulta = _filtro_equipos(consulta)
        for param, columna in (("id_area", Equipo.id_area), ("id_categoria", Equipo.id_categoria)):
            valor = request.args.get(param)
            if valor:
                if not valor.isdecimal():
                    return jsonify(error=f"{param} inválido."), 400
                consulta = consulta.filter(columna == int(valor))
        return jsonify(equipos=[serializar_equipo(e) for e in consulta.order_by(Equipo.codigo).all()])

    usuario = usuario_actual()
    admin = _es_admin()
    base = Equipo.query.join(Area).join(CategoriaEquipo)
    if not admin:  # quien no administra solo ve equipos activos y completos
        base = base.filter(Equipo.estado.is_(True), Area.estado.is_(True),
                           CategoriaEquipo.estado.is_(True))
    activo = request.args.get("activo", "1")
    consulta = _filtro_equipos(base)
    if activo == "1" or not admin:
        consulta = consulta.filter(Equipo.estado.is_(True))
    elif activo == "0":
        consulta = consulta.filter(Equipo.estado.is_(False))
    id_area = _entero(request.args.get("area"))
    id_categoria = _entero(request.args.get("categoria"))
    if id_area:
        consulta = consulta.filter(Equipo.id_area == id_area)
    if id_categoria:
        consulta = consulta.filter(Equipo.id_categoria == id_categoria)
    equipos = consulta.order_by(Equipo.codigo).all()
    pagina, paginacion = paginar(equipos, "catalogos.buscar_equipos", por_pagina=15)
    todos = base.all()
    resumen = {"total": len(todos),
               "activos": sum(e.estado for e in todos),
               "preventivos": sum(bool(e.requiere_preventivo) for e in todos)}
    return render_template("equipos.html", usuario=usuario, equipos=pagina,
                           paginacion=paginacion, resumen=resumen, puede_admin=admin,
                           areas=Area.query.filter_by(estado=True).order_by(Area.nombre).all(),
                           categorias=CategoriaEquipo.query.filter_by(estado=True)
                           .order_by(CategoriaEquipo.nombre).all(),
                           filtros={"q": request.args.get("q", ""), "area": id_area,
                                    "categoria": id_categoria, "activo": activo})


def _equipo_visible(id_equipo):
    equipo = db.session.get(Equipo, id_equipo)
    if not equipo:
        abort(404)
    if not equipo.estado or not equipo.area.estado or not equipo.categoria.estado:
        if not _es_admin():
            abort(404)
    return equipo


@bp.get("/equipos/<int:id_equipo>")
@login_required
@permiso_requerido("consultar_equipos")
def ver_equipo(id_equipo):
    equipo = _equipo_visible(id_equipo)
    if _quiere_json():
        return jsonify(equipo=serializar_equipo(equipo))
    return render_template("equipo_detalle.html", usuario=usuario_actual(), equipo=equipo,
                           puede_admin=_es_admin())


def _formulario_equipo(equipo=None, form=None, errores=None, status=200):
    form = form or ({
        "codigo": equipo.codigo, "nombre": equipo.nombre,
        "descripcion": equipo.descripcion or "", "marca": equipo.marca or "",
        "modelo": equipo.modelo or "", "numero_serie": equipo.numero_serie or "",
        "ubicacion": equipo.ubicacion or "", "id_area": equipo.id_area,
        "id_categoria": equipo.id_categoria,
        "requiere_preventivo": "true" if equipo.requiere_preventivo else "false",
        "periodicidad_valor": equipo.periodicidad_valor or "",
        "periodicidad_unidad": equipo.periodicidad_unidad or "",
    } if equipo else {"requiere_preventivo": "false"})
    areas = Area.query.filter_by(estado=True).order_by(Area.nombre).all()
    categorias = CategoriaEquipo.query.filter_by(estado=True).order_by(CategoriaEquipo.nombre).all()
    return render_template("equipo_form.html", usuario=usuario_actual(), equipo=equipo,
                           form=form, errores=errores or {}, areas=areas,
                           categorias=categorias, unidades=UNIDADES_PREVENTIVO), status


@bp.get("/equipos/nuevo")
@login_required
@permiso_requerido("gestionar_catalogos")
def equipo_nuevo():
    return _formulario_equipo()


@bp.get("/equipos/<int:id_equipo>/editar")
@login_required
@permiso_requerido("gestionar_catalogos")
def equipo_editar(id_equipo):
    equipo = db.session.get(Equipo, id_equipo)
    if not equipo:
        abort(404)
    return _formulario_equipo(equipo)


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _referencias(clave):
    """Cuántos registros usan cada valor (para mostrar el uso en equipos/tickets)."""
    if clave == "areas":
        columna, modelo = Equipo.id_area, Equipo
    elif clave == "categorias":
        columna, modelo = Equipo.id_categoria, Equipo
    elif clave == "tipos":
        columna, modelo = Ticket.id_tipo, Ticket
    else:
        columna, modelo = Ticket.id_prioridad, Ticket
    return dict(db.session.query(columna, func.count()).select_from(modelo)
                .filter(columna.isnot(None)).group_by(columna).all())


@bp.route("/catalogos", methods=["GET"])
@login_required
@permiso_requerido("gestionar_catalogos")
def admin():
    clave = request.args.get("tipo", "areas")
    if clave not in CATALOGOS:
        clave = "areas"
    modelo, id_columna = CATALOGOS[clave]
    consulta = modelo.query
    termino = request.args.get("q", "").strip()
    if termino:
        patron = f"%{termino}%"
        consulta = consulta.filter(or_(modelo.nombre.ilike(patron), modelo.descripcion.ilike(patron)))
    activo = request.args.get("activo", "")
    if activo in ("0", "1"):
        consulta = consulta.filter(modelo.estado.is_(activo == "1"))
    orden = modelo.nivel if modelo is Prioridad else modelo.nombre
    filas = consulta.order_by(orden).all()
    usos = _referencias(clave)
    items = [{"id": getattr(f, id_columna), "nombre": f.nombre, "descripcion": f.descripcion,
              "activo": f.estado, "referencias": usos.get(getattr(f, id_columna), 0),
              "nivel": getattr(f, "nivel", None)} for f in filas]
    pagina, paginacion = paginar(items, "catalogos.admin", por_pagina=10, tipo=clave)
    conteos = {k: m.query.count() for k, (m, _) in CATALOGOS.items()}
    return render_template("catalogos.html", usuario=usuario_actual(), tipo_activo=clave,
                           etiquetas=ETIQUETAS, catalogos=pagina, conteos=conteos,
                           paginacion=paginacion, filtros={"q": termino, "activo": activo},
                           singular=SINGULARES[clave])


@bp.get("/catalogos/<string:clave>/nuevo")
@login_required
@permiso_requerido("gestionar_catalogos")
def catalogo_nuevo(clave):
    if clave not in CATALOGOS:
        abort(404)
    return render_template("catalogo_form.html", usuario=usuario_actual(), clave=clave,
                           etiqueta=ETIQUETAS[clave], singular=SINGULARES[clave], item=None)


@bp.get("/catalogos/<string:clave>/<int:id_fila>/editar")
@login_required
@permiso_requerido("gestionar_catalogos")
def catalogo_editar(clave, id_fila):
    if clave not in CATALOGOS:
        abort(404)
    item = db.session.get(CATALOGOS[clave][0], id_fila)
    if not item:
        abort(404)
    return render_template("catalogo_form.html", usuario=usuario_actual(), clave=clave,
                           etiqueta=ETIQUETAS[clave], singular=SINGULARES[clave], item=item)


def _listar_catalogo(modelo):
    incluir = _incluir_inactivos()
    consulta = modelo.query
    if hasattr(modelo, "estado") and not incluir:
        consulta = consulta.filter(modelo.estado.is_(True))
    orden = modelo.nivel if modelo is Prioridad else modelo.nombre
    filas = consulta.order_by(orden).all()
    clave = CATALOGOS[next(k for k, v in CATALOGOS.items() if v[0] is modelo)][1]
    resultado = []
    for fila in filas:
        item = {clave: getattr(fila, clave), "nombre": fila.nombre,
                "descripcion": fila.descripcion, "estado": fila.estado}
        if modelo is Prioridad:
            item["nivel"] = fila.nivel
        resultado.append(item)
    return jsonify(datos=resultado)


@bp.get("/catalogos/areas")
@login_required
@permiso_requerido("consultar_equipos")
def listar_areas():
    return _listar_catalogo(Area)


@bp.get("/catalogos/categorias")
@login_required
@permiso_requerido("consultar_equipos")
def listar_categorias():
    return _listar_catalogo(CategoriaEquipo)


@bp.get("/catalogos/tipos")
@login_required
@permiso_requerido("consultar_equipos")
def listar_tipos():
    return _listar_catalogo(TipoSolicitud)


@bp.get("/catalogos/prioridades")
@login_required
@permiso_requerido("consultar_equipos")
def listar_prioridades():
    return _listar_catalogo(Prioridad)


def _guardar_catalogo(clave, id_fila=None):
    modelo, id_columna = CATALOGOS[clave]
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    descripcion = str(datos.get("descripcion", "")).strip() or None
    if not nombre or len(nombre) > 100:
        return _error("El nombre es obligatorio y admite hasta 100 caracteres.", destino=request.referrer)
    item = db.session.get(modelo, id_fila) if id_fila else modelo()
    if id_fila and not item:
        return _error("Elemento de catálogo no encontrado.", 404)
    item.nombre = nombre
    item.descripcion = descripcion
    if modelo is Prioridad:
        try:
            nivel = int(datos.get("nivel", item.nivel or 0))
        except (TypeError, ValueError):
            return _error("El nivel debe ser un entero positivo.")
        if nivel < 1:
            return _error("El nivel debe ser un entero positivo.")
        item.nivel = nivel
    db.session.add(item)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _error("Ya existe un elemento con ese nombre o nivel.", 409)
    return _responder_ok("Catálogo guardado.", {"id": getattr(item, id_columna), "nombre": item.nombre},
                         201 if not id_fila else 200,
                         destino=url_for("catalogos.admin", tipo=clave))


@bp.post("/catalogos/areas")
@login_required
@permiso_requerido("gestionar_catalogos")
def crear_area():
    return _guardar_catalogo("areas")


@bp.post("/catalogos/categorias")
@login_required
@permiso_requerido("gestionar_catalogos")
def crear_categoria():
    return _guardar_catalogo("categorias")


@bp.post("/catalogos/tipos")
@login_required
@permiso_requerido("gestionar_catalogos")
def crear_tipo():
    return _guardar_catalogo("tipos")


@bp.post("/catalogos/prioridades")
@login_required
@permiso_requerido("gestionar_catalogos")
def crear_prioridad():
    return _guardar_catalogo("prioridades")


@bp.route("/catalogos/<string:clave>/<int:id_fila>", methods=["POST", "PUT"])
@login_required
@permiso_requerido("gestionar_catalogos")
def actualizar_catalogo(clave, id_fila):
    if clave not in CATALOGOS:
        abort(404)
    return _guardar_catalogo(clave, id_fila)


@bp.route("/catalogos/<string:clave>/<int:id_fila>/estado", methods=["POST", "PATCH"])
@login_required
@permiso_requerido("gestionar_catalogos")
def cambiar_estado_catalogo(clave, id_fila):
    if clave not in CATALOGOS:
        abort(404)
    modelo, _ = CATALOGOS[clave]
    item = db.session.get(modelo, id_fila)
    if not item:
        return _error("Elemento de catálogo no encontrado.", 404)
    estado = _leer_bool(_datos().get("estado"))
    if estado is None:
        return _error("estado debe ser true o false.")
    if not estado and modelo is Area and Equipo.query.filter_by(id_area=id_fila, estado=True).first():
        return _error("Desactiva primero los equipos activos del área.", 409)
    if (not estado and modelo is CategoriaEquipo
            and Equipo.query.filter_by(id_categoria=id_fila, estado=True).first()):
        return _error("Desactiva primero los equipos activos de la categoría.", 409)
    item.estado = estado
    db.session.commit()
    return _responder_ok("Estado actualizado.", {"estado": item.estado},
                         destino=url_for("catalogos.admin", tipo=clave))


def _validar_equipo(datos, equipo=None):
    valores = {}
    campos_texto = {
        "codigo": (100, True), "nombre": (150, True), "descripcion": (None, False),
        "marca": (100, False), "modelo": (100, False),
        "numero_serie": (150, False), "ubicacion": (150, False),
    }
    errores = {}
    for campo, (maximo, obligatorio) in campos_texto.items():
        if campo in datos or (equipo is None and obligatorio):
            valor = str(datos.get(campo, "")).strip()
            if obligatorio and not valor:
                errores[campo] = "Es obligatorio."
            elif maximo and len(valor) > maximo:
                errores[campo] = f"Máximo {maximo} caracteres."
            else:
                valores[campo] = valor or None

    for campo in ("id_area", "id_categoria"):
        if campo in datos or equipo is None:
            try:
                valores[campo] = int(datos.get(campo, ""))
            except (TypeError, ValueError):
                errores[campo] = "Selecciona un valor válido."
    if "requiere_preventivo" in datos or equipo is None:
        requiere = _leer_bool(datos.get("requiere_preventivo", False))
        if requiere is None:
            errores["requiere_preventivo"] = "Debe ser true o false."
        else:
            valores["requiere_preventivo"] = requiere
    else:
        requiere = equipo.requiere_preventivo

    if requiere:
        try:
            periodicidad = int(datos.get("periodicidad_valor", equipo.periodicidad_valor if equipo else 0))
        except (TypeError, ValueError):
            periodicidad = 0
        unidad = str(datos.get("periodicidad_unidad", equipo.periodicidad_unidad if equipo else ""))
        if periodicidad < 1:
            errores["periodicidad_valor"] = "Debe ser un entero positivo."
        if unidad not in UNIDADES_PREVENTIVO:
            errores["periodicidad_unidad"] = "Elige Dias, Semanas o Meses."
        valores["periodicidad_valor"] = periodicidad
        valores["periodicidad_unidad"] = unidad
    else:
        valores["periodicidad_valor"] = None
        valores["periodicidad_unidad"] = None

    if not errores and ("id_area" in valores or "id_categoria" in valores):
        id_area = valores.get("id_area", equipo.id_area if equipo else None)
        id_categoria = valores.get("id_categoria", equipo.id_categoria if equipo else None)
        if not _area_categoria_activa(id_area, id_categoria)[0]:
            errores["id_area"] = "El área y la categoría deben estar activas."
    return valores, errores


@bp.post("/equipos")
@login_required
@permiso_requerido("gestionar_catalogos")
def crear_equipo():
    datos = _datos()
    valores, errores = _validar_equipo(datos)
    if errores:
        if not request.is_json:
            return _formulario_equipo(form=datos, errores=errores, status=400)
        return _error("Datos de equipo inválidos.", 400, errores)
    equipo = Equipo(**valores)
    db.session.add(equipo)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if not request.is_json:
            return _formulario_equipo(form=datos, errores={"codigo": "Ya existe un equipo con ese código."},
                                      status=409)
        return _error("Ya existe un equipo con ese código.", 409)
    return _responder_ok("Equipo registrado.", serializar_equipo(equipo), 201,
                         destino=url_for("catalogos.ver_equipo", id_equipo=equipo.id_equipo))


@bp.route("/equipos/<int:id_equipo>", methods=["POST", "PUT"])
@login_required
@permiso_requerido("gestionar_catalogos")
def actualizar_equipo(id_equipo):
    equipo = db.session.get(Equipo, id_equipo)
    if not equipo:
        return _error("Equipo no encontrado.", 404)
    datos = _datos()
    valores, errores = _validar_equipo(datos, equipo)
    if errores:
        if not request.is_json:
            return _formulario_equipo(equipo, form=datos, errores=errores, status=400)
        return _error("Datos de equipo inválidos.", 400, errores)
    for campo, valor in valores.items():
        setattr(equipo, campo, valor)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if not request.is_json:
            return _formulario_equipo(equipo, form=datos,
                                      errores={"codigo": "Ya existe un equipo con ese código."}, status=409)
        return _error("Ya existe un equipo con ese código.", 409)
    return _responder_ok("Equipo actualizado.", serializar_equipo(equipo),
                         destino=url_for("catalogos.ver_equipo", id_equipo=equipo.id_equipo))


@bp.route("/equipos/<int:id_equipo>/estado", methods=["POST", "PATCH"])
@login_required
@permiso_requerido("gestionar_catalogos")
def cambiar_estado_equipo(id_equipo):
    equipo = db.session.get(Equipo, id_equipo)
    if not equipo:
        return _error("Equipo no encontrado.", 404)
    estado = _leer_bool(_datos().get("estado"))
    if estado is None:
        return _error("estado debe ser true o false.")
    if estado and not _area_categoria_activa(equipo.id_area, equipo.id_categoria)[0]:
        return _error("No se puede activar un equipo con área o categoría inactiva.", 409,
                      destino=url_for("catalogos.ver_equipo", id_equipo=equipo.id_equipo))
    equipo.estado = estado
    db.session.commit()
    return _responder_ok("Estado actualizado.", serializar_equipo(equipo),
                         destino=url_for("catalogos.ver_equipo", id_equipo=equipo.id_equipo))
