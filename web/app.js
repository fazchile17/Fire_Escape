const plano = document.getElementById("plano");
const contexto = plano.getContext("2d");
const resumen = document.getElementById("resumen");
const comparacion = document.getElementById("comparacion");
const zonas = document.getElementById("zonas");
const limites = document.getElementById("limites");
const descripcion = document.getElementById("descripcion");
const fuente = document.getElementById("fuente");
const estado = document.getElementById("estado");
const cesiumEstado = document.getElementById("cesiumEstado");
const planoEstado = document.getElementById("planoEstado");
const territorioSelect = document.getElementById("territorio");
const origenSelect = document.getElementById("origen");
const escenarioSelect = document.getElementById("escenario");

let visor = null;
let ancla = null;
let solicitud = 0;
let ultimo = null;
let catalogo = null;
let capasVisibles = {
  susceptibilidad: true,
  caminos: true,
  ruta: true,
  longitud: true,
  destinos: true,
};

function colorSusceptibilidad(valor) {
  if (valor === null || valor === undefined || Number.isNaN(Number(valor))) return "rgb(90, 98, 94)";
  const t = Math.max(0, Math.min(1, Number(valor)));
  const inicio = [78, 138, 92];
  const medio = [214, 176, 64];
  const fin = [186, 74, 58];
  const origen = t < 0.5 ? inicio : medio;
  const destino = t < 0.5 ? medio : fin;
  const local = t < 0.5 ? t / 0.5 : (t - 0.5) / 0.5;
  const canal = origen.map((componente, indice) => Math.round(componente + (destino[indice] - componente) * local));
  return `rgb(${canal[0]}, ${canal[1]}, ${canal[2]})`;
}

function capaActiva(nombre) {
  return capasVisibles[nombre] !== false;
}

function limitesDe(celdas) {
  const xs = [];
  const ys = [];
  celdas.forEach((celda) => {
    celda.anillo.forEach(([x, y]) => {
      xs.push(x);
      ys.push(y);
    });
  });
  return { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) };
}

function proyectar(x, y, marco, ancho, alto) {
  const margen = 28;
  const escala = Math.min(
    (ancho - margen * 2) / (marco.maxX - marco.minX || 1),
    (alto - margen * 2) / (marco.maxY - marco.minY || 1),
  );
  return [margen + (x - marco.minX) * escala, alto - margen - (y - marco.minY) * escala];
}

function limpiarPlano(mensaje) {
  contexto.clearRect(0, 0, plano.width, plano.height);
  contexto.fillStyle = "#0c1210";
  contexto.fillRect(0, 0, plano.width, plano.height);
  planoEstado.textContent = mensaje;
}

function dibujarLinea(puntos, marco, color, anchoLinea, discontinua) {
  if (!puntos || puntos.length < 2) return;
  contexto.beginPath();
  puntos.forEach(([x, y], indice) => {
    const [px, py] = proyectar(x, y, marco, plano.width, plano.height);
    if (indice === 0) contexto.moveTo(px, py);
    else contexto.lineTo(px, py);
  });
  contexto.strokeStyle = color;
  contexto.lineWidth = anchoLinea;
  contexto.setLineDash(discontinua ? [8, 6] : []);
  contexto.stroke();
  contexto.setLineDash([]);
}

function dibujarPlano(datos) {
  const marco = limitesDe(datos.celdas);
  contexto.clearRect(0, 0, plano.width, plano.height);
  contexto.fillStyle = "#0c1210";
  contexto.fillRect(0, 0, plano.width, plano.height);
  if (capaActiva("susceptibilidad")) {
    datos.celdas.forEach((celda) => {
      contexto.beginPath();
      celda.anillo.forEach(([x, y], indice) => {
        const [px, py] = proyectar(x, y, marco, plano.width, plano.height);
        if (indice === 0) contexto.moveTo(px, py);
        else contexto.lineTo(px, py);
      });
      contexto.fillStyle = colorSusceptibilidad(celda.susceptibilidad);
      contexto.globalAlpha = 0.9;
      contexto.fill();
      contexto.globalAlpha = 1;
    });
  }
  if (capaActiva("caminos")) {
    datos.caminos.forEach((camino) => {
      dibujarLinea([camino.a, camino.b], marco, camino.bloqueado ? "#e07a70" : "rgba(232, 242, 234, 0.45)", camino.bloqueado ? 3 : 2, camino.bloqueado);
    });
  }
  if (capaActiva("longitud")) dibujarLinea(datos.comparacion.por_longitud.coordenadas, marco, "#f0b429", 3, true);
  if (capaActiva("ruta")) dibujarLinea(datos.ruta.coordenadas, marco, "#8ecae6", 4, false);
  if (capaActiva("destinos")) {
    datos.zonas.forEach((zona) => {
      const [px, py] = proyectar(zona.x, zona.y, marco, plano.width, plano.height);
      contexto.beginPath();
      contexto.arc(px, py, 7, 0, Math.PI * 2);
      contexto.fillStyle = zona.elegible_prueba ? "#8fceae" : "#f0a8a0";
      contexto.fill();
      contexto.fillStyle = "#e8f2ea";
      contexto.font = "12px Segoe UI";
      contexto.fillText(zona.id, px + 9, py - 8);
    });
    datos.origenes.forEach((origen) => {
      const [px, py] = proyectar(origen.x, origen.y, marco, plano.width, plano.height);
      contexto.fillStyle = "#8ecae6";
      contexto.fillRect(px - 5, py - 5, 10, 10);
    });
  }
  planoEstado.textContent = datos.ruta.estado === "ruta_de_prueba"
    ? "El plano muestra la ruta de prueba vigente."
    : "No hay geometría de ruta: la abstención vació el trazado anterior.";
}

function limpiarCesium(mensaje) {
  if (visor) visor.entities.removeAll();
  cesiumEstado.textContent = mensaje;
}

function asegurarVisor(geografico) {
  if (!window.Cesium || window.__cesiumFallo) {
    cesiumEstado.textContent = "CesiumJS no está disponible. El plano 2D sigue mostrando el mismo resultado.";
    return null;
  }
  if (visor && visor.__geografico === geografico) return visor;
  if (visor) {
    visor.destroy();
    visor = null;
  }
  const opciones = {
    animation: false,
    timeline: false,
    baseLayerPicker: false,
    geocoder: false,
    homeButton: true,
    sceneModePicker: false,
    navigationHelpButton: false,
    fullscreenButton: true,
    terrainProvider: new Cesium.EllipsoidTerrainProvider(),
  };
  try {
    visor = new Cesium.Viewer("cesiumContainer", { ...opciones, baseLayer: false });
  } catch (error) {
    try {
      visor = new Cesium.Viewer("cesiumContainer", { ...opciones, imageryProvider: false });
    } catch (segundo) {
      cesiumEstado.textContent = "No se pudo iniciar CesiumJS. El plano 2D sigue disponible.";
      return null;
    }
  }
  visor.__geografico = geografico;
  visor.scene.globe.show = geografico;
  visor.scene.globe.baseColor = Cesium.Color.fromCssColorString("#13221a");
  visor.scene.skyAtmosphere.show = geografico;
  if (visor.scene.skyBox) visor.scene.skyBox.show = false;
  visor.scene.sun.show = false;
  visor.scene.moon.show = false;
  if (!geografico) {
    visor.scene.backgroundColor = Cesium.Color.fromCssColorString("#0c1210");
    ancla = Cesium.Transforms.eastNorthUpToFixedFrame(Cesium.Cartesian3.fromDegrees(0, 0, 0));
  }
  return visor;
}

function aLocal(x, y, z) {
  const local = new Cesium.Cartesian3(x, y, (z || 0) * 3);
  return Cesium.Matrix4.multiplyByPoint(ancla, local, new Cesium.Cartesian3());
}

function posicion(datos, x, y, z, geografico) {
  if (geografico) return Cesium.Cartesian3.fromDegrees(x, y, (z || 0) * 3);
  return aLocal(x, y, z);
}

function dibujarCesium(datos) {
  const geografico = datos.territorio.crs_visual === "EPSG:4326";
  const activo = asegurarVisor(geografico);
  if (!activo) return;
  activo.entities.removeAll();
  const altura = 0;
  if (capaActiva("susceptibilidad")) datos.celdas.forEach((celda) => {
    const anillo = geografico ? celda.anillo_wgs84 : celda.anillo;
    if (!anillo) return;
    activo.entities.add({
      polygon: {
        hierarchy: new Cesium.PolygonHierarchy(anillo.slice(0, -1).map(([x, y]) => posicion(datos, x, y, altura, geografico))),
        height: altura,
        extrudedHeight: 1,
        material: Cesium.Color.fromCssColorString(colorSusceptibilidad(celda.susceptibilidad)).withAlpha(0.72),
        outline: false,
      },
    });
  });
  function linea3D(points, color, width) {
    if (!points || points.length < 2) return;
    activo.entities.add({polyline: {
      positions: points.map(([x,y]) => posicion(datos,x,y,3,geografico)),
      width, material: Cesium.Color.fromCssColorString(color), arcType: Cesium.ArcType.NONE}});
  }
  if (capaActiva("caminos")) datos.caminos.forEach(camino => {
    const points = geografico ? [camino.a_wgs84,camino.b_wgs84] : [camino.a,camino.b];
    if (points.every(Boolean)) linea3D(points, camino.bloqueado ? "#e07a70" : "#d0ddd3", 2);
  });
  if (capaActiva("longitud")) {
    const r = datos.comparacion.por_longitud;
    linea3D(geografico ? r.coordenadas_wgs84 : r.coordenadas, "#f0b429", 3);
  }
  const ruta = geografico ? datos.ruta.coordenadas_wgs84 : datos.ruta.coordenadas;
  if (capaActiva("ruta") && ruta && ruta.length > 1) {
    activo.entities.add({
      polyline: {
        positions: ruta.map(([x, y, z]) => posicion(datos, x, y, 4, geografico)),
        width: 5,
        material: Cesium.Color.fromCssColorString("#8ecae6"),
        arcType: Cesium.ArcType.NONE,
      },
    });
  }
  if (capaActiva("destinos")) {
    datos.zonas.forEach((zona) => {
      const x = geografico ? zona.lon : zona.x;
      const y = geografico ? zona.lat : zona.y;
      if (x === null || y === null) return;
      activo.entities.add({
        position: posicion(datos, x, y, 6, geografico),
        point: { pixelSize: 12, color: Cesium.Color.fromCssColorString(zona.elegible_prueba ? "#8fceae" : "#f0a8a0") },
        label: {
          text: zona.id,
          font: "13px sans-serif",
          fillColor: Cesium.Color.WHITE,
          pixelOffset: new Cesium.Cartesian2(12, -12),
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
      });
    });
  }
  const corners = datos.celdas.flatMap(celda =>
    (geografico ? celda.anillo_wgs84 : celda.anillo).map(([x,y]) => posicion(datos,x,y,0,geografico)));
  const sphere = Cesium.BoundingSphere.fromPoints(corners);
  activo.camera.viewBoundingSphere(sphere, new Cesium.HeadingPitchRange(
    0, -Cesium.Math.PI_OVER_TWO, Math.max(200,sphere.radius * 2.8)));
  activo.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
  cesiumEstado.textContent = geografico
    ? "Vista geográfica WGS84 del fixture. Alturas gráficas constantes, sin terreno real."
    : "Vista de laboratorio local. Alturas gráficas constantes, sin relieve validado.";
}

function agregarFila(lista, titulo, valor) {
  const termino = document.createElement("dt");
  termino.textContent = titulo;
  const dato = document.createElement("dd");
  dato.textContent = valor;
  lista.append(termino, dato);
}

function vaciar(nodo) {
  while (nodo.firstChild) nodo.removeChild(nodo.firstChild);
}

function textoRuta(ruta) {
  if (!ruta || ruta.estado !== "ruta_de_prueba") {
    return `Abstención: ${ruta ? ruta.motivo : "sin dato"}. ${ruta ? ruta.mensaje : ""}`;
  }
  return `${ruta.destino} · ${ruta.longitud_m} m · media ${ruta.exposicion_media} · máxima ${ruta.exposicion_maxima}`;
}

function mostrar(datos) {
  ultimo = datos;
  dibujarPlano(datos);
  try { dibujarCesium(datos); }
  catch (error) { limpiarCesium("Vista 3D no disponible. Continúe con el plano 2D."); }
  fuente.textContent = `Fuente: ${datos.fuente_capas}. Modo: ${datos.territorio.modo}. Antigüedad: ${datos.territorio.antiguedad_horas} h. ${datos.nota_fuente || ""}`;
  descripcion.textContent = datos.escenario.descripcion;
  estado.textContent = datos.ruta.estado === "ruta_de_prueba" ? "Resultado de laboratorio vigente." : "Abstención: la ruta anterior fue retirada.";
  vaciar(resumen);
  agregarFila(resumen, "Territorio", datos.territorio.id);
  agregarFila(resumen, "Ejecución", datos.ejecucion_id);
  agregarFila(resumen, "Reloj", datos.territorio.reloj_evaluacion);
  agregarFila(resumen, "Conexión", datos.fuente_capas);
  agregarFila(resumen, "Ruta por riesgo", textoRuta(datos.ruta));
  agregarFila(resumen, "Motor del mapa", "Baseline ponderado; el experimento ML es independiente.");
  agregarFila(resumen, "Moran I", datos.moran.definido ? String(datos.moran.I) : "no definido");
  vaciar(comparacion);
  agregarFila(comparacion, "Por riesgo", datos.comparacion.criterio_riesgo);
  agregarFila(comparacion, "Resultado", textoRuta(datos.comparacion.por_riesgo));
  agregarFila(comparacion, "Por longitud", datos.comparacion.criterio_longitud);
  agregarFila(comparacion, "Resultado", textoRuta(datos.comparacion.por_longitud));
  vaciar(zonas);
  datos.zonas.forEach((zona) => {
    const item = document.createElement("li");
    item.className = zona.elegible_prueba ? "si" : "no";
    const nombre = document.createElement("strong");
    nombre.textContent = zona.id;
    item.append(nombre, document.createTextNode(` ${zona.nombre}. ${zona.motivo}`));
    zonas.append(item);
  });
  vaciar(limites);
  const versiones = document.createElement("li");
  versiones.textContent = `Versión ${datos.version}, fórmula ${datos.formula}, ruteo ${datos.ruteo}, pesos de zona ${datos.version_pesos_zona_segura}.`;
  limites.append(versiones);
  datos.limitaciones.forEach((item) => {
    const fila = document.createElement("li");
    fila.textContent = item;
    limites.append(fila);
  });
  const protocolo = document.createElement("li");
  protocolo.textContent = "La meta humana de tiempo no está medida. La latencia del algoritmo no la reemplaza.";
  limites.append(protocolo);
}

function limpiarResultado(mensaje) {
  ultimo = null;
  limpiarPlano(mensaje);
  limpiarCesium(mensaje);
  estado.textContent = mensaje;
  vaciar(resumen);
  agregarFila(resumen, "Resultado", mensaje);
  vaciar(comparacion);
  vaciar(zonas);
}

function consulta() {
  const params = new URLSearchParams({
    territorio: territorioSelect.value,
    origen: origenSelect.value || "O-01",
    reloj: "reproduccion",
  });
  return `/api/escenario/${escenarioSelect.value}?${params.toString()}`;
}

async function cargar() {
  const id = ++solicitud;
  limpiarResultado("Calculando. La ruta anterior no se conserva.");
  let respuesta;
  try {
    respuesta = await fetch(consulta());
  } catch (error) {
    if (id !== solicitud) return;
    limpiarResultado("No hay conexión con la API. No se muestra una ruta anterior.");
    return;
  }
  if (id !== solicitud) return;
  if (!respuesta.ok) {
    limpiarResultado("La solicitud no produjo un resultado. No se conserva una ruta anterior.");
    return;
  }
  let datos;
  try { datos = await respuesta.json(); }
  catch (error) {
    if (id === solicitud) limpiarResultado("Respuesta inválida. No se conserva una ruta.");
    return;
  }
  if (id !== solicitud) return;
  const origenes = datos.origenes.map((origen) => origen.id);
  if (origenSelect.options.length !== origenes.length || origenSelect.value !== datos.ruta.origen) {
    const elegido = origenSelect.value;
    vaciar(origenSelect);
    datos.origenes.forEach((origen) => {
      const opcion = document.createElement("option");
      opcion.value = origen.id;
      opcion.textContent = origen.nombre;
      origenSelect.append(opcion);
    });
    if (origenes.includes(elegido)) origenSelect.value = elegido;
  }
  mostrar(datos);
}

function descargar(nombre, contenido) {
  const blob = new Blob([contenido], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  enlace.click();
  URL.revokeObjectURL(url);
}

document.getElementById("capas").addEventListener("change", (evento) => {
  const input = evento.target;
  if (!input.dataset || !input.dataset.capa) return;
  capasVisibles[input.dataset.capa] = input.checked;
  if (ultimo) mostrar(ultimo);
});

function actualizarCatalogo() {
  const selected = catalogo.territorios.find(t => t.id === territorioSelect.value);
  vaciar(origenSelect);
  for (const origen of selected.origenes) {
    const option = document.createElement("option"); option.value = origen.id;
    option.textContent = origen.nombre; origenSelect.append(option);
  }
  const before = escenarioSelect.value;
  vaciar(escenarioSelect);
  for (const scenario of catalogo.escenarios.filter(s => selected.escenarios.includes(s.id))) {
    const option = document.createElement("option"); option.value = scenario.id;
    option.textContent = scenario.titulo; escenarioSelect.append(option);
  }
  if (selected.escenarios.includes(before)) escenarioSelect.value = before;
}
territorioSelect.addEventListener("change", () => { actualizarCatalogo(); cargar(); });
origenSelect.addEventListener("change", cargar);
escenarioSelect.addEventListener("change", cargar);
document.getElementById("exportarJson").addEventListener("click", () => {
  if (!ultimo) return;
  descargar(`${ultimo.territorio.id}-${ultimo.ejecucion_id}.json`, JSON.stringify(ultimo, null, 2));
});
document.getElementById("exportarGeojson").addEventListener("click", () => {
  if (!ultimo) return;
  const snapshot = ultimo;
  if (snapshot.territorio.srid !== 32719) {
    estado.textContent = "Marco local sin georreferencia: utilice Exportar JSON.";
    return;
  }
  const features = [["ruta_riesgo",snapshot.ruta], ["ruta_longitud",snapshot.comparacion.por_longitud]].map(([tipo,r]) => ({
    type:"Feature", properties:{tipo,estado:r.estado,motivo:r.motivo},
    geometry:r.coordenadas_wgs84?.length > 1 ? {type:"LineString", coordinates:r.coordenadas_wgs84.map(p=>p.slice(0,2))}:null
  }));
  descargar(`${snapshot.territorio.id}-${snapshot.ejecucion_id}.geojson`, JSON.stringify({
    type:"FeatureCollection", fireescape:{ejecucion_id:snapshot.ejecucion_id,version:snapshot.version,
    crs:"EPSG:4326",uso_operativo:false,advertencia:snapshot.advertencia},features},null,2));
});

async function iniciar() {
  const meta = await fetch("/api/meta");
  if (!meta.ok) {
    limpiarResultado("No se pudo leer la configuración.");
    return;
  }
  const datos = await meta.json();
  catalogo = datos;
  datos.territorios.forEach((territorio) => {
    const opcion = document.createElement("option");
    opcion.value = territorio.id;
    opcion.textContent = `${territorio.id} · ${territorio.clase}`;
    territorioSelect.append(opcion);
  });
  actualizarCatalogo();
  cargar();
}

window.addEventListener("cesium-ready", () => {
  if (ultimo) {
    try { dibujarCesium(ultimo); }
    catch (error) { limpiarCesium("Vista 3D no disponible. Continúe con el plano 2D."); }
  }
});
iniciar().catch(() => limpiarResultado("No fue posible iniciar la demo. Compruebe la conexión y recargue."));
