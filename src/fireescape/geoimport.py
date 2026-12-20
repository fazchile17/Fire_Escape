"""Importador del fixture PILOTO-EXP-001. No descarga fuentes oficiales ni inventa URLs."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from fireescape.config import CRITICAL_VARIABLES, PILOT_ID, REF_TIME
from fireescape.crs import utm_to_wgs84, wgs84_to_utm, zone_of
from fireescape.territory import Cell, LayerSpec, Origin, RoadEdge, SafeZone, Territory

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "datos" / "PILOTO-EXP-001.geojson"
ANCHOR_LON = -70.65
ANCHOR_LAT = -33.45
CELL_M = 80.0
DISCLAIMER_PILOTO = (
    "PILOTO-EXP-001 usa coordenadas de un recorte en Chile solo como marco. "
    "La red, los destinos y las capas ambientales son simulados. "
    "No hay FWI observado ni un refugio oficial. No es una recomendación de evacuación."
)


def _ring_xy(x: float, y: float, size: float) -> list[tuple[float, float]]:
    return [(x, y), (x + size, y), (x + size, y + size), (x, y + size), (x, y)]


def construir_coleccion() -> dict:
    if zone_of(ANCHOR_LON) != 19:
        raise ValueError("El ancla del piloto debe caer en la zona UTM 19.")
    east, north = wgs84_to_utm(ANCHOR_LON, ANCHOR_LAT)
    features = []
    for row in range(2):
        for col in range(2):
            x = east + col * CELL_M
            y = north + row * CELL_M
            ring = _ring_xy(x, y, CELL_M)
            geographic = [list(utm_to_wgs84(point[0], point[1])) for point in ring]
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "tipo": "celda",
                        "id": f"P-{row}-{col}",
                        "fila": row,
                        "columna": col,
                        "elevacion_m": 540.0 + row + col,
                        "ndvi": 0.22,
                        "fwi": 4.0,
                        "humedad": 0.82,
                        "viento_ms": 4.0,
                        "viento_desde": 270.0,
                        "pendiente_grados": 3.0,
                        "clase": "simulada",
                    },
                    "geometry": {"type": "Polygon", "coordinates": [geographic]},
                }
            )
    start = (east + 10.0, north + 10.0)
    end = (east + 10.0, north + 150.0)
    side = (east + 70.0, north + 70.0)
    features.append(
        {
            "type": "Feature",
            "properties": {"tipo": "camino", "id": "via-oeste", "corredor": "oeste", "un_sentido": False, "clase": "simulada"},
            "geometry": {
                "type": "LineString",
                "coordinates": [list(utm_to_wgs84(*start)), list(utm_to_wgs84(*end))],
            },
        }
    )
    features.append(
        {
            "type": "Feature",
            "properties": {"tipo": "origen", "id": "O-01", "nombre": "Origen de ensayo", "clase": "simulada"},
            "geometry": {"type": "Point", "coordinates": list(utm_to_wgs84(*start))},
        }
    )
    features.append(
        {
            "type": "Feature",
            "properties": {
                "tipo": "destino",
                "id": "D-01",
                "nombre": "Candidato de ensayo con salud",
                "agua": 1.0,
                "resguardo": 1.0,
                "salud": 1.0,
                "capacidad_personas": 80.0,
                "capacidad_disponible": 40.0,
                "acceso": 1.0,
                "clase": "simulada",
            },
            "geometry": {"type": "Point", "coordinates": list(utm_to_wgs84(*end))},
        }
    )
    features.append(
        {
            "type": "Feature",
            "properties": {
                "tipo": "destino",
                "id": "D-02",
                "nombre": "Punto de agua de ensayo",
                "agua": 1.0,
                "resguardo": 0.0,
                "salud": 0.0,
                "capacidad_personas": 0.0,
                "capacidad_disponible": 0.0,
                "acceso": 0.6,
                "clase": "simulada",
            },
            "geometry": {"type": "Point", "coordinates": list(utm_to_wgs84(*side))},
        }
    )
    return {
        "type": "FeatureCollection",
        "fireescape": {
            "territorio": PILOT_ID,
            "nombre": "Recorte experimental simulado",
            "crs_entrada": "EPSG:4326",
            "crs_metrico": "EPSG:32719",
            "modo": "experimental_georreferenciado",
            "clase": "simulada",
            "licencia": "fixture de laboratorio; no proviene de un organismo ni de una URL oficial",
            "observado_en": REF_TIME.isoformat(),
            "ancla_wgs84": [ANCHOR_LON, ANCHOR_LAT],
            "contrato": [
                "red vial simulada",
                "area de celdas",
                "destinos candidatos",
                "atributos ambientales simulados en cada celda",
            ],
        },
        "features": features,
    }


def guardar_fixture(path: Path = FIXTURE_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(construir_coleccion(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _checksum(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _moment(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("La fecha del fixture debe incluir zona horaria.")
    return parsed.astimezone(timezone.utc)


def cargar_piloto(path: Path = FIXTURE_PATH) -> Territory:
    raw = path.read_bytes()
    return interpretar(json.loads(raw.decode("utf-8")), _checksum(raw), path.name)


def interpretar(collection: dict, checksum: str, source_name: str) -> Territory:
    header = collection.get("fireescape") or {}
    if collection.get("type") != "FeatureCollection":
        raise ValueError("El contrato pide un FeatureCollection.")
    if header.get("crs_entrada") != "EPSG:4326" or header.get("crs_metrico") != "EPSG:32719":
        raise ValueError("El piloto entra en EPSG:4326 y se proyecta a EPSG:32719.")
    if header.get("modo") != "experimental_georreferenciado":
        raise ValueError("Este importador solo acepta el modo experimental georreferenciado.")
    if header.get("clase") != "simulada":
        raise ValueError("Sin una fuente real verificada, el fixture debe declararse simulado.")
    observed = _moment(header["observado_en"])
    cells = []
    roads = []
    zones = []
    origins = []
    for feature in collection.get("features", []):
        props = feature.get("properties") or {}
        if props.get("clase") != "simulada":
            raise ValueError("Una entidad del piloto no está marcada como simulada.")
        geometry = feature.get("geometry") or {}
        kind = props.get("tipo")
        if kind == "celda":
            if geometry.get("type") != "Polygon" or len(geometry.get("coordinates", [])) != 1:
                raise ValueError("Cada celda debe ser un Polygon rectangular sin huecos.")
            ring_geo = geometry["coordinates"][0]
            projected = [wgs84_to_utm(point[0], point[1]) for point in ring_geo]
            cells.append(
                Cell(
                    cell_id=props["id"],
                    row=int(props["fila"]),
                    col=int(props["columna"]),
                    ring=projected,
                    ring_wgs84=[(point[0], point[1]) for point in ring_geo],
                    elevation_m=float(props["elevacion_m"]),
                    ndvi=float(props["ndvi"]),
                    fwi=float(props["fwi"]),
                    humidity=float(props["humedad"]),
                    wind_speed_ms=float(props["viento_ms"]),
                    wind_from_deg=float(props["viento_desde"]),
                    slope_deg=float(props["pendiente_grados"]),
                    observed_at=observed,
                )
            )
        elif kind == "camino":
            coordinates = geometry["coordinates"]
            if len(coordinates) != 2:
                raise ValueError("El contrato mínimo admite tramos de dos vértices.")
            a_geo, b_geo = coordinates
            a = wgs84_to_utm(a_geo[0], a_geo[1])
            b = wgs84_to_utm(b_geo[0], b_geo[1])
            roads.append(
                RoadEdge(
                    edge_id=props["id"],
                    corridor=props.get("corredor", "ensayo"),
                    a=a,
                    b=b,
                    length_m=math.hypot(b[0] - a[0], b[1] - a[1]),
                    oneway=bool(props.get("un_sentido", False)),
                    a_wgs84=(a_geo[0], a_geo[1]),
                    b_wgs84=(b_geo[0], b_geo[1]),
                )
            )
        elif kind == "destino":
            lon, lat = geometry["coordinates"]
            x, y = wgs84_to_utm(lon, lat)
            zones.append(
                SafeZone(
                    zone_id=props["id"],
                    name=props["nombre"],
                    x=x,
                    y=y,
                    water=float(props["agua"]),
                    shelter=float(props["resguardo"]),
                    health=float(props["salud"]),
                    capacity_persons=float(props["capacidad_personas"]),
                    access=float(props["acceso"]),
                    observed_at=observed,
                    capacity_available=float(props["capacidad_disponible"]),
                    reviewed_at=observed,
                    lon=lon,
                    lat=lat,
                )
            )
        elif kind == "origen":
            lon, lat = geometry["coordinates"]
            x, y = wgs84_to_utm(lon, lat)
            origins.append(Origin(props["id"], props["nombre"], x, y, lon, lat))
        else:
            raise ValueError("Tipo de entidad no incluido en el contrato mínimo.")
    if not cells or not roads or not zones or not origins:
        raise ValueError("El contrato mínimo exige celdas, red, destinos y un origen.")
    layers = []
    for variable, name in (
        ("DEM", "dem"),
        ("NDVI", "ndvi"),
        ("FWI", "fwi"),
        ("viento", "viento"),
        ("humedad", "humedad"),
        ("red_vial", "red"),
        ("zonas_seguras", "destinos"),
    ):
        layers.append(
            LayerSpec(
                layer_name=name,
                variable=variable,
                source=source_name,
                license=header["licencia"],
                resolution_m=CELL_M,
                crs="EPSG:32719",
                observed_at=observed,
                notes="Atributo simulado del fixture. No se descargó de un organismo.",
                organism="laboratorio",
                source_url="",
                checksum_sha256=checksum,
                kind="simulada",
                transformations="EPSG:4326 a EPSG:32719 con la proyección UTM 19S de este proyecto",
                nodata="rechazo; no se imputa cero",
                downloaded_at=observed,
            )
        )
    missing = [variable for variable in CRITICAL_VARIABLES if variable not in {layer.variable for layer in layers}]
    if missing:
        raise ValueError(f"Faltan capas críticas: {', '.join(missing)}")
    territory = Territory(
        territory_id=header.get("territorio", PILOT_ID),
        name=header.get("nombre", PILOT_ID),
        synthetic=True,
        disclaimer=DISCLAIMER_PILOTO,
        seed=20261022,
        cell_size_m=CELL_M,
        crs="EPSG:32719",
        formula_version="baseline-v0.1",
        observed_at=observed,
        evaluated_at=observed,
        cells=cells,
        roads=roads,
        zones=zones,
        origins=origins,
        layers=layers,
        mode="experimental_georreferenciado",
        crs_visual="EPSG:4326",
        srid=32719,
    )
    validar_grilla(territory)
    _validar_cobertura(territory)
    return territory


def _validar_cobertura(territory: Territory) -> None:
    for edge in territory.roads:
        for point in (edge.a, edge.b):
            if territory.cell_at(point[0], point[1]) is None:
                raise ValueError(f"El tramo {edge.edge_id} sale de la cobertura de celdas.")
        if edge.length_m <= 0:
            raise ValueError(f"El tramo {edge.edge_id} no tiene longitud positiva.")
    for zone in territory.zones:
        if territory.cell_at(zone.x, zone.y) is None:
            raise ValueError(f"El destino {zone.zone_id} queda fuera de las celdas.")
    moments = [layer.observed_at for layer in territory.layers]
    if max(moments) > territory.evaluated_at or min(moments) != max(moments):
        raise ValueError("Las capas del fixture no están alineadas en el tiempo.")


def validar_grilla(territory: Territory) -> None:
    """Contrato de laboratorio: rectángulos métricos alineados, sin solapes."""
    ids = set()
    for collection in (territory.cells, territory.roads, territory.zones, territory.origins):
        ids.clear()
        for item in collection:
            identifier = next(getattr(item, attr) for attr in
                ("cell_id", "edge_id", "zone_id", "origin_id") if hasattr(item, attr))
            if identifier in ids:
                raise ValueError("IDs duplicados dentro de una capa.")
            ids.add(identifier)
    boxes = []
    for cell in territory.cells:
        if any(not math.isfinite(v) for point in cell.ring for v in point):
            raise ValueError("Coordenadas no finitas.")
        if len(cell.ring) != 5 or math.dist(cell.ring[0], cell.ring[-1]) > .002:
            raise ValueError("Celda no rectangular o anillo abierto.")
        minx, miny, maxx, maxy = cell.bounds
        if maxx - minx <= .001 or maxy - miny <= .001:
            raise ValueError("Celda rectangular sin área.")
        corners = {(round((x-minx)/(maxx-minx)), round((y-miny)/(maxy-miny))) for x,y in cell.ring[:-1]}
        if len(corners) != 4:
            raise ValueError("Celda no rectangular.")
        for x,y in cell.ring:
            if min(abs(x-minx),abs(x-maxx)) > .002 or min(abs(y-miny),abs(y-maxy)) > .002:
                raise ValueError("Sólo se admiten celdas rectangulares alineadas.")
        for a,b in zip(cell.ring,cell.ring[1:]):
            if abs(a[0]-b[0]) > .002 and abs(a[1]-b[1]) > .002:
                raise ValueError("Celda no rectangular: lado diagonal.")
        for a,b,c,d in boxes:
            if min(maxx,c)-max(minx,a) > .002 and min(maxy,d)-max(miny,b) > .002:
                raise ValueError("Celdas con solapes.")
        boxes.append((minx,miny,maxx,maxy))
    for edge in territory.roads:
        if not all(math.isfinite(v) for point in (edge.a,edge.b) for v in point):
            raise ValueError("Coordenadas no finitas en red.")
    for point in [*territory.zones,*territory.origins]:
        if not math.isfinite(point.x) or not math.isfinite(point.y):
            raise ValueError("Coordenadas no finitas en puntos.")
