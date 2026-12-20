"""Roundtrip espacial contra la base aislada fireescape_test."""

import math

import pytest

from fireescape.config import DATABASE_URL, PILOT_ID, TEST_DATABASE_URL
from fireescape.crs import wgs84_to_utm
from fireescape.geoimport import ANCHOR_LAT, ANCHOR_LON, cargar_piloto
from fireescape.scenarios import run_scenario
from fireescape.store import (
    demo_matches_database,
    ensure_database,
    load_territory,
    ping,
    read_territory,
    spatial_zone_hits,
    transformed_point,
)
from fireescape.territory import build_demo_territory

pytestmark = pytest.mark.integracion


def test_carga_en_base_aislada_y_la_proyeccion_coincide():
    if not ping(DATABASE_URL):
        pytest.fail(
            "PostGIS es requisito de esta prueba y no está disponible. Una omisión no cuenta como aprobación."
        )
    ensure_database(TEST_DATABASE_URL)
    generated = build_demo_territory()
    load_territory(generated, TEST_DATABASE_URL)
    assert demo_matches_database(TEST_DATABASE_URL)
    hits = spatial_zone_hits(TEST_DATABASE_URL, "ZS-01", "SYN-WUI-001")
    assert hits
    stored = read_territory(TEST_DATABASE_URL, "SYN-WUI-001")
    assert stored.synthetic is True
    assert stored.srid == 0
    assert stored.crs.startswith("local:")
    memory_route = run_scenario("base", territory=generated)["ruta"]["aristas"]
    stored_route = run_scenario("base", territory=stored)["ruta"]["aristas"]
    assert stored_route == memory_route
    pilot = cargar_piloto()
    load_territory(pilot, TEST_DATABASE_URL)
    stored_pilot = read_territory(TEST_DATABASE_URL, PILOT_ID)
    assert stored_pilot.mode == "experimental_georreferenciado"
    assert stored_pilot.srid == 32719
    assert stored_pilot.synthetic is True
    projected = transformed_point(ANCHOR_LON, ANCHOR_LAT, TEST_DATABASE_URL)
    local = wgs84_to_utm(ANCHOR_LON, ANCHOR_LAT)
    assert math.hypot(projected[0] - local[0], projected[1] - local[1]) <= 2.0
    assert stored.territory_id == "SYN-WUI-001"
