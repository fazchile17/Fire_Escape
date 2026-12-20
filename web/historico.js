'use strict';
const filterRecords = (features, year, comuna) => features.filter(({properties:p}) =>
  (!year || String(p.anio) === year) && (!comuna || p.comuna === comuna));
if (typeof module !== "undefined") module.exports = {filterRecords};
if (typeof document !== "undefined") {
  const get = id => document.getElementById(id);
  const year = get("anio"), comuna = get("comuna");
  const canvas = get("mapa-h"), ctx = canvas.getContext("2d");
  fetch("/Incendios_Maule.geojson").then(r => {
    if (!r.ok) throw new Error("catálogo no disponible");
    return r.json();
  }).then(({features,fireescape:m}) => {
    if (!Array.isArray(features) || features.length !== m.admitidas || m.uso_operativo !== false)
      throw new Error("catálogo inválido");
    get("fuente-h").textContent = m.archivo + " · " + m.admitidas.toLocaleString("es-CL") +
      " filas admitidas · " + m.cuarentena + " en cuarentena";
    Object.keys(m.por_anio).forEach(k => year.add(new Option(k,k)));
    Object.keys(m.por_comuna).sort((a,b)=>a.localeCompare(b,"es-CL")).forEach(k=>comuna.add(new Option(k,k)));
    const draw = () => {
      const visible = filterRecords(features,year.value,comuna.value);
      get("total-h").textContent = visible.length ? visible.length.toLocaleString("es-CL")+" registros en esta selección." : "No hay registros para esta selección.";
      if (!ctx) return;
      ctx.clearRect(0,0,canvas.width,canvas.height);
      const [west,south,east,north]=m.ventana_control_lon_lat;
      const X=lon=>85+(lon-west)/(east-west)*830, Y=lat=>510-(lat-south)/(north-south)*455;
      ctx.strokeStyle="#2c4358"; ctx.fillStyle="#dce8ee";ctx.font="16px system-ui";
      for (let v=west;v<=east;v++){
        ctx.beginPath();ctx.moveTo(X(v),Y(south));ctx.lineTo(X(v),Y(north));ctx.stroke();ctx.fillText(v+"°",X(v)-18,538);
      }
      for (let v=south;v<=north;v++){
        ctx.beginPath();ctx.moveTo(X(west),Y(v));ctx.lineTo(X(east),Y(v));ctx.stroke();ctx.fillText(v+"°",30,Y(v)+5);
      }
      ctx.fillStyle="rgba(255,176,96,0.72)";
      for(const {geometry:{coordinates:[lon,lat]}} of visible){
        ctx.beginPath();ctx.arc(X(lon),Y(lat),visible.length>1000?1.65:2.5,0,Math.PI*2);ctx.fill();
      }
    };
    year.addEventListener("change",draw);comuna.addEventListener("change",draw);draw();
  }).catch(() => {get("fuente-h").textContent="Catálogo histórico no disponible. Esta copia no distribuye los datos: consulta docs/DATOS_Y_VALIDACION.md para importarlos localmente si tienes autorización.";});
}
