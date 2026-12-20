"""Persistencia PostgreSQL/PostGIS. La base de trabajo y la de pruebas son distintas."""

from __future__ import annotations

from pathlib import Path

import psycopg

from fireescape.config import DATABASE_URL, FORMULA_VERSION, TEST_DATABASE_URL
from fireescape.indices import apply_indices
from fireescape.territory import (
    Cell,
    LayerSpec,
    Origin,
    RoadEdge,
    SafeZone,
    Territory,
    build_demo_territory,
)

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"
SCHEMA_FILES = (SQL_DIR / "001_schema.sql", SQL_DIR / "002_migracion.sql")
MODES = {"sintetico", "historico", "experimental_georreferenciado"}


def connect(url: str | None = None):
    return psycopg.connect(url or DATABASE_URL, connect_timeout=3)


def ping(url: str | None = None) -> bool:
    try:
        with connect(url) as connection:
            connection.execute("SELECT 1")
        return True
    except Exception:
        return False


def ensure_database(url: str = TEST_DATABASE_URL) -> None:
    name = url.rsplit("/", 1)[-1]
    if not name.replace("_", "").isalnum() or name != "fireescape_test":
        raise ValueError("Solo se crea automáticamente la base aislada fireescape_test.")
    admin = url.rsplit("/", 1)[0] + "/postgres"
    with psycopg.connect(admin, autocommit=True, connect_timeout=3) as connection:
        found = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if found is None:
            connection.execute(f"CREATE DATABASE {name}")


def apply_schema(connection) -> None:
    with connection.cursor() as cursor:
        for path in SCHEMA_FILES:
            for statement in path.read_text(encoding="utf-8").split(";"):
                cleaned = statement.strip()
                if cleaned:
                    cursor.execute(cleaned)


def _polygon_wkt(ring: list[tuple[float, float]]) -> str:
    coords = ", ".join(f"{point[0]} {point[1]}" for point in ring)
    return f"POLYGON(({coords}))"


def _line_wkt(a: tuple[float, float], b: tuple[float, float]) -> str:
    return f"LINESTRING({a[0]} {a[1]}, {b[0]} {b[1]})"


def _point_wkt(x: float, y: float) -> str:
    return f"POINT({x} {y})"


def _pair_text(point: tuple[float, float] | None) -> str | None:
    if point is None:
        return None
    return f"{point[0]} {point[1]}"


def _pairs(text: str | None) -> list[tuple[float, float]] | None:
    if not text:
        return None
    points = []
    for pair in text.split(","):
        pieces = pair.split()
        if len(pieces) >= 2:
            points.append((float(pieces[0]), float(pieces[1])))
    return points or None


def _admit(territory: Territory) -> None:
    if territory.mode not in MODES:
        raise ValueError("El modo del territorio no está definido.")
    if territory.mode == "historico" and territory.synthetic:
        raise ValueError("El modo historico no puede marcarse como sintético.")
    if territory.mode != "historico" and not territory.synthetic:
        raise ValueError("Solo el modo historico puede cargar un territorio no sintético.")


def load_territory(territory: Territory, url: str | None = None) -> None:
    _admit(territory)
    prepared = apply_indices(territory, recompute_susceptibility=True)
    with connect(url) as connection:
        apply_schema(connection)
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM territory WHERE territory_id = %s", (prepared.territory_id,))
            cursor.execute(
                """
                INSERT INTO territory (
                    territory_id, name, synthetic, disclaimer, seed, cell_size_m, crs,
                    formula_version, observed_at, evaluated_at, mode, crs_visual, srid
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    prepared.territory_id,
                    prepared.name,
                    prepared.synthetic,
                    prepared.disclaimer,
                    prepared.seed,
                    prepared.cell_size_m,
                    prepared.crs,
                    prepared.formula_version,
                    prepared.observed_at,
                    prepared.evaluated_at,
                    prepared.mode,
                    prepared.crs_visual,
                    prepared.srid,
                ),
            )
            cursor.executemany(
                """
                INSERT INTO layer_catalog (
                    territory_id, layer_name, variable, source, license, resolution_m,
                    crs, observed_at, notes, organism, source_url, checksum_sha256,
                    kind, transformations, nodata, downloaded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        layer.layer_name,
                        layer.variable,
                        layer.source,
                        layer.license,
                        layer.resolution_m,
                        layer.crs,
                        layer.observed_at,
                        layer.notes,
                        layer.organism,
                        layer.source_url,
                        layer.checksum_sha256,
                        layer.kind,
                        layer.transformations,
                        layer.nodata,
                        layer.downloaded_at,
                    )
                    for layer in prepared.layers
                ],
            )
            cursor.executemany(
                """
                INSERT INTO cell (
                    territory_id, cell_id, row_i, col_j, geom, elevation_m, ndvi, fwi,
                    humidity, wind_speed_ms, wind_from_deg, slope_deg, observed_at, ring_wgs84
                ) VALUES (%s, %s, %s, %s, ST_GeomFromText(%s, %s), %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        cell.cell_id,
                        cell.row,
                        cell.col,
                        _polygon_wkt(cell.ring),
                        prepared.srid,
                        cell.elevation_m,
                        cell.ndvi,
                        cell.fwi,
                        cell.humidity,
                        cell.wind_speed_ms,
                        cell.wind_from_deg,
                        cell.slope_deg,
                        cell.observed_at,
                        None if cell.ring_wgs84 is None else ", ".join(_pair_text(point) for point in cell.ring_wgs84),
                    )
                    for cell in prepared.cells
                ],
            )
            cursor.executemany(
                """
                INSERT INTO road_edge (
                    territory_id, edge_id, corridor, geom, length_m, blocked, oneway, a_wgs84, b_wgs84
                ) VALUES (%s, %s, %s, ST_GeomFromText(%s, %s), %s, %s, %s, %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        edge.edge_id,
                        edge.corridor,
                        _line_wkt(edge.a, edge.b),
                        prepared.srid,
                        edge.length_m,
                        edge.blocked,
                        edge.oneway,
                        _pair_text(edge.a_wgs84),
                        _pair_text(edge.b_wgs84),
                    )
                    for edge in prepared.roads
                ],
            )
            cursor.executemany(
                """
                INSERT INTO safe_zone (
                    territory_id, zone_id, name, geom, water, shelter, health,
                    capacity_persons, access, closed, closure_reason, capacity_available,
                    reviewed_at, lon, lat
                ) VALUES (%s, %s, %s, ST_GeomFromText(%s, %s), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        zone.zone_id,
                        zone.name,
                        _point_wkt(zone.x, zone.y),
                        prepared.srid,
                        zone.water,
                        zone.shelter,
                        zone.health,
                        zone.capacity_persons,
                        zone.access,
                        zone.closed,
                        zone.closure_reason,
                        zone.capacity_available,
                        zone.reviewed_at,
                        zone.lon,
                        zone.lat,
                    )
                    for zone in prepared.zones
                ],
            )
            cursor.executemany(
                """
                INSERT INTO origin_point (territory_id, origin_id, name, geom, lon, lat)
                VALUES (%s, %s, %s, ST_GeomFromText(%s, %s), %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        origin.origin_id,
                        origin.name,
                        _point_wkt(origin.x, origin.y),
                        prepared.srid,
                        origin.lon,
                        origin.lat,
                    )
                    for origin in prepared.origins
                ],
            )
            cursor.executemany(
                """
                INSERT INTO cell_index (
                    territory_id, cell_id, formula_version, susceptibility, alert_level, computed_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        prepared.territory_id,
                        cell.cell_id,
                        FORMULA_VERSION,
                        cell.susceptibility,
                        cell.alert,
                        prepared.evaluated_at,
                    )
                    for cell in prepared.cells
                ],
            )
        connection.commit()


def has_territory(url: str | None = None, territory_id: str = "SYN-WUI-001") -> bool:
    with connect(url) as connection:
        row = connection.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_name = 'territory'"
        ).fetchone()
        if row is None:
            return False
        found = connection.execute(
            "SELECT 1 FROM territory WHERE territory_id = %s",
            (territory_id,),
        ).fetchone()
        return found is not None


def list_territories(url: str | None = None) -> list[str]:
    if not ping(url):
        return []
    with connect(url) as connection:
        row = connection.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_name = 'territory'"
        ).fetchone()
        if row is None:
            return []
        found = connection.execute("SELECT territory_id FROM territory ORDER BY territory_id").fetchall()
    return [item[0] for item in found]


def _points(wkt: str) -> list[tuple[float, float]]:
    inner = wkt[wkt.find("(") :].replace("(", "").replace(")", "")
    points = []
    for pair in inner.split(","):
        pieces = pair.split()
        if len(pieces) >= 2:
            points.append((float(pieces[0]), float(pieces[1])))
    return points


def read_territory(url: str | None = None, territory_id: str = "SYN-WUI-001") -> Territory:
    with connect(url) as connection:
        apply_schema(connection)
        row = connection.execute(
            """
            SELECT territory_id, name, synthetic, disclaimer, seed, cell_size_m, crs,
                   formula_version, observed_at, evaluated_at, mode, crs_visual, srid
            FROM territory WHERE territory_id = %s
            """,
            (territory_id,),
        ).fetchone()
        if row is None:
            raise LookupError(f"No existe el territorio {territory_id} en PostGIS.")
        cells = []
        for item in connection.execute(
            """
            SELECT cell_id, row_i, col_j, ST_AsText(geom), elevation_m, ndvi, fwi,
                   humidity, wind_speed_ms, wind_from_deg, slope_deg, observed_at, ring_wgs84
            FROM cell WHERE territory_id = %s ORDER BY row_i, col_j
            """,
            (territory_id,),
        ).fetchall():
            cells.append(
                Cell(
                    cell_id=item[0],
                    row=item[1],
                    col=item[2],
                    ring=_points(item[3]),
                    elevation_m=item[4],
                    ndvi=item[5],
                    fwi=item[6],
                    humidity=item[7],
                    wind_speed_ms=item[8],
                    wind_from_deg=item[9],
                    slope_deg=item[10],
                    observed_at=item[11] or row[8],
                    ring_wgs84=_pairs(item[12]),
                )
            )
        roads = []
        for item in connection.execute(
            """
            SELECT edge_id, corridor, ST_AsText(geom), length_m, blocked, oneway, a_wgs84, b_wgs84
            FROM road_edge WHERE territory_id = %s ORDER BY edge_id
            """,
            (territory_id,),
        ).fetchall():
            endpoints = _points(item[2])
            geographic_a = _pairs(item[6])
            geographic_b = _pairs(item[7])
            roads.append(
                RoadEdge(
                    edge_id=item[0],
                    corridor=item[1],
                    a=endpoints[0],
                    b=endpoints[1],
                    length_m=item[3],
                    blocked=item[4],
                    oneway=item[5],
                    a_wgs84=None if not geographic_a else geographic_a[0],
                    b_wgs84=None if not geographic_b else geographic_b[0],
                )
            )
        zones = []
        for item in connection.execute(
            """
            SELECT zone_id, name, ST_X(geom), ST_Y(geom), water, shelter, health,
                   capacity_persons, access, closed, closure_reason, capacity_available,
                   reviewed_at, lon, lat
            FROM safe_zone WHERE territory_id = %s ORDER BY zone_id
            """,
            (territory_id,),
        ).fetchall():
            zones.append(
                SafeZone(
                    zone_id=item[0],
                    name=item[1],
                    x=item[2],
                    y=item[3],
                    water=item[4],
                    shelter=item[5],
                    health=item[6],
                    capacity_persons=item[7],
                    access=item[8],
                    observed_at=row[8],
                    closed=item[9],
                    closure_reason=item[10],
                    capacity_available=item[11],
                    reviewed_at=item[12],
                    lon=item[13],
                    lat=item[14],
                )
            )
        origins = []
        for item in connection.execute(
            """
            SELECT origin_id, name, ST_X(geom), ST_Y(geom), lon, lat
            FROM origin_point WHERE territory_id = %s ORDER BY origin_id
            """,
            (territory_id,),
        ).fetchall():
            origins.append(Origin(item[0], item[1], item[2], item[3], item[4], item[5]))
        layers = []
        for item in connection.execute(
            """
            SELECT layer_name, variable, source, license, resolution_m, crs, observed_at, notes,
                   organism, source_url, checksum_sha256, kind, transformations, nodata, downloaded_at
            FROM layer_catalog WHERE territory_id = %s ORDER BY layer_name
            """,
            (territory_id,),
        ).fetchall():
            layers.append(
                LayerSpec(
                    layer_name=item[0],
                    variable=item[1],
                    source=item[2],
                    license=item[3],
                    resolution_m=item[4],
                    crs=item[5],
                    observed_at=item[6],
                    notes=item[7],
                    organism=item[8] or "",
                    source_url=item[9] or "",
                    checksum_sha256=item[10] or "",
                    kind=item[11] or "simulada",
                    transformations=item[12] or "",
                    nodata=item[13] or "no_aplica",
                    downloaded_at=item[14],
                )
            )
        connection.commit()
    return Territory(
        territory_id=row[0],
        name=row[1],
        synthetic=row[2],
        disclaimer=row[3],
        seed=row[4],
        cell_size_m=row[5],
        crs=row[6],
        formula_version=row[7],
        observed_at=row[8],
        evaluated_at=row[9],
        cells=cells,
        roads=roads,
        zones=zones,
        origins=origins,
        layers=layers,
        mode=row[10],
        crs_visual=row[11],
        srid=row[12],
    )


def spatial_zone_hits(url: str | None = None, zone_id: str = "ZS-01", territory_id: str = "SYN-WUI-001") -> list[str]:
    with connect(url) as connection:
        rows = connection.execute(
            """
            SELECT c.cell_id
            FROM cell AS c
            JOIN safe_zone AS z
              ON z.territory_id = c.territory_id
            WHERE z.zone_id = %s
              AND z.territory_id = %s
              AND ST_Intersects(c.geom, z.geom)
            ORDER BY c.cell_id
            """,
            (zone_id, territory_id),
        ).fetchall()
    return [item[0] for item in rows]


def transformed_point(lon: float, lat: float, url: str | None = None) -> tuple[float, float]:
    with connect(url) as connection:
        east, north = connection.execute(
            """
            SELECT ST_X(geom), ST_Y(geom)
            FROM (
                SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 32719) AS geom
            ) AS projected
            """,
            (lon, lat),
        ).fetchone()
    return float(east), float(north)


def demo_matches_database(url: str | None = None) -> bool:
    stored = read_territory(url)
    generated = build_demo_territory()
    if len(stored.cells) != len(generated.cells) or stored.srid != 0:
        return False
    generated_by_id = {cell.cell_id: cell for cell in generated.cells}
    for cell in stored.cells:
        other = generated_by_id[cell.cell_id]
        if abs(cell.fwi - other.fwi) > 1e-9 or abs(cell.ndvi - other.ndvi) > 1e-9:
            return False
        if abs(cell.elevation_m - other.elevation_m) > 1e-6:
            return False
    return {edge.edge_id for edge in stored.roads} == {edge.edge_id for edge in generated.roads}
