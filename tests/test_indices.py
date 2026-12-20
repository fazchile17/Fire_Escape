"""Pruebas de la línea base y de Moran, separadas de cualquier precisión predictiva."""

from datetime import datetime, timezone

from fireescape.config import FORMULA_VERSION, WEIGHTS, ZONE_WEIGHTS
from fireescape.indices import alert_of, apply_indices, moran_i, susceptibility_of
from fireescape.territory import Cell, build_demo_territory


def _cell(**overrides) -> Cell:
    values = dict(
        cell_id="C",
        row=0,
        col=0,
        ring=[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)],
        elevation_m=100,
        ndvi=0.0,
        fwi=0.0,
        humidity=1.0,
        wind_speed_ms=0.0,
        wind_from_deg=270,
        slope_deg=0.0,
        observed_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
    )
    values.update(overrides)
    return Cell(**values)


def test_pesos_suman_uno():
    assert abs(sum(WEIGHTS.values()) - 1) < 1e-12
    assert abs(sum(ZONE_WEIGHTS.values()) - 1) < 1e-12


def test_susceptibilidad_es_explicita_y_reproducible():
    cell = _cell(ndvi=0.4)
    assert susceptibility_of(cell) == 0.1
    assert susceptibility_of(cell) == susceptibility_of(_cell(ndvi=0.4))
    assert FORMULA_VERSION == "baseline-v0.1"


def test_alertas_provisorias():
    assert alert_of(0.2) == "verde"
    assert alert_of(0.33) == "amarillo"
    assert alert_of(0.66) == "rojo"


def test_territorio_demo_separa_destinos():
    territory = apply_indices(build_demo_territory())
    by_id = {zone.zone_id: zone for zone in territory.zones}
    assert by_id["ZS-01"].eligible is True
    assert by_id["ZS-02"].eligible is False
    assert by_id["ZS-03"].eligible is False
    assert by_id["ZS-04"].eligible is False
    assert "resguardo" in by_id["ZS-02"].reason.lower() or "salud" in by_id["ZS-02"].reason.lower()
    assert by_id["ZS-03"].exposure > by_id["ZS-01"].exposure


def test_moran_detecta_bloques_y_no_es_precision():
    values = [0.0 if col < 3 else 1.0 for row in range(6) for col in range(6)]
    neighbors = []
    for row in range(6):
        for col in range(6):
            adjacent = []
            for d_row in (-1, 0, 1):
                for d_col in (-1, 0, 1):
                    if d_row == 0 and d_col == 0:
                        continue
                    next_row, next_col = row + d_row, col + d_col
                    if 0 <= next_row < 6 and 0 <= next_col < 6:
                        adjacent.append(next_row * 6 + next_col)
            neighbors.append(adjacent)
    result = moran_i(values, neighbors, permutations=99, seed=20261021)
    again = moran_i(values, neighbors, permutations=99, seed=20261021)
    assert result.defined
    assert result.statistic is not None and result.statistic > 0.5
    assert result.p_value is not None and result.p_value < 0.05
    assert result.statistic == again.statistic
    assert result.p_value == again.p_value
    assert "precisión" in result.note or "precision" in result.note


def test_moran_tablero_es_negativo_y_campo_constante_no_esta_definido():
    values = [float((row + col) % 2) for row in range(6) for col in range(6)]
    neighbors = []
    for row in range(6):
        for col in range(6):
            adjacent = []
            for d_row, d_col in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                next_row, next_col = row + d_row, col + d_col
                if 0 <= next_row < 6 and 0 <= next_col < 6:
                    adjacent.append(next_row * 6 + next_col)
            neighbors.append(adjacent)
    result = moran_i(values, neighbors, permutations=49, seed=1)
    assert result.statistic is not None and result.statistic < 0
    constant = moran_i([1, 1, 1, 1], [[1, 2], [0, 3], [0, 3], [1, 2]], permutations=10, seed=1)
    assert constant.defined is False
    assert constant.statistic is None


def test_moran_no_imputa_nan_y_un_nodo_aislado_no_define_i():
    missing = moran_i([0.0, float("nan"), 1.0], [[1], [0, 2], [1]], permutations=10, seed=1)
    assert missing.defined is False
    assert missing.statistic is None
    assert "cero" in missing.note
    isolated = moran_i([0.2, 0.8], [[], []], permutations=10, seed=1)
    assert isolated.defined is False
    assert isolated.alternative == "cola_superior"


def test_moran_de_destinos_usa_banda_y_no_es_precision():
    from fireescape.indices import moran_of_safe_zones

    territory = apply_indices(build_demo_territory())
    result = moran_of_safe_zones(territory)
    assert result.neighborhood.startswith("banda_")
    assert result.alternative == "cola_superior"
    assert "precisión" in result.note or "precision" in result.note

