"""Territorio sintético y tipos de la cadena. No describe un sitio real."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from fireescape.config import (
    CELL_SIZE_M,
    CRS,
    DISCLAIMER,
    FORMULA_VERSION,
    GRID_N,
    REF_TIME,
    SEED,
    TERRITORY_ID,
)


def clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class LayerSpec:
    layer_name: str
    variable: str
    source: str
    license: str
    resolution_m: float | None
    crs: str
    observed_at: datetime
    notes: str
    organism: str = ""
    source_url: str = ""
    checksum_sha256: str = ""
    kind: str = "simulada"
    transformations: str = ""
    nodata: str = "no_aplica"
    downloaded_at: datetime | None = None


@dataclass
class Cell:
    cell_id: str
    row: int
    col: int
    ring: list[tuple[float, float]]
    elevation_m: float
    ndvi: float
    fwi: float
    humidity: float
    wind_speed_ms: float
    wind_from_deg: float
    slope_deg: float
    observed_at: datetime
    susceptibility: float | None = None
    alert: str | None = None
    ring_wgs84: list[tuple[float, float]] | None = None

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        xs = [point[0] for point in self.ring[:-1]]
        ys = [point[1] for point in self.ring[:-1]]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class RoadEdge:
    edge_id: str
    corridor: str
    a: tuple[float, float]
    b: tuple[float, float]
    length_m: float
    blocked: bool = False
    exposure_override: float | None = None
    oneway: bool = False
    a_wgs84: tuple[float, float] | None = None
    b_wgs84: tuple[float, float] | None = None


@dataclass
class SafeZone:
    zone_id: str
    name: str
    x: float
    y: float
    water: float
    shelter: float
    health: float
    capacity_persons: float
    access: float
    observed_at: datetime
    resource_score: float | None = None
    exposure: float | None = None
    safe_index: float | None = None
    eligible: bool | None = None
    reason: str | None = None
    closed: bool = False
    closure_reason: str | None = None
    capacity_available: float | None = None
    reviewed_at: datetime | None = None
    lon: float | None = None
    lat: float | None = None


@dataclass
class Origin:
    origin_id: str
    name: str
    x: float
    y: float
    lon: float | None = None
    lat: float | None = None


@dataclass
class Territory:
    territory_id: str
    name: str
    synthetic: bool
    disclaimer: str
    seed: int
    cell_size_m: float
    crs: str
    formula_version: str
    observed_at: datetime
    evaluated_at: datetime
    cells: list[Cell]
    roads: list[RoadEdge]
    zones: list[SafeZone]
    origins: list[Origin]
    layers: list[LayerSpec] = field(default_factory=list)
    mode: str = "sintetico"
    crs_visual: str = "local:sin_globo"
    srid: int = 0

    def cell_at(self, x: float, y: float) -> Cell | None:
        for cell in self.cells:
            minx, miny, maxx, maxy = cell.bounds
            if minx <= x < maxx and miny <= y < maxy:
                return cell
        return None

    def cell_by_id(self, cell_id: str) -> Cell:
        for cell in self.cells:
            if cell.cell_id == cell_id:
                return cell
        raise KeyError(cell_id)


def _ring(x0: float, y0: float, size: float) -> list[tuple[float, float]]:
    return [
        (x0, y0),
        (x0 + size, y0),
        (x0 + size, y0 + size),
        (x0, y0 + size),
        (x0, y0),
    ]


def _blob(col: float, row: float, cx: float, cy: float, sigma: float) -> float:
    return math.exp(-((col - cx) ** 2 + (row - cy) ** 2) / (2 * sigma * sigma))


def _add_axis_path(
    roads: list[RoadEdge],
    corridor: str,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    step: float,
) -> None:
    if x0 == x1:
        direction = step if y1 > y0 else -step
        y = y0
        while abs(y - y1) > 1e-6:
            y_next = y + direction
            _append_edge(roads, corridor, (x0, y), (x0, y_next))
            y = y_next
        return
    if y0 == y1:
        direction = step if x1 > x0 else -step
        x = x0
        while abs(x - x1) > 1e-6:
            x_next = x + direction
            _append_edge(roads, corridor, (x, y0), (x_next, y0))
            x = x_next
        return
    raise ValueError("solo se admiten corredores ortogonales en el generador")


def _append_edge(
    roads: list[RoadEdge],
    corridor: str,
    a: tuple[float, float],
    b: tuple[float, float],
) -> None:
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    edge_id = f"E-{corridor}-{int(a[0])}-{int(a[1])}-{int(b[0])}-{int(b[1])}"
    roads.append(RoadEdge(edge_id, corridor, a, b, length))


def _slope_grid(elevation: list[list[float]], size: float) -> list[list[float]]:
    rows = len(elevation)
    cols = len(elevation[0])
    slope = [[0.0 for _ in range(cols)] for _ in range(rows)]
    for row in range(rows):
        for col in range(cols):
            gradients = []
            for d_row, d_col in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                next_row = row + d_row
                next_col = col + d_col
                if 0 <= next_row < rows and 0 <= next_col < cols:
                    gradients.append(abs(elevation[row][col] - elevation[next_row][next_col]) / size)
            rise = max(gradients) if gradients else 0.0
            slope[row][col] = math.degrees(math.atan(rise))
    return slope


def build_demo_territory() -> Territory:
    """Genera SYN-WUI-001: mancha de peligro al noreste y red vial ortogonal."""
    size = CELL_SIZE_M
    count = GRID_N
    observed = REF_TIME
    elevation = [[0.0 for _ in range(count)] for _ in range(count)]
    for row in range(count):
        for col in range(count):
            blob = _blob(col, row, 13.0, 13.0, 2.2)
            elevation[row][col] = 100.0 + 90.0 * blob + 0.4 * row
    slope = _slope_grid(elevation, size)

    cells: list[Cell] = []
    for row in range(count):
        for col in range(count):
            blob = _blob(col, row, 13.0, 13.0, 2.2)
            cells.append(
                Cell(
                    cell_id=f"C-{row:02d}-{col:02d}",
                    row=row,
                    col=col,
                    ring=_ring(col * size, row * size, size),
                    elevation_m=elevation[row][col],
                    ndvi=clip(0.20 + 0.70 * blob, 0.0, 1.0),
                    fwi=3.0 + 42.0 * blob,
                    humidity=clip(0.80 - 0.60 * blob, 0.05, 0.95),
                    wind_speed_ms=6.0,
                    wind_from_deg=270.0,
                    slope_deg=slope[row][col],
                    observed_at=observed,
                )
            )

    roads: list[RoadEdge] = []
    span = count * size
    _add_axis_path(roads, "oeste", 160, 0, 160, span, size)
    _add_axis_path(roads, "sur", 0, 160, span, 160, size)
    _add_axis_path(roads, "norte", 0, 1120, span, 1120, size)
    _add_axis_path(roads, "medio", 640, 160, 640, 1120, size)
    _add_axis_path(roads, "enlace", 160, 960, 640, 960, size)
    _add_axis_path(roads, "retiro", 400, 160, 400, 1120, size)

    zones = [
        SafeZone(
            "ZS-01",
            "Albergue sintético sur",
            160,
            160,
            water=1.0,
            shelter=1.0,
            health=1.0,
            capacity_persons=180,
            access=1.0,
            observed_at=observed,
        ),
        SafeZone(
            "ZS-02",
            "Punto de agua sintético",
            160,
            480,
            water=1.0,
            shelter=0.0,
            health=0.0,
            capacity_persons=20,
            access=0.8,
            observed_at=observed,
        ),
        SafeZone(
            "ZS-03",
            "Refugio sintético dentro de la mancha",
            1040,
            1120,
            water=1.0,
            shelter=1.0,
            health=0.8,
            capacity_persons=150,
            access=0.7,
            observed_at=observed,
        ),
        SafeZone(
            "ZS-04",
            "Predio sintético sin recursos",
            480,
            160,
            water=0.0,
            shelter=0.0,
            health=0.0,
            capacity_persons=0,
            access=0.2,
            observed_at=observed,
        ),
    ]
    origins = [
        Origin("O-01", "Origen sintético noroeste", 160, 1120),
    ]
    source = "Generador sintético fireescape 0.1.0, semilla 20261021"
    license_text = "Generado para ensayo interno. No incorpora datos de terceros."
    notes = "Valor sintético. No es una observación de NDVI, FWI, DEM, viento ni humedad."
    layers = [
        LayerSpec(name, variable, source, license_text, size, CRS, observed, notes)
        for name, variable in (
            ("dem", "DEM"),
            ("ndvi", "NDVI"),
            ("fwi", "FWI"),
            ("viento", "viento"),
            ("humedad", "humedad"),
            ("red_vial", "red_vial"),
            ("zonas_seguras", "zonas_seguras"),
            ("origenes", "origenes"),
        )
    ]
    return Territory(
        territory_id=TERRITORY_ID,
        name="Interfaz urbano-forestal sintética SYN-WUI-001",
        synthetic=True,
        disclaimer=DISCLAIMER,
        seed=SEED,
        cell_size_m=size,
        crs=CRS,
        formula_version=FORMULA_VERSION,
        observed_at=observed,
        evaluated_at=REF_TIME,
        cells=cells,
        roads=roads,
        zones=zones,
        origins=origins,
        layers=layers,
    )
