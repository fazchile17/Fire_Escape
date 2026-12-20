"""El fixture piloto se proyecta y no se presenta como dato oficial."""

import copy
import hashlib

import pytest

from fireescape.geoimport import construir_coleccion, guardar_fixture, interpretar, cargar_piloto
from fireescape.scenarios import run_scenario


def test_fixture_es_reproducible_y_enruta_en_laboratorio(tmp_path):
    path = guardar_fixture(tmp_path / "PILOTO-EXP-001.geojson")
    first = cargar_piloto(path)
    again = cargar_piloto(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert first.layers[0].checksum_sha256 == digest
    assert again.layers[0].checksum_sha256 == digest
    assert first.territory_id == "PILOTO-EXP-001"
    assert first.mode == "experimental_georreferenciado"
    assert first.synthetic is True
    assert first.srid == 32719
    assert {layer.kind for layer in first.layers} == {"simulada"}
    assert all(layer.source_url == "" for layer in first.layers)
    route = run_scenario("base", territory=first)
    assert route["ruta"]["estado"] == "ruta_de_prueba"
    assert route["ruta"]["uso_operativo"] is False
    assert route["ruta"]["destino"] == "D-01"
    assert route["ruta"]["coordenadas_wgs84"]


def test_rechaza_un_tramo_fuera_de_cobertura():
    collection = construir_coleccion()
    broken = copy.deepcopy(collection)
    for feature in broken["features"]:
        if feature["properties"]["tipo"] == "camino":
            feature["geometry"]["coordinates"][1] = [-70.0, -33.0]
    with pytest.raises(ValueError, match="cobertura"):
        interpretar(broken, "0" * 64, "ensayo.geojson")


def test_rechaza_una_entidad_no_simulada():
    collection = construir_coleccion()
    collection["features"][0]["properties"]["clase"] = "oficial"
    with pytest.raises(ValueError, match="simulada"):
        interpretar(collection, "0" * 64, "ensayo.geojson")
