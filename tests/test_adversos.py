"""Casos en los que el punto medio no basta y la red tiene dirección."""

import math
from datetime import timedelta, timezone

from fireescape.config import REF_TIME
from fireescape.indices import apply_indices
from fireescape.routing import profile_edge, solve_route
from fireescape.scenarios import run_scenario
from fireescape.territory import Cell, LayerSpec, Origin, RoadEdge, SafeZone, Territory


def _cell(cell_id, row, col, x, y, width, height, susceptibility, **raw):
    values = dict(ndvi=0.2, fwi=5.0, humidity=0.8, wind_speed_ms=6.0, slope_deg=1.0, elevation_m=100.0)
    values.update(raw)
    return Cell(
        cell_id=cell_id,
        row=row,
        col=col,
        ring=[(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)],
        elevation_m=values["elevation_m"],
        ndvi=values["ndvi"],
        fwi=values["fwi"],
        humidity=values["humidity"],
        wind_speed_ms=values["wind_speed_ms"],
        wind_from_deg=270,
        slope_deg=values["slope_deg"],
        observed_at=REF_TIME,
        susceptibility=susceptibility,
    )


def _zone(x, y, zone_id="ZS-T"):
    return SafeZone(zone_id, "Destino de ensayo", x, y, 1, 1, 1, 180, 1, REF_TIME, eligible=True, safe_index=0.8, exposure=0.1)


def _territory(cells, roads, zones=None, origins=None, layers=None):
    territory = Territory(
        territory_id="SYN-TEST",
        name="Ensayo",
        synthetic=True,
        disclaimer="ensayo",
        seed=1,
        cell_size_m=10,
        crs="local",
        formula_version="test",
        observed_at=REF_TIME,
        evaluated_at=REF_TIME,
        cells=cells,
        roads=roads,
        zones=zones or [_zone(90, 10)],
        origins=origins or [Origin("O-01", "origen", 10, 10)],
        layers=layers or [],
    )
    return territory


def test_franja_estrecha_no_queda_oculta_por_el_punto_medio():
    cells = [
        _cell("bajo-a", 0, 0, 0, 0, 40, 30, 0.10),
        _cell("franja", 0, 1, 40, 0, 5, 30, 0.95),
        _cell("bajo-b", 0, 2, 45, 0, 55, 30, 0.10),
    ]
    edge = RoadEdge("largo", "mixto", (10, 10), (90, 10), 80)
    territory = _territory(cells, [edge])
    profile = profile_edge(territory, edge)
    midpoint = territory.cell_at(50, 10)
    assert midpoint.cell_id == "bajo-b"
    assert midpoint.susceptibility == 0.10
    assert profile.maximum == 0.95
    assert profile.mean > 0.10
    assert profile.reason == "zona_excluida"
    result = solve_route(territory)
    assert result.status == "abstencion"
    assert result.coordinates == []
    assert result.reason == "zona_excluida"


def test_alternativa_admisible_cuando_el_atajo_supera_el_tope_medio():
    cells = [
        _cell("bajo", 0, 0, 0, 0, 100, 100, 0.10),
        _cell("medio", 1, 0, 0, 100, 100, 100, 0.75),
    ]
    roads = [
        RoadEdge("corto", "atajo", (10, 20), (50, 20), 40, exposure_override=0.75),
        RoadEdge("largo-1", "seguro", (10, 20), (10, 50), 30, exposure_override=0.10),
        RoadEdge("largo-2", "seguro", (10, 50), (50, 50), 80, exposure_override=0.10),
        RoadEdge("largo-3", "seguro", (50, 50), (50, 20), 50, exposure_override=0.10),
    ]
    result = solve_route(
        _territory(cells, roads, zones=[_zone(50, 20)], origins=[Origin("O-01", "origen", 10, 20)])
    )
    assert result.status == "ruta_de_prueba"
    assert "corto" not in result.edge_ids
    assert "largo-1" in result.edge_ids
    assert result.mean_exposure <= 0.70
    assert result.operational_use is False


def test_conector_que_cruza_zona_excluida_no_se_usa():
    cells = [
        _cell("red", 0, 0, 0, 0, 30, 40, 0.10),
        _cell("muro", 0, 1, 30, 0, 20, 40, 0.95),
        _cell("destino", 0, 2, 50, 0, 40, 40, 0.10),
    ]
    roads = [RoadEdge("red", "red", (10, 10), (20, 10), 10, exposure_override=0.10)]
    territory = _territory(
        cells,
        roads,
        zones=[_zone(70, 10)],
        origins=[Origin("O-01", "origen", 5, 40)],
    )
    result = solve_route(territory)
    assert result.status == "abstencion"
    assert result.reason in {"conector_expuesto", "origen_sin_red", "cobertura_ausente"}
    assert result.coordinates == []


def test_origen_en_destino_red_vacia_y_fuera_de_alcance():
    cell = _cell("c", 0, 0, 0, 0, 100, 100, 0.1)
    zone = _zone(10, 10)
    territory = _territory([cell], [], zones=[zone], origins=[Origin("O-01", "origen", 10, 10)])
    assert solve_route(territory).reason == "origen_en_destino"
    far = _territory(
        [cell],
        [RoadEdge("lejos", "red", (10, 10), (20, 10), 10, exposure_override=0.1)],
        zones=[_zone(400, 400)],
        origins=[Origin("O-01", "origen", 10, 10)],
    )
    assert solve_route(far).reason in {"sin_camino", "origen_sin_red"}
    assert solve_route(far).coordinates == []


def test_calles_paralelas_y_sentido_unico():
    cell = _cell("c", 0, 0, 0, 0, 100, 100, 0.1)
    roads = [
        RoadEdge("puente", "paralela", (10, 10), (80, 10), 70, blocked=True, exposure_override=0.1),
        RoadEdge("calle", "paralela", (10, 10), (80, 10), 90, exposure_override=0.1),
    ]
    result = solve_route(_territory([cell], roads, zones=[_zone(80, 10)]))
    assert result.status == "ruta_de_prueba"
    assert result.edge_ids == ["calle"]
    directed = [
        RoadEdge("ida", "unico", (10, 10), (80, 10), 70, oneway=True, exposure_override=0.1),
    ]
    going = solve_route(_territory([cell], directed, zones=[_zone(80, 10)], origins=[Origin("O-01", "o", 10, 10)]))
    returning = solve_route(_territory([cell], directed, zones=[_zone(10, 10)], origins=[Origin("O-01", "o", 80, 10)]))
    assert going.status == "ruta_de_prueba"
    assert returning.status == "abstencion"
    assert returning.coordinates == []


def test_cruce_sin_nodo_no_conecta():
    cell = _cell("c", 0, 0, 0, 0, 100, 100, 0.1)
    roads = [
        RoadEdge("horizontal", "h", (0, 40), (100, 40), 100, exposure_override=0.1),
        RoadEdge("vertical", "v", (40, 0), (40, 100), 100, exposure_override=0.1),
    ]
    territory = _territory(
        [cell],
        roads,
        zones=[_zone(40, 100)],
        origins=[Origin("O-01", "o", 0, 40)],
    )
    result = solve_route(territory)
    assert result.status == "abstencion"
    assert "vertical" not in result.edge_ids


def test_capa_vencida_no_se_tapa_con_la_fecha_del_territorio():
    cell = _cell("c", 0, 0, 0, 0, 100, 100, 0.1)
    layer = LayerSpec(
        "fwi",
        "FWI",
        "ensayo",
        "ensayo",
        10,
        "local",
        REF_TIME - timedelta(hours=48),
        "vencida",
    )
    fresh = LayerSpec("dem", "DEM", "ensayo", "ensayo", 10, "local", REF_TIME, "fresca")
    others = [
        LayerSpec(name, variable, "ensayo", "ensayo", 10, "local", REF_TIME, "fresca")
        for name, variable in (
            ("ndvi", "NDVI"),
            ("viento", "viento"),
            ("humedad", "humedad"),
            ("red", "red_vial"),
            ("zonas", "zonas_seguras"),
        )
    ]
    territory = _territory(
        [cell],
        [RoadEdge("libre", "bajo", (10, 10), (80, 10), 70, exposure_override=0.1)],
        layers=[layer, fresh, *others],
    )
    territory.observed_at = REF_TIME
    result = solve_route(territory)
    assert result.reason == "datos_vencidos"
    assert "FWI" in result.message
    assert result.coordinates == []


def test_nan_y_fecha_futura_se_abstienen():
    broken = _cell("c", 0, 0, 0, 0, 100, 100, None, fwi=math.nan)
    territory = _territory(
        [broken],
        [RoadEdge("libre", "bajo", (10, 10), (80, 10), 70, exposure_override=0.1)],
    )
    assert solve_route(apply_indices(territory)).reason == "dato_faltante"
    future = run_scenario("fecha_futura")
    assert future["ruta"]["motivo"] == "fecha_futura"
    assert future["ruta"]["coordenadas"] == []
    assert future["territorio"]["antiguedad_horas"] < 0


def test_viento_fuera_de_la_ruta_la_conserva_y_sobre_ella_la_cambia():
    quiet = run_scenario("viento")
    forced = run_scenario("viento_en_corredor")
    base = run_scenario("base")
    assert quiet["ruta"]["aristas"] == base["ruta"]["aristas"]
    assert forced["ruta"]["aristas"] != base["ruta"]["aristas"]
    assert forced["ruta"]["estado"] == "ruta_de_prueba"
    assert forced["ruta"]["uso_operativo"] is False


def test_cerrar_destino_recalcula_sin_geometria_vieja():
    closed = run_scenario("base", cerrar={"ZS-01"})
    assert closed["ruta"]["estado"] == "abstencion"
    assert closed["ruta"]["coordenadas"] == []
    aware = REF_TIME.replace(tzinfo=timezone.utc)
    executed = run_scenario("base", reloj=aware + timedelta(hours=2))
    assert executed["territorio"]["reloj_evaluacion"].startswith("2026-10-21T14:00:00")
    assert executed["ruta"]["estado"] == "ruta_de_prueba"
