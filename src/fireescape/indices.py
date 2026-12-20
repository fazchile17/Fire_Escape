"""Índices de laboratorio. Moran no se usa como métrica de precisión."""

from __future__ import annotations

from dataclasses import dataclass

import math

import numpy as np

from fireescape.config import (
    ALERT_RED,
    ALERT_YELLOW,
    CAPACITY_REF_PERSONS,
    FORMULA_VERSION,
    FWI_SCALE,
    MORAN_PERMUTATIONS,
    RESOURCE_SCORE_MIN,
    SAFE_INDEX_MIN,
    SEED,
    SLOPE_SCALE_DEG,
    WEIGHTS,
    WIND_SCALE_MS,
    ZONE_EXPOSURE_MAX,
    ZONE_WEIGHTS,
)
from fireescape.territory import Cell, Territory, clip


@dataclass(frozen=True)
class MoranResult:
    statistic: float | None
    p_value: float | None
    n: int
    permutations: int
    neighborhood: str
    weights: str
    seed: int
    defined: bool
    note: str
    alternative: str = "cola_superior"


def _unit(value: float, scale: float) -> float:
    if scale <= 0:
        return 0.0
    return clip(value / scale, 0.0, 1.0)


def susceptibility_of(cell: Cell) -> float | None:
    """Línea base explícita. No es un modelo entrenado. Un vacío no se convierte en cero."""
    raw = (cell.fwi, cell.ndvi, cell.slope_deg, cell.humidity, cell.wind_speed_ms)
    if any(value is None or not math.isfinite(value) for value in raw):
        return None
    score = (
        WEIGHTS["fwi"] * _unit(cell.fwi, FWI_SCALE)
        + WEIGHTS["ndvi"] * clip(cell.ndvi, 0.0, 1.0)
        + WEIGHTS["pendiente"] * _unit(cell.slope_deg, SLOPE_SCALE_DEG)
        + WEIGHTS["sequedad"] * clip(1.0 - cell.humidity, 0.0, 1.0)
        + WEIGHTS["viento"] * _unit(cell.wind_speed_ms, WIND_SCALE_MS)
    )
    return clip(score, 0.0, 1.0)


def alert_of(score: float) -> str:
    if score >= ALERT_RED:
        return "rojo"
    if score >= ALERT_YELLOW:
        return "amarillo"
    return "verde"


def resource_score_of(zone) -> float:
    persons = zone.capacity_persons if zone.capacity_available is None else zone.capacity_available
    capacity = clip(persons / CAPACITY_REF_PERSONS, 0.0, 1.0)
    return (
        ZONE_WEIGHTS["salud"] * clip(zone.health, 0.0, 1.0)
        + ZONE_WEIGHTS["resguardo"] * clip(zone.shelter, 0.0, 1.0)
        + ZONE_WEIGHTS["agua"] * clip(zone.water, 0.0, 1.0)
        + ZONE_WEIGHTS["capacidad"] * capacity
        + ZONE_WEIGHTS["acceso"] * clip(zone.access, 0.0, 1.0)
    )


def _zone_reason(score: float, exposure: float, shelter: float, health: float, eligible: bool) -> str:
    if eligible:
        return "Destino de prueba elegible según umbrales provisionales. No es un refugio verificado."
    if shelter < 0.5 and health < 0.5:
        return "Sin resguardo ni servicio de salud suficientes para este ensayo."
    if score < RESOURCE_SCORE_MIN:
        return "Puntaje de recursos inferior al mínimo provisional."
    if exposure > ZONE_EXPOSURE_MAX:
        return "Exposición local superior al umbral provisional."
    return "Índice de zona segura inferior al mínimo provisional."


def apply_indices(territory: Territory, recompute_susceptibility: bool = True) -> Territory:
    for cell in territory.cells:
        if recompute_susceptibility or cell.susceptibility is None:
            cell.susceptibility = susceptibility_of(cell)
        cell.alert = None if cell.susceptibility is None else alert_of(cell.susceptibility)
    for zone in territory.zones:
        cell = territory.cell_at(zone.x, zone.y)
        exposure = 1.0 if cell is None or cell.susceptibility is None else cell.susceptibility
        score = resource_score_of(zone)
        safe_index = score * (1.0 - exposure)
        has_support = zone.shelter >= 0.5 or zone.health >= 0.5
        eligible = (
            not zone.closed
            and has_support
            and score >= RESOURCE_SCORE_MIN
            and safe_index >= SAFE_INDEX_MIN
            and exposure <= ZONE_EXPOSURE_MAX
        )
        zone.resource_score = score
        zone.exposure = exposure
        zone.safe_index = safe_index
        zone.eligible = eligible
        if zone.closed:
            zone.reason = zone.closure_reason or "Destino cerrado en este ensayo. No es un refugio confirmado."
        else:
            zone.reason = _zone_reason(score, exposure, zone.shelter, zone.health, eligible)
    territory.formula_version = FORMULA_VERSION
    return territory


def queen_neighbors(territory: Territory) -> list[list[int]]:
    index = {(cell.row, cell.col): position for position, cell in enumerate(territory.cells)}
    neighbors: list[list[int]] = []
    for cell in territory.cells:
        adjacent = []
        for d_row in (-1, 0, 1):
            for d_col in (-1, 0, 1):
                if d_row == 0 and d_col == 0:
                    continue
                found = index.get((cell.row + d_row, cell.col + d_col))
                if found is not None:
                    adjacent.append(found)
        neighbors.append(adjacent)
    return neighbors


def moran_i(
    values: list[float] | np.ndarray,
    neighbors: list[list[int]],
    permutations: int = MORAN_PERMUTATIONS,
    seed: int = SEED,
) -> MoranResult:
    """I de Moran global con pesos estandarizados por fila y permutaciones.

    El valor p cuenta permutaciones con I mayor o igual al observado,
    más uno en numerador y denominador. No es una precisión de clasificación.
    """
    observed = np.asarray(values, dtype=float)
    count = int(observed.shape[0])
    note = (
        "Hipótesis de permutación de cola superior: se cuentan las permutaciones con I mayor o igual al observado. "
        "No equivale a precisión, recall ni F1, y no acredita el hito Moran ≥ 0,5 del PDF."
    )
    if not np.isfinite(observed).all():
        return MoranResult(
            None,
            None,
            count,
            permutations,
            "reina",
            "estandarizados por fila",
            seed,
            False,
            "Hay valores faltantes o no finitos. No se imputan como cero. " + note,
        )
    if count == 0 or count != len(neighbors):
        return MoranResult(None, None, count, permutations, "reina", "fila", seed, False, note)
    deviation = observed - observed.mean()
    denominator = float(np.dot(deviation, deviation))
    weight_total = 0.0
    for adjacent in neighbors:
        if adjacent:
            weight_total += 1.0
    if denominator == 0.0 or weight_total == 0.0:
        return MoranResult(
            None,
            None,
            count,
            permutations,
            "reina",
            "estandarizados por fila",
            seed,
            False,
            "Campo constante o sin vecinos: I no está definido. " + note,
        )

    def statistic(vector: np.ndarray) -> float:
        lagged = np.zeros(count)
        for position, adjacent in enumerate(neighbors):
            if not adjacent:
                continue
            weight = 1.0 / len(adjacent)
            lagged[position] = weight * vector[adjacent].sum()
        return (count / weight_total) * float(np.dot(vector, lagged)) / float(np.dot(vector, vector))

    observed_i = statistic(deviation)
    generator = np.random.default_rng(seed)
    extreme = 0
    for _ in range(permutations):
        permuted = statistic(generator.permutation(deviation))
        if permuted >= observed_i:
            extreme += 1
    p_value = (extreme + 1) / (permutations + 1)
    return MoranResult(
        observed_i,
        p_value,
        count,
        permutations,
        "reina",
        "estandarizados por fila",
        seed,
        True,
        note,
    )


def moran_of_territory(territory: Territory) -> MoranResult:
    if any(cell.susceptibility is None or not math.isfinite(cell.susceptibility) for cell in territory.cells):
        kept = [
            cell
            for cell in territory.cells
            if cell.susceptibility is not None and math.isfinite(cell.susceptibility)
        ]
        index = {(cell.row, cell.col): position for position, cell in enumerate(kept)}
        neighbors: list[list[int]] = []
        for cell in kept:
            adjacent = []
            for d_row in (-1, 0, 1):
                for d_col in (-1, 0, 1):
                    if d_row == 0 and d_col == 0:
                        continue
                    found = index.get((cell.row + d_row, cell.col + d_col))
                    if found is not None:
                        adjacent.append(found)
            neighbors.append(adjacent)
        result = moran_i([cell.susceptibility for cell in kept], neighbors)
        return result
    return moran_i([cell.susceptibility for cell in territory.cells], queen_neighbors(territory))


def moran_of_safe_zones(territory: Territory, band_m: float = 400.0) -> MoranResult:
    """Autocorrelación de puntos con vecindad por distancia. No valida el índice."""
    zones = [
        zone
        for zone in territory.zones
        if zone.safe_index is not None and math.isfinite(zone.safe_index)
    ]
    note = "Vecindad por banda de distancia entre destinos de prueba. No es precisión ni un refugio confirmado."
    if len(zones) < 3:
        return MoranResult(None, None, len(zones), 0, f"banda_{band_m:g}m", "binaria", 0, False, note)
    neighbors: list[list[int]] = []
    for position, zone in enumerate(zones):
        adjacent = []
        for other_position, other in enumerate(zones):
            if position == other_position:
                continue
            if math.hypot(zone.x - other.x, zone.y - other.y) <= band_m:
                adjacent.append(other_position)
        neighbors.append(adjacent)
    result = moran_i([zone.safe_index for zone in zones], neighbors, permutations=99, seed=20261021)
    return MoranResult(
        result.statistic,
        result.p_value,
        result.n,
        result.permutations,
        f"banda_{band_m:g}m",
        result.weights,
        result.seed,
        result.defined,
        note + " " + result.note,
    )
