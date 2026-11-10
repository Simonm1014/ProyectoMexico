from app import create_app, db
from app.models import Usuario, Rol

app = create_app()

# (nombre, apellido, correo, activo, rol)
DATOS = [
    ("Ana", "Activa", "activo@test.com", True, "Solicitante"),
    ("Ivan", "Inactivo", "inactivo@test.com", False, "Solicitante"),
    ("Admin", "Sistema", "admin@test.com", True, "Administrador"),
    ("Rosa", "Responsable", "responsable@test.com", True, "Responsable"),
    ("Sara", "Solicitante", "solicitante@test.com", True, "Solicitante"),
    ("Rafael", "Retirado", "retirado@test.com", False, "Responsable"),
]

with app.app_context():
    roles = {r.nombre: r for r in Rol.query.all()}
    if not roles:
        raise SystemExit("Ejecuta primero schema.sql: faltan los roles.")

    for nombre, apellido, correo, estado, rol in DATOS:
        if not Usuario.query.filter_by(correo=correo).first():
            u = Usuario(nombre=nombre, apellido=apellido, correo=correo,
                        estado=estado, id_rol=roles[rol].id_rol)
            u.set_password("Clave123")
            db.session.add(u)
    db.session.commit()
    print("Usuarios de prueba listos.")
