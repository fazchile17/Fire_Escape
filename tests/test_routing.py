"""Pruebas del motor de ruteo y de los escenarios de abstención."""

from datetime import datetime, timedelta, timezone

from fireescape.config import REF_TIME
from fireescape.indices import apply_indices
from fireescape.routing import solve_route
from fireescape.scenarios import apply_scenario, run_scenario
from fireescape.scenarios import SCENARIOS
from fireescape.territory import Cell, Origin, RoadEdge, SafeZone, Territory, build_demo_territory


def _support_zone(x: float, y: float) -> SafeZone:
    return SafeZone(
        zone_id="ZS-T",
        name="Destino de ensayo",
        x=x,
        y=y,
        water=1,
        shelter=1,
        health=1,
        capacity_persons=180,
        access=1,
        observed_at=REF_TIME,
    )


def _cell(susceptibility: float) -> Cell:
    return Cell(
        cell_id="C-T",
        row=0,
        col=0,
        ring=[(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)],
        elevation_m=100,
        ndvi=0,
        fwi=0,
        humidity=1,
        wind_speed_ms=0,
        wind_from_deg=270,
        slope_deg=0,
        observed_at=REF_TIME,
        susceptibility=susceptibility,
    )


def _territory(roads: list[RoadEdge], zones: list[SafeZone] | None = None) -> Territory:
    territory = Territory(
        territory_id="SYN-TEST",
        name="Ensayo mínimo",
        synthetic=True,
        disclaimer="ensayo",
        seed=1,
        cell_size_m=100,
        crs="local",
        formula_version="test",
        observed_at=REF_TIME,
        evaluated_at=REF_TIME,
        cells=[_cell(0.1)],
        roads=roads,
        zones=zones or [_support_zone(51, 10)],
        origins=[Origin("O-01", "origen", 1, 10)],
        layers=[],
    )
    return apply_indices(territory, recompute_susceptibility=False)


def test_prefiere_el_atajo_y_lo_abandona_si_sube_la_exposicion():
    roads = [
        RoadEdge("alto", "atajo", (1, 10), (51, 10), 50, exposure_override=0.30),
        RoadEdge("bajo-1", "bajo", (1, 10), (1, 40), 30, exposure_override=0.10),
        RoadEdge("bajo-2", "bajo", (1, 40), (51, 40), 50, exposure_override=0.10),
        RoadEdge("bajo-3", "bajo", (51, 40), (51, 10), 30, exposure_override=0.10),
    ]
    first = solve_route(_territory(roads))
    assert first.status == "ruta_de_prueba"
    assert first.edge_ids[0] == "alto"
    assert first.coordinates

    for edge in roads:
        if edge.edge_id == "alto":
            edge.exposure_override = 0.45
    second = solve_route(_territory(roads))
    assert second.status == "ruta_de_prueba"
    assert "alto" not in second.edge_ids
    assert "bajo-1" in second.edge_ids
    assert second.mean_exposure is not None and second.mean_exposure < 0.70


def test_no_entrega_geometria_si_la_exposicion_supera_el_tope():
    roads = [RoadEdge("peligro", "unico", (1, 10), (51, 10), 50, exposure_override=0.90)]
    result = solve_route(_territory(roads))
    assert result.status == "abstencion"
    assert result.reason == "zona_excluida"
    assert result.coordinates == []
    assert result.operational_use is False


def test_no_entrega_geometria_si_el_unico_camino_esta_bloqueado():
    roads = [RoadEdge("cerrado", "unico", (1, 10), (51, 10), 50, blocked=True, exposure_override=0.1)]
    result = solve_route(_territory(roads))
    assert result.status == "abstencion"
    assert result.reason == "sin_camino"
    assert result.coordinates == []


def test_datos_vencidos_se_abstienen_antes_de_rutear():
    territory = _territory(
        [RoadEdge("libre", "bajo", (1, 10), (51, 10), 50, exposure_override=0.1)]
    )
    territory.observed_at = territory.evaluated_at - timedelta(hours=6.01)
    result = solve_route(territory)
    assert result.reason == "datos_vencidos"
    assert result.coordinates == []


def test_sin_destino_elegible_se_abstiene():
    zone = _support_zone(51, 10)
    zone.shelter = 0
    zone.health = 0
    territory = _territory(
        [RoadEdge("libre", "bajo", (1, 10), (51, 10), 50, exposure_override=0.1)],
        zones=[zone],
    )
    result = solve_route(territory)
    assert result.reason == "sin_destino_seguro"
    assert result.coordinates == []


def test_escenarios_demo_cubren_ruta_y_abstenciones():
    base = run_scenario("base")
    assert base["territorio"]["sintetico"] is True
    assert base["uso_operativo"] is False
    assert base["ruta"]["uso_operativo"] is False
    assert base["ruta"]["estado"] == "ruta_de_prueba"
    assert base["ruta"]["destino"] == "ZS-01"
    assert "norte" not in base["ruta"]["corredores"]
    assert "oeste" in base["ruta"]["corredores"]
    assert base["ruta"]["exposicion_media"] <= 0.70
    assert base["moran"]["equivale_a_precision"] is False
    assert base["moran"]["cumple_hito_pdf"] is False
    assert "recomendación de evacuación" in base["advertencia"]
    variables = {layer["variable"] for layer in base["capas"]}
    assert {"DEM", "NDVI", "FWI", "viento", "humedad"} <= variables

    blocked = run_scenario("vias_bloqueadas")
    blocked_ids = {edge["id"] for edge in blocked["caminos"] if edge["bloqueado"]}
    assert blocked_ids
    assert set(base["ruta"]["aristas"]) & blocked_ids
    assert not set(blocked["ruta"]["aristas"]) & blocked_ids
    assert blocked["ruta"]["destino"] == "ZS-01"
    assert blocked["ruta"]["aristas"] != base["ruta"]["aristas"]
    assert blocked["ruta"]["cambia_respecto_a_base"] is True

    wind = run_scenario("viento")
    base_cells = {cell["id"]: cell for cell in base["celdas"]}
    wind_cells = {cell["id"]: cell for cell in wind["celdas"]}
    assert wind_cells["C-13-13"]["susceptibilidad"] > base_cells["C-13-13"]["susceptibilidad"]
    assert wind_cells["C-01-01"]["susceptibilidad"] == base_cells["C-01-01"]["susceptibilidad"]
    assert wind["ruta"]["uso_operativo"] is False

    for name, reason in (
        ("datos_vencidos", "datos_vencidos"),
        ("sin_destino_seguro", "sin_destino_seguro"),
        ("solo_corredor_expuesto", "sin_camino"),
    ):
        payload = run_scenario(name)
        assert payload["ruta"]["estado"] == "abstencion"
        assert payload["ruta"]["motivo"] == reason
        assert payload["ruta"]["coordenadas"] == []

    again = run_scenario("base")
    assert again["ruta"]["aristas"] == base["ruta"]["aristas"]
    assert again["moran"]["I"] == base["moran"]["I"]


def test_el_punto_medio_lee_la_celda_y_no_un_override():
    prepared = apply_scenario(build_demo_territory(), SCENARIOS["base"])
    edge = prepared.roads[0]
    assert edge.exposure_override is None
    from fireescape.routing import edge_exposure

    exposure = edge_exposure(prepared, edge)
    midpoint = ((edge.a[0] + edge.b[0]) / 2, (edge.a[1] + edge.b[1]) / 2)
    cell = prepared.cell_at(midpoint[0], midpoint[1])
    assert cell is not None
    assert exposure == cell.susceptibility


def test_reloj_de_evaluacion_es_fijo():
    payload = run_scenario("base")
    assert payload["territorio"]["reloj_evaluacion"].startswith("2026-10-21T12:00:00")
    assert datetime.fromisoformat(payload["territorio"]["reloj_evaluacion"]) == REF_TIME
