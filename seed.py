from datetime import timedelta

from sqlalchemy import text

from app import create_app, db, estados as est
from app.models import (Area, CategoriaEquipo, Equipo, Prioridad, Rol, Ticket,
                        TicketComentario, TicketParticipante, Usuario)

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

# (título, equipo, prioridad, solicitante, responsable, pasos). Cada paso es
# (estado destino, motivo). Sin responsable el ticket se queda en Registrado.
TICKETS = [
    ("Fuga en la bomba de agua", "EQ-001", "Alta", "solicitante@test.com", "responsable@test.com",
     [("En_atencion", None)]),
    ("Aire acondicionado sin enfriar", "EQ-002", "Media", "solicitante@test.com", "2responsable@test.com",
     [("En_atencion", None), ("En_espera", "Esperando repuesto del compresor")]),
    ("Tablero eléctrico con chispas", "EQ-003", "Critica", "activo@test.com", "responsable@test.com",
     []),
    ("Elevador detenido en el piso 2", "EQ-004", "Alta", "activo@test.com", "2responsable@test.com",
     [("En_atencion", None), ("Resuelto", None)]),
    ("Servidor de archivos lento", "EQ-005", "Baja", "solicitante@test.com", None, []),
]


def registrar_resolucion_demo(ticket, responsable):
    """Desde el Sprint 4 (HU-10) la base exige una resolución antes de pasar a Resuelto."""
    if not est.es_postgres():
        return
    est.contexto_bd(responsable)
    db.session.execute(text(
        "INSERT INTO ticket_resoluciones (id_ticket, id_usuario, tipo_resolucion, diagnostico,"
        " solucion, actividades_realizadas, pruebas_realizadas, costo_mano_obra, costo_repuestos)"
        " VALUES (:t, :u, 'Con_solucion', :d, :s, :a, :p, 120000, 45000)"),
        {"t": ticket.id_ticket, "u": responsable.id_usuario,
         "d": "Sensor de puerta desalineado.", "s": "Se alineó y ajustó el sensor de puerta.",
         "a": "Inspección del tablero y del sensor.", "p": "Diez ciclos de subida y bajada sin fallas."})


def crear_tickets_demo():
    """Tickets de demostración creados con la misma lógica que la aplicación."""
    if Ticket.query.count():
        return
    usuarios = {u.correo: u for u in Usuario.query.all()}
    equipos = {e.codigo: e for e in Equipo.query.all()}
    prioridades = {p.nombre: p for p in Prioridad.query.all()}
    for titulo, codigo, prioridad, sol, resp, pasos in TICKETS:
        solicitante = usuarios[sol]
        responsable = usuarios[resp] if resp else None
        est.contexto_bd(solicitante)
        ticket = Ticket(titulo=titulo, descripcion=f"{titulo}. Reportado para pruebas.",
                        creador=solicitante, solicitante=solicitante,
                        detectado_por=solicitante, equipo=equipos[codigo],
                        prioridad=prioridades[prioridad], responsable=responsable)
        db.session.add(ticket)
        db.session.flush()
        db.session.add(TicketParticipante(id_ticket=ticket.id_ticket,
                                          id_usuario=solicitante.id_usuario,
                                          tipo_participacion="Solicitante"))
        est.registrar_estado_inicial(ticket, solicitante)
        if responsable:
            db.session.add(TicketParticipante(id_ticket=ticket.id_ticket,
                                              id_usuario=responsable.id_usuario,
                                              tipo_participacion="Responsable"))
            est.registrar_asignacion(ticket, responsable, None, solicitante, None)
            est.cambiar_estado(ticket, "Asignado", solicitante, "Responsable asignado al registrar")
        db.session.commit()
        for destino, motivo in pasos:
            if destino == "Resuelto":
                registrar_resolucion_demo(ticket, responsable)
            est.cambiar_estado(ticket, destino, responsable, motivo or "")
            db.session.commit()
        if responsable and pasos:  # HU-09: comentarios de ejemplo en el seguimiento
            for autor, texto in ((responsable, "Diagnóstico inicial: se revisó el equipo en sitio."),
                                 (solicitante, "Gracias, avísenme cuando esté listo.")):
                db.session.add(TicketComentario(ticket=ticket, id_usuario=autor.id_usuario,
                                                comentario=texto, fecha_creacion=est.ahora()))
            db.session.commit()


def crear_preventivos_demo():
    """HU-12: tres equipos con preventivo vencido, próximo y vigente (solo si no están ya configurados)."""
    ahora = est.ahora()
    plan = (("EQ-001", 1, "Meses", 45), ("EQ-002", 2, "Semanas", 10), ("EQ-003", 6, "Meses", 5))
    for codigo, valor, unidad, dias in plan:
        e = Equipo.query.filter_by(codigo=codigo).first()
        if e and not e.requiere_preventivo:
            e.requiere_preventivo, e.periodicidad_valor, e.periodicidad_unidad = True, valor, unidad
            e.fecha_registro = ahora - timedelta(days=dias)
    db.session.commit()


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
    crear_preventivos_demo()
    crear_tickets_demo()
    print("Usuarios, equipos y tickets de demostración listos.")
