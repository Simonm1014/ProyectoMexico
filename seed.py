from app import create_app, db
from app.models import Area, CategoriaEquipo, Equipo, Rol, Usuario

app = create_app()

# (nombre, apellido, correo, activo, rol)
DATOS = [
    ("Ana", "Activa", "activo@test.com", True, "Solicitante"),
    ("Ivan", "Inactivo", "inactivo@test.com", False, "Solicitante"),
    ("Admin", "Sistema", "admin@test.com", True, "Administrador"),
    ("Rosa", "Responsable", "responsable@test.com", True, "Responsable"),
    ("Rasa", "Responsable", "2responsable@test.com", True, "Responsable"),
    ("Sara", "Solicitante", "solicitante@test.com", True, "Solicitante"),
    ("Rafael", "Retirado", "retirado@test.com", False, "Responsable"),
]

# (código, nombre, área, categoría, ubicación). Áreas y categorías vienen del catálogo
# que carga schema.sql.
EQUIPOS = [
    ("EQ-001", "Bomba de agua", "Mantenimiento", "Maquinaria", "Cuarto de máquinas"),
    ("EQ-002", "Aire acondicionado", "Administracion", "Maquinaria", "Edificio principal"),
    ("EQ-003", "Tablero eléctrico", "Mantenimiento", "Maquinaria", "Planta baja"),
    ("EQ-004", "Elevador", "Administracion", "Maquinaria", "Edificio principal"),
    ("EQ-005", "Servidor de archivos", "Sistemas", "Computadores", "Sala de servidores"),
]

with app.app_context():
    roles = {r.nombre: r for r in Rol.query.all()}
    if not roles:
        raise SystemExit("Ejecuta primero schema.sql: faltan los roles.")
    areas = {a.nombre: a for a in Area.query.all()}
    categorias = {c.nombre: c for c in CategoriaEquipo.query.all()}
    if not areas or not categorias:
        raise SystemExit("Ejecuta primero schema.sql: faltan las áreas y categorías.")

    for nombre, apellido, correo, estado, rol in DATOS:
        if not Usuario.query.filter_by(correo=correo).first():
            u = Usuario(nombre=nombre, apellido=apellido, correo=correo,
                        estado=estado, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
    for codigo, nombre, area, categoria, ubicacion in EQUIPOS:
        if not Equipo.query.filter_by(codigo=codigo).first():
            db.session.add(Equipo(codigo=codigo, nombre=nombre, ubicacion=ubicacion,
                                  area=areas[area], categoria=categorias[categoria],
                                  estado=True))
    db.session.commit()
    print("Usuarios y equipos de demostración listos.")
