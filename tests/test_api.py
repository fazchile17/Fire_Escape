"""Contrato HTTP de la interfaz de laboratorio."""

from fastapi.testclient import TestClient

from fireescape.api import app


client = TestClient(app)


def test_portada_y_salud_niegan_uso_operativo():
    page = client.get("/")
    assert page.status_code == 200
    assert "No es una recomendación de evacuación" in page.text
    assert "Cesium.js" in page.text
    health = client.get("/api/salud")
    assert health.status_code == 200
    assert health.json()["uso_operativo"] is False


def test_escenario_base_y_desconocido():
    response = client.get("/api/escenario/base")
    assert response.status_code == 200
    body = response.json()
    assert body["fuente_capas"] == "memoria"
    assert body["territorio"]["sintetico"] is True
    assert body["ruta"]["estado"] == "ruta_de_prueba"
    assert body["ruta"]["uso_operativo"] is False
    assert "precision" not in body
    assert "precisión" not in body["moran"] or body["moran"]["equivale_a_precision"] is False
    missing = client.get("/api/escenario/emergencia_real")
    assert missing.status_code == 404


def test_meta_lista_los_escenarios():
    body = client.get("/api/meta").json()
    assert len(body["escenarios"]) == 8
    assert body["uso_operativo"] is False
    assert body["umbrales"]["validados_por_especialistas"] is False
    assert body["protocolo_tiempo"]["meta_humana_medida"] is False
    assert any("sintéticos" in item or "sinteticos" in item or "sintético" in item for item in body["limitaciones"])


def test_piloto_forzado_a_postgis_no_usa_el_generador(monkeypatch):
    monkeypatch.setattr("fireescape.api.ping", lambda *_: False)
    response = client.get("/api/escenario/base?territorio=PILOTO-EXP-001&fuente=postgis")
    assert "Traceback" not in response.text
    if response.status_code == 200:
        body = response.json()
        assert body["fuente_capas"] == "postgis"
        assert body["territorio"]["id"] == "PILOTO-EXP-001"
        assert "generador" not in body["nota_fuente"].lower()
    else:
        assert response.status_code in {404, 503}
        assert response.json()["detail"]
        assert "SYN-WUI-001" not in response.json()["detail"]


def test_piloto_se_lee_como_fixture():
    response = client.get("/api/escenario/base?territorio=PILOTO-EXP-001")
    assert response.status_code == 200
    body = response.json()
    assert body["fuente_capas"] == "fixture"
    assert body["territorio"]["id"] == "PILOTO-EXP-001"
    assert body["territorio"]["srid"] == 32719
    assert body["territorio"]["modo"] == "experimental_georreferenciado"
    assert body["ruta"]["uso_operativo"] is False
    assert body["ruta"]["estado"] == "ruta_de_prueba"
    assert "oficial" in body["advertencia"].lower()
    geojson = client.get("/api/escenario/base/geojson?territorio=PILOTO-EXP-001")
    assert geojson.status_code == 200
    assert geojson.json()["fireescape"]["crs"] == "EPSG:4326"
    assert geojson.json()["fireescape"]["uso_operativo"] is False


def test_errores_de_entrada_no_exponen_la_excepcion():
    unknown = client.get("/api/escenario/base?origen=no-existe")
    assert unknown.status_code == 400
    assert "Traceback" not in unknown.text
    clock = client.get("/api/escenario/base?reloj=manana")
    assert clock.status_code == 400
    mismatch = client.get("/api/escenario/base?modo=historico")
    assert mismatch.status_code == 400
    closed = client.get("/api/escenario/base?cerrar=ZS-01")
    assert closed.status_code == 200
    assert closed.json()["ruta"]["coordenadas"] == []

