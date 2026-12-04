// Gráficos del panel (HU-12). Usan los mismos datos que las listas de distribución.
(function () {
  var nodo = document.getElementById("datos-graficos");
  if (!nodo || typeof Chart === "undefined") return;
  var datos = JSON.parse(nodo.textContent);
  var colores = ["#127c72", "#5381a0", "#d9822b", "#8c6bb1", "#c4544c", "#6aa84f", "#b8a037", "#7a898e", "#3d8fb5"];
  var porEstado = { Registrado: "#9fb3b8", Asignado: "#5381a0", En_atencion: "#127c72", En_espera: "#d9822b",
                    Resuelto: "#6aa84f", Cerrado: "#3f6b4f", Cancelado: "#a3433d", Duplicado: "#7a898e" };

  function filtrar(param, clave) {
    if (clave === null || clave === undefined) return;
    var url = new URL(window.location.href);
    url.searchParams.set(param, clave);
    url.searchParams.delete("pagina");
    window.location.href = url.toString();
  }

  function crear(id, tipo, filas, colorDe) {
    var canvas = document.getElementById(id);
    if (!canvas || !filas.length) return;
    var barras = tipo === "bar";
    new Chart(canvas, {
      type: barras ? "bar" : "pie",
      data: {
        labels: filas.map(function (f) { return f.etiqueta; }),
        datasets: [{ data: filas.map(function (f) { return f.valor; }),
                     backgroundColor: filas.map(colorDe), borderWidth: 1, borderColor: "#fff" }]
      },
      options: {
        maintainAspectRatio: false,
        indexAxis: barras ? "y" : "x",
        plugins: { legend: { display: !barras, position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } },
        scales: barras ? { x: { beginAtZero: true, ticks: { precision: 0 } } } : {},
        onClick: function (_e, elementos) {
          if (elementos.length) { var f = filas[elementos[0].index]; filtrar(f.param, f.clave); }
        },
        onHover: function (e, elementos) { e.native.target.style.cursor = elementos.length ? "pointer" : "default"; }
      }
    });
  }

  crear("g-estado", "pie", datos.estado, function (f) { return porEstado[f.clave] || "#7a898e"; });
  crear("g-prioridad", "pie", datos.prioridad, function (_f, i) { return colores[i % colores.length]; });
  crear("g-area", "bar", datos.area, function (_f, i) { return colores[i % colores.length]; });
})();
