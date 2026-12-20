"""Genera resultados y una demostración 2D independiente, sin servidor ni internet."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from fireescape.scenarios import SCENARIOS,run_scenario
from fireescape.geoimport import cargar_piloto


def main():
    output=ROOT.parent/'06_Presentacion'/'Respaldo'
    output.mkdir(parents=True,exist_ok=True)
    samples={name:run_scenario(name) for name in SCENARIOS}
    samples['piloto_base']=run_scenario('base',territory=cargar_piloto())
    for name,payload in samples.items():
        payload['fuente_capas']='respaldo_reproducible_en_memoria'
        (output/f'{name}.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    data=json.dumps(samples,ensure_ascii=False).replace('</','<\\/')
    html='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FireEscape · respaldo sin conexión</title>
<style>body{font:17px/1.5 Segoe UI,sans-serif;background:#101b15;color:#dbece0;margin:30px auto;padding:0 25px;max-width:1000px}h1{font-size:32px}p{color:#b9cbbf}select{background:#243c2e;color:white;font:inherit;padding:10px;border-radius:8px}svg{width:100%;max-height:550px;background:#08100c;border-radius:12px}#estado{padding:15px;border:1px solid #6ca582;border-radius:10px}small{color:#ddc085}</style>
<h1>LiveDecision / FireEscape</h1><p>Respaldo de la versión 0.3.0 · resultados precalculados y reproducibles.</p><small>Datos simulados. No es una recomendación de evacuación. Esta vista no consulta PostGIS ni vuelve a ejecutar el algoritmo.</small><p><label>Escenario <select id="selector"></select></label></p><p id="estado"></p><svg id="mapa" viewBox="0 0 760 550" role="img" aria-label="Resultado de laboratorio"></svg><p id="detalle"></p><script id="datos" type="application/json">__DATA__</script>
<script>const data=JSON.parse(document.querySelector('#datos').textContent),select=document.querySelector('#selector'),svg=document.querySelector('#mapa');for(const [key,d] of Object.entries(data)){let o=document.createElement('option');o.value=key;o.textContent=key==='piloto_base'?'Piloto georreferenciado simulado':d.escenario.titulo;select.append(o)}function draw(){const d=data[select.value];svg.replaceChildren();const points=d.celdas.flatMap(c=>c.anillo),xs=points.map(p=>p[0]),ys=points.map(p=>p[1]),minx=Math.min(...xs),miny=Math.min(...ys),dx=Math.max(...xs)-minx,dy=Math.max(...ys)-miny,scale=Math.min(700/dx,490/dy);const project=p=>[30+(p[0]-minx)*scale,520-(p[1]-miny)*scale];function shape(type,attrs){const el=document.createElementNS('http://www.w3.org/2000/svg',type);for(const [k,v]of Object.entries(attrs))el.setAttribute(k,v);svg.append(el);return el}for(const c of d.celdas)shape('polygon',{points:c.anillo.map(p=>project(p).join(',')).join(' '),fill:`hsl(${120*(1-c.susceptibilidad)} 35% 37%)`});for(const e of d.caminos){const a=project(e.a),b=project(e.b);shape('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:e.bloqueado?'#ff827d':'#c9ded0','stroke-width':e.bloqueado?4:2,'stroke-dasharray':e.bloqueado?'7 5':''})}for(const [r,color] of [[d.comparacion.por_longitud,'#f4bc56'],[d.ruta,'#83d5fc']])if(r.coordenadas.length)shape('polyline',{points:r.coordenadas.map(p=>project(p).join(',')).join(' '),fill:'none',stroke:color,'stroke-width':4});for(const z of d.zonas){const p=project([z.x,z.y]);shape('circle',{cx:p[0],cy:p[1],r:6,fill:z.elegible_prueba?'#9de5ba':'#fd9a8e'});shape('text',{x:p[0]+9,y:p[1]-8,fill:'white','font-size':14}).textContent=z.id}const r=d.ruta;document.querySelector('#estado').textContent=r.estado==='ruta_de_prueba'?`Destino ${r.destino} · ${r.longitud_m} m · exposición media ${r.exposicion_media} · máxima ${r.exposicion_maxima}`:`Abstención: ${r.motivo}. Sin ruta dibujada.`;document.querySelector('#detalle').textContent=`${d.escenario.descripcion} Ejecución ${d.ejecucion_id}. Motor ${d.ruteo}.`}select.onchange=draw;draw();</script></html>'''
    (output/'DEMO_SIN_CONEXION.html').write_text(html.replace('__DATA__',data),encoding='utf-8')
    (ROOT/'web/respaldo.html').write_text(html.replace('__DATA__',data),encoding='utf-8')
    print(f'Respaldo creado: {len(samples)} escenarios y DEMO_SIN_CONEXION.html')


if __name__=='__main__': main()
