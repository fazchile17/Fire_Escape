"""Regresiones de los defectos identificados en la revisión de presentación."""
import copy
import math
import random

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from fireescape.api import app
from fireescape.routing import _Use, _add_use, _search, SearchBudgetExceeded, solve_route
from fireescape.geoimport import construir_coleccion, interpretar
from fireescape.scenarios import run_scenario


def add(graph, a, b, key, length, exposure):
    use = _Use(key, key, 'ensayo', length, exposure, exposure, 0,
               length*(1+6*exposure), (0,0), (1,0))
    _add_use(graph,a,b,use)


def counterexample():
    graph=nx.MultiDiGraph()
    for a,b,key,length,exposure in [
        ('S','A','compartida',1,.8),('A','T','corta',1,.75),
        ('A','B','desvio1',5,.1),('B','T','desvio2',5,.1)]:
        add(graph,a,b,key,length,exposure)
    return graph


def test_alternativa_comparte_arista_del_candidato_rechazado():
    path, exhausted = _search(counterexample(),'S','T','riesgo')
    assert not exhausted
    assert [u.key for u in path] == ['compartida','desvio1','desvio2']
    assert math.isclose(sum(u.length*u.mean for u in path)/sum(u.length for u in path),1.8/11)


def test_presupuesto_no_equivale_a_ausencia_de_camino():
    with pytest.raises(SearchBudgetExceeded):
        _search(counterexample(),'S','T','riesgo',max_states=1)


@pytest.mark.parametrize('seed',range(12))
def test_busqueda_coincide_con_enumeracion_exhaustiva(seed):
    rng=random.Random(seed)
    graph=nx.MultiDiGraph();graph.add_nodes_from(range(5))
    for i in range(5):
        for j in range(5):
            if i!=j and rng.random()<.45:
                for k in range(1+rng.randrange(2)):
                    add(graph,i,j,f'{i}-{j}-{k}',rng.randint(1,9),rng.choice([.1,.6,.8]))
    feasible=[]
    for edges in nx.all_simple_edge_paths(graph,0,4):
        uses=[graph[a][b][key]['use'] for a,b,key in edges]
        length=sum(u.length for u in uses)
        if length and sum(u.length*u.mean for u in uses)<=.7*length+1e-9:
            feasible.append(sum(u.weight for u in uses))
    path,_=_search(graph,0,4,'riesgo')
    if not feasible: assert path is None
    else: assert math.isclose(sum(u.weight for u in path),min(feasible))


@pytest.mark.parametrize('kind',['triangulo','hueco','duplicado','solape','nan'])
def test_importador_rechaza_fuera_del_contrato(kind):
    collection=copy.deepcopy(construir_coleccion())
    cell=collection['features'][0]
    if kind=='triangulo':
        ring=cell['geometry']['coordinates'][0]
        cell['geometry']['coordinates']=[[ring[0],ring[1],ring[2],ring[0]]]
    elif kind=='hueco': cell['geometry']['coordinates'].append(copy.deepcopy(cell['geometry']['coordinates'][0]))
    elif kind=='duplicado': collection['features'].append(copy.deepcopy(cell))
    elif kind=='solape':
        second=copy.deepcopy(cell);second['properties']['id']='solape';collection['features'].append(second)
    else: cell['geometry']['coordinates'][0][0][0]=float('nan')
    with pytest.raises(ValueError): interpretar(collection,'0'*64,'ensayo')


def test_anclaje_cercano_desconectado_no_oculta_otro():
    from test_adversos import _cell,_territory,_zone
    from fireescape.territory import Origin,RoadEdge
    roads=[RoadEdge('isla','isla',(20,10),(25,10),5,oneway=True,exposure_override=.1),
           RoadEdge('camino','principal',(50,10),(90,10),40,oneway=True,exposure_override=.1)]
    territory=_territory([_cell('c',0,0,0,0,100,100,.1)],roads,
        zones=[_zone(90,10)],origins=[Origin('O-01','inicio',10,10)])
    result=solve_route(territory)
    assert result.status=='ruta_de_prueba'
    assert 'camino' in result.edge_ids


def test_conector_no_cruza_via_bloqueada():
    from test_adversos import _cell,_territory,_zone
    from fireescape.territory import Origin,RoadEdge
    roads=[RoadEdge('muro','bloqueo',(30,0),(30,100),100,blocked=True),
           RoadEdge('camino','red',(50,10),(90,10),40,exposure_override=.1)]
    territory=_territory([_cell('c',0,0,0,0,100,100,.1)],roads,
        zones=[_zone(90,10)],origins=[Origin('O-01','inicio',10,10)])
    assert solve_route(territory).status=='abstencion'


def test_exportacion_local_no_se_etiqueta_geojson_geografico():
    with TestClient(app) as client:
        response=client.get('/api/escenario/base/geojson')
        assert response.status_code==422
        assert 'JSON local' in response.json()['detail']


def test_cierre_modifica_identificador_de_ejecucion():
    base=run_scenario('base');closed=run_scenario('base',cerrar={'ZS-01'})
    assert base['ejecucion_id']!=closed['ejecucion_id']


def test_catalogo_del_piloto_no_ofrece_viento_por_columnas_sinteticas():
    with TestClient(app) as client:
        catalog=client.get('/api/meta').json()['territorios']
        pilot=next(t for t in catalog if t['id']=='PILOTO-EXP-001')
        assert 'viento_en_corredor' not in pilot['escenarios']
        assert pilot['origenes'][0]['id']=='O-01'
