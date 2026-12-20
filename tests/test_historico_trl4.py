"""Laboratorio TRL 4: cadena del dataset y separación de las rutas."""
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient
from fireescape.api import app
from fireescape.crs import wgs84_to_utm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from preparar_historico import validar

def test_control_acepta_18s_y_19s_y_rechaza_datos_corruptos():
    for zone, lon in [(18, -72.3), (19, -71.3)]:
        e,n=wgs84_to_utm(lon,-35.5,zone=zone)
        fila={"UTM Zone":zone,"Huso":f"{zone}H","Lat Decimal":-35.5,"Lon Decimal":lon,
              "UTM East":e,"UTM North":n,"Región":"Maule","Inicio":date(2018,1,5)}
        assert validar(fila)==(None,0)
        assert validar(fila|{"UTM North":n+20})[0]=="desfase_utm_mayor_a_2m"
        assert validar(fila|{"Lat Decimal":float("nan")})[0]=="coordenadas_invalidas"
        assert validar(fila|{"Huso":"19Z"})[0]=="huso_inconsistente"
        assert validar(fila|{"UTM Zone":24})[0]=="zona_utm_fuera_de_alcance"
        assert validar(fila|{"Inicio":"dato no fechado"})[0]=="fecha_no_reconocida"

def test_catalogo_sin_datos_es_opcional():
    if (ROOT/"web"/"Incendios_Maule.geojson").exists():
        pytest.skip("Catálogo local instalado; ver prueba de conciliación")
    with TestClient(app) as client:
        assert client.get("/historico.html").status_code == 200
        assert client.get("/Incendios_Maule.geojson").status_code == 404

def test_abstencion_no_depende_del_catalogo_historico():
    with TestClient(app) as client:
        for nombre in ("datos_vencidos","sin_destino_seguro","solo_corredor_expuesto"):
            ruta=client.get(f"/api/escenario/{nombre}").json()["ruta"]
            assert ruta["estado"]=="abstencion" and not ruta["coordenadas"]

def test_catalogo_historico_se_sirve_y_concilia_con_su_fuente():
    origen=ROOT/"datos"/"privados"/"Incendios_UTM.xlsx"
    if not origen.exists() or not (ROOT/"web"/"Incendios_Maule.geojson").exists():
        pytest.skip("Conciliación del banco original: requiere copia autorizada del XLSX y su catálogo generado")
    with TestClient(app) as client:
        assert "/historico.html" in client.get("/").text
        respuesta=client.get("/historico.html")
        assert respuesta.status_code == 200
        assert "no son perímetros" in respuesta.text
        assert client.get("/historico.js").status_code==200
        r=client.get("/Incendios_Maule.geojson")
        assert r.status_code==200
        body=r.json()
        m=body["fireescape"]
        assert m["filas"]==6539 and m["admitidas"]==6537 and m["cuarentena"]==2
        assert m["admitidas"] == sum(m["por_huso"].values()) == len(body["features"])
        assert m["uso_operativo"] is m["ruteo_historico"] is False
        assert all(f["geometry"]["type"]=="Point" for f in body["features"])
        assert {f["properties"]["utm_epsg"] for f in body["features"]}=={32718,32719}
        assert len({f["id"] for f in body["features"]}) == m["admitidas"]
        assert not {3627,5000}&{f["properties"]["fila_excel"] for f in body["features"]}
        assert origen.name == m["archivo"]
        assert hashlib.sha256(origen.read_bytes()).hexdigest() == m["sha256"]
