"""Catálogos ficticios compartidos por las pruebas (áreas, categorías, prioridades, tipos)."""
from app.models import Area, CategoriaEquipo, Equipo, Prioridad, TipoSolicitud


def crear_catalogos(db):
    areas = {n: Area(nombre=n) for n in ("Servicios", "Administración")}
    categoria = CategoriaEquipo(nombre="Maquinaria")
    prioridades = {n: Prioridad(nombre=n, nivel=i)
                   for i, n in enumerate(("Baja", "Media", "Alta", "Critica"), start=1)}
    tipos = {n: TipoSolicitud(nombre=n) for n in ("Correctivo", "Preventivo", "Inspeccion")}
    db.session.add_all([*areas.values(), categoria, *prioridades.values(), *tipos.values()])
    db.session.flush()
    return {"areas": areas, "categoria": categoria,
            "prioridades": prioridades, "tipos": tipos}


def crear_equipo(db, catalogos, codigo, nombre, area, estado=True, ubicacion="Planta"):
    equipo = Equipo(codigo=codigo, nombre=nombre, ubicacion=ubicacion, estado=estado,
                    area=catalogos["areas"][area], categoria=catalogos["categoria"])
    db.session.add(equipo)
    db.session.flush()
    return equipo
