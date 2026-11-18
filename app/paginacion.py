"""Paginación simple para listas ya filtradas y autorizadas."""
from math import ceil

from flask import request, url_for


def paginar(elementos, endpoint, por_pagina=15, **extra):
    """Devuelve (elementos de la página, datos de paginación).

    Conserva los filtros actuales de la URL en los enlaces anterior/siguiente.
    """
    try:
        pagina = int(request.args.get("pagina", 1))
    except (TypeError, ValueError):
        pagina = 1
    total = len(elementos)
    paginas = max(ceil(total / por_pagina), 1)
    pagina = min(max(pagina, 1), paginas)
    args = {k: v for k, v in request.args.items() if k != "pagina" and v != ""}
    args.update(extra)

    def enlace(n):
        return url_for(endpoint, pagina=n, **args)

    return (elementos[(pagina - 1) * por_pagina: pagina * por_pagina], {
        "total": total, "page": pagina, "pages": paginas,
        "prev_url": enlace(pagina - 1) if pagina > 1 else "#",
        "next_url": enlace(pagina + 1) if pagina < paginas else "#",
    })
