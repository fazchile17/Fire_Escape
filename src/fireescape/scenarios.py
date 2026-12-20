"""Escenarios de laboratorio y contrato JSON de la cadena."""

from __future__ import annotations

import copy
import json
import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from fireescape.config import (
    ALERT_RED,
    ALERT_YELLOW,
    DISCLAIMER,
    EXCLUSION_THRESHOLD,
    FORMULA_VERSION,
    LIMITACIONES,
    MAX_DATA_AGE_HOURS,
    ROUTE_EXPOSURE_MAX,
    ROUTING_VERSION,
    VERSION,
    VERTICAL_EXAGGERATION,
    WEIGHTS,
    ZONE_EXPOSURE_MAX,
    ZONE_WEIGHTS,
    ZONE_WEIGHTS_VERSION,
)
from fireescape.crs import utm_to_wgs84
from fireescape.indices import apply_indices, moran_of_safe_zones, moran_of_territory
from fireescape.routing import profile_edge, solve_route
from fireescape.territory import Territory, build_demo_territory


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    description: str
    blocked_corridors: frozenset[str] = frozenset()
    west_gap: bool = False
    wind_fwi_boost: float = 0.0
    wind_min_col: int = 8
    wind_speed_ms: float | None = None
    age_hours: float = 0.0
    disable_zones: bool = False
    wind_max_col: int | None = None
    future_variable: str | None = None


SCENARIOS: dict[str, Scenario] = {
    "base": Scenario(
        "base",
        "Base",
        "Red completa, viento del oeste y reloj de evaluación coincidente con las capas.",
    ),
    "vias_bloqueadas": Scenario(
        "vias_bloqueadas",
        "Vías bloqueadas",
        "Se corta el corredor oeste entre y=400 m e y=960 m. La ruta de prueba debe buscar otro camino o abstenerse.",
        west_gap=True,
    ),
    "viento": Scenario(
        "viento",
        "Cambio de viento",
        "Aumenta el FWI y la velocidad del viento desde la columna 8 hacia el este. No es un modelo de propagación.",
        wind_fwi_boost=18.0,
        wind_min_col=8,
        wind_speed_ms=16.0,
    ),
    "datos_vencidos": Scenario(
        "datos_vencidos",
        "Datos vencidos",
        "Las capas quedan 48 h más antiguas que el reloj de evaluación. El motor debe abstenerse.",
        age_hours=48.0,
    ),
    "sin_destino_seguro": Scenario(
        "sin_destino_seguro",
        "Sin destino seguro",
        "Los recursos de todos los destinos quedan en cero. El motor debe abstenerse.",
        disable_zones=True,
    ),
    "solo_corredor_expuesto": Scenario(
        "solo_corredor_expuesto",
        "Solo corredor expuesto",
        "Queda únicamente el corredor norte, dentro de la mancha de susceptibilidad.",
        blocked_corridors=frozenset({"oeste", "sur", "medio", "enlace", "retiro"}),
    ),
    "viento_en_corredor": Scenario(
        "viento_en_corredor",
        "Viento sobre el corredor usado",
        "Sube el FWI en las columnas del corredor oeste. No es un modelo de propagación; sirve para ver si la ruta cambia.",
        wind_fwi_boost=45.0,
        wind_min_col=0,
        wind_max_col=3,
        wind_speed_ms=20.0,
    ),
    "fecha_futura": Scenario(
        "fecha_futura",
        "Fecha futura",
        "La capa FWI queda fechada después del reloj. El resto no se adelanta para tapar esa marca.",
        future_variable="FWI",
    ),
}


def apply_scenario(territory: Territory, scenario: Scenario) -> Territory:
    updated = copy.deepcopy(territory)
    if scenario.age_hours:
        updated.observed_at = updated.evaluated_at - timedelta(hours=scenario.age_hours)
        for cell in updated.cells:
            cell.observed_at = updated.observed_at
        for zone in updated.zones:
            zone.observed_at = updated.observed_at
        for layer in updated.layers:
            layer.observed_at = updated.observed_at
    if scenario.future_variable:
        for layer in updated.layers:
            if layer.variable == scenario.future_variable:
                layer.observed_at = updated.evaluated_at + timedelta(hours=24)
    if scenario.wind_fwi_boost:
        for cell in updated.cells:
            above_min = cell.col >= scenario.wind_min_col
            below_max = scenario.wind_max_col is None or cell.col <= scenario.wind_max_col
            if above_min and below_max:
                cell.fwi += scenario.wind_fwi_boost
                if scenario.wind_speed_ms is not None:
                    cell.wind_speed_ms = scenario.wind_speed_ms
    if scenario.disable_zones:
        for zone in updated.zones:
            zone.water = 0.0
            zone.shelter = 0.0
            zone.health = 0.0
            zone.access = 0.0
            zone.capacity_persons = 0.0
    for edge in updated.roads:
        if edge.corridor in scenario.blocked_corridors:
            edge.blocked = True
        if scenario.west_gap and edge.corridor == "oeste":
            low = min(edge.a[1], edge.b[1])
            high = max(edge.a[1], edge.b[1])
            if low >= 400 and high <= 960:
                edge.blocked = True
    return apply_indices(updated, recompute_susceptibility=True)


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def run_scenario(
    name: str,
    territory: Territory | None = None,
    origin_id: str = "O-01",
    reloj: datetime | None = None,
    cerrar: set[str] | None = None,
) -> dict:
    if name not in SCENARIOS:
        raise KeyError(name)
    scenario = SCENARIOS[name]
    base = copy.deepcopy(territory) if territory is not None else build_demo_territory()
    if reloj is not None:
        if reloj.tzinfo is None:
            raise ValueError("El reloj de ejecución debe incluir zona horaria.")
        base.evaluated_at = reloj
    if not base.synthetic and base.mode != "historico":
        raise ValueError("Un territorio no sintético solo se admite en modo historico, y sigue sin ser operativo.")
    prepared = apply_scenario(base, scenario)
    if cerrar:
        for zone in prepared.zones:
            if zone.zone_id in cerrar:
                zone.closed = True
                zone.closure_reason = "Cierre indicado en esta ejecución de laboratorio."
        apply_indices(prepared, recompute_susceptibility=False)
    route = solve_route(prepared, origin_id=origin_id, objective="riesgo")
    by_length = solve_route(prepared, origin_id=origin_id, objective="longitud")
    moran = moran_of_territory(prepared)
    moran_zones = moran_of_safe_zones(prepared)
    moments = [layer.observed_at for layer in prepared.layers] + [cell.observed_at for cell in prepared.cells]
    moments.append(prepared.observed_at)
    oldest = min(moments)
    newest = max(moments)
    if newest > prepared.evaluated_at:
        age_hours = (prepared.evaluated_at - newest).total_seconds() / 3600.0
    else:
        age_hours = (prepared.evaluated_at - oldest).total_seconds() / 3600.0
    alerts = {"verde": 0, "amarillo": 0, "rojo": 0, "sin_dato": 0}
    for cell in prepared.cells:
        alerts[cell.alert or "sin_dato"] += 1

    changed = False
    if name != "base":
        base_route = solve_route(apply_scenario(base, SCENARIOS["base"]), origin_id=origin_id, objective="riesgo")
        changed = route.edge_ids != base_route.edge_ids

    identity = {"version": VERSION, "ruteo": ROUTING_VERSION,
        "territorio": prepared.territory_id, "escenario": scenario.name,
        "origen": origin_id, "reloj": prepared.evaluated_at.isoformat(),
        "cierres": sorted(cerrar or []),
        "celdas": [(c.cell_id,c.susceptibility,c.observed_at.isoformat()) for c in prepared.cells],
        "vias": [(e.edge_id,e.blocked,e.length_m,e.a,e.b) for e in prepared.roads],
        "zonas": [(z.zone_id,z.closed,z.safe_index,z.capacity_available) for z in prepared.zones],
        "ruta": route.edge_ids, "longitud": route.length_m,
        "estado": route.status, "motivo": route.reason}
    digest = hashlib.sha256(json.dumps(identity,sort_keys=True,default=str).encode()).hexdigest()[:16]
    visual = prepared.crs_visual
    return {
        "version": VERSION,
        "formula": FORMULA_VERSION,
        "ruteo": ROUTING_VERSION,
        "ejecucion_id": digest,
        "uso_operativo": False,
        "advertencia": prepared.disclaimer or DISCLAIMER,
        "limitaciones": LIMITACIONES,
        "escenario": {
            "id": scenario.name,
            "titulo": scenario.title,
            "descripcion": scenario.description,
        },
        "fuente_capas": "memoria",
        "territorio": {
            "id": prepared.territory_id,
            "nombre": prepared.name,
            "sintetico": prepared.synthetic,
            "modo": prepared.mode,
            "crs": prepared.crs,
            "crs_visual": visual,
            "srid": prepared.srid,
            "tamano_celda_m": prepared.cell_size_m,
            "semilla": prepared.seed,
            "reloj_evaluacion": prepared.evaluated_at.isoformat(),
            "observado_en": oldest.isoformat(),
            "antiguedad_horas": round(age_hours, 3),
            "ancla_visual": visual,
            "exageracion_vertical": VERTICAL_EXAGGERATION,
        },
        "pesos_susceptibilidad": WEIGHTS,
        "pesos_zona_segura": ZONE_WEIGHTS,
        "version_pesos_zona_segura": ZONE_WEIGHTS_VERSION,
        "umbrales": {
            "alerta": "provisorios_no_validados",
            "amarillo": ALERT_YELLOW,
            "rojo": ALERT_RED,
            "exposicion_maxima_ruta": ROUTE_EXPOSURE_MAX,
            "exclusion_tramo": EXCLUSION_THRESHOLD,
            "exposicion_maxima_destino": ZONE_EXPOSURE_MAX,
            "edad_maxima_horas": MAX_DATA_AGE_HOURS,
            "nota": "Ningún umbral de esta versión está validado por especialistas.",
        },
        "alertas": alerts,
        "moran": {
            "I": None if moran.statistic is None else round(moran.statistic, 6),
            "p_permutacion": None if moran.p_value is None else round(moran.p_value, 6),
            "n": moran.n,
            "permutaciones": moran.permutations,
            "vecindad": moran.neighborhood,
            "pesos": moran.weights,
            "semilla": moran.seed,
            "definido": moran.defined,
            "alternativa": moran.alternative,
            "nota": moran.note,
            "equivale_a_precision": False,
            "cumple_hito_pdf": False,
        },
        "moran_zonas": {
            "I": None if moran_zones.statistic is None else round(moran_zones.statistic, 6),
            "p_permutacion": None if moran_zones.p_value is None else round(moran_zones.p_value, 6),
            "n": moran_zones.n,
            "vecindad": moran_zones.neighborhood,
            "alternativa": moran_zones.alternative,
            "definido": moran_zones.defined,
            "nota": moran_zones.note,
            "equivale_a_precision": False,
        },
        "capas": [
            {
                "nombre": layer.layer_name,
                "variable": layer.variable,
                "fuente": layer.source,
                "licencia": layer.license,
                "resolucion_m": layer.resolution_m,
                "crs": layer.crs,
                "observado_en": layer.observed_at.isoformat(),
                "notas": layer.notes,
                "organismo": layer.organism,
                "url": layer.source_url,
                "checksum_sha256": layer.checksum_sha256,
                "clase": layer.kind,
                "transformaciones": layer.transformations,
                "nodata": layer.nodata,
            }
            for layer in prepared.layers
        ],
        "celdas": [
            {
                "id": cell.cell_id,
                "fila": cell.row,
                "columna": cell.col,
                "anillo": [[point[0], point[1]] for point in cell.ring],
                "anillo_wgs84": None if cell.ring_wgs84 is None else [[point[0], point[1]] for point in cell.ring_wgs84],
                "elevacion_m": _round(cell.elevation_m, 3),
                "ndvi": _round(cell.ndvi, 4),
                "fwi": _round(cell.fwi, 4),
                "humedad": _round(cell.humidity, 4),
                "viento_ms": _round(cell.wind_speed_ms, 3),
                "viento_desde_grados": _round(cell.wind_from_deg, 1),
                "pendiente_grados": _round(cell.slope_deg, 3),
                "susceptibilidad": _round(cell.susceptibility, 4),
                "alerta": cell.alert,
            }
            for cell in prepared.cells
        ],
        "caminos": [
            _camino(prepared, edge)
            for edge in prepared.roads
        ],
        "zonas": [
            {
                "id": zone.zone_id,
                "nombre": zone.name,
                "x": zone.x,
                "y": zone.y,
                "agua": zone.water,
                "resguardo": zone.shelter,
                "salud": zone.health,
                "capacidad_personas": zone.capacity_persons,
                "acceso": zone.access,
                "puntaje_recursos": _round(zone.resource_score, 4),
                "exposicion": _round(zone.exposure, 4),
                "indice_zona_segura": _round(zone.safe_index, 4),
                "elegible_prueba": bool(zone.eligible) and not zone.closed,
                "cerrado": zone.closed,
                "motivo": zone.reason,
                "lon": zone.lon,
                "lat": zone.lat,
            }
            for zone in prepared.zones
        ],
        "origenes": [
            {
                "id": origin.origin_id,
                "nombre": origin.name,
                "x": origin.x,
                "y": origin.y,
                "lon": origin.lon,
                "lat": origin.lat,
            }
            for origin in prepared.origins
        ],
        "ruta": _con_wgs84(prepared, _ruta(route, changed)),
        "comparacion": {
            "criterio_riesgo": "Longitud penalizada por la exposición media, después de aplicar restricciones duras.",
            "criterio_longitud": "Camino más corto de la misma red admisible, sin penalizar la exposición que quedó bajo el umbral de exclusión.",
            "por_riesgo": _con_wgs84(prepared, _ruta(route, None)),
            "por_longitud": _con_wgs84(prepared, _ruta(by_length, None)),
        },
    }


def _camino(territory: Territory, edge) -> dict:
    profile = profile_edge(territory, edge)
    return {
        "id": edge.edge_id,
        "corredor": edge.corridor,
        "a": [edge.a[0], edge.a[1]],
        "b": [edge.b[0], edge.b[1]],
        "a_wgs84": None if edge.a_wgs84 is None else [edge.a_wgs84[0], edge.a_wgs84[1]],
        "b_wgs84": None if edge.b_wgs84 is None else [edge.b_wgs84[0], edge.b_wgs84[1]],
        "longitud_m": _round(edge.length_m, 3),
        "bloqueado": edge.blocked,
        "un_sentido": edge.oneway,
        "exposicion": _round(profile.mean, 4),
        "exposicion_maxima": _round(profile.maximum, 4),
        "longitud_sin_cobertura_m": _round(profile.uncovered_m, 3),
        "admisible": profile.admissible and not edge.blocked,
        "motivo_rechazo": None if profile.admissible else profile.reason,
    }


def _con_wgs84(territory: Territory, route: dict) -> dict:
    if territory.srid != 32719:
        route["coordenadas_wgs84"] = None
        return route
    route["coordenadas_wgs84"] = [
        [utm_to_wgs84(point[0], point[1])[0], utm_to_wgs84(point[0], point[1])[1], point[2]]
        for point in route["coordenadas"]
    ]
    return route


def _ruta(route, changed) -> dict:
    return {
        "estado": route.status,
        "motivo": route.reason,
        "mensaje": route.message,
        "uso_operativo": False,
        "objetivo": route.objective,
        "origen": route.origin_id,
        "destino": route.destination_zone_id,
        "longitud_m": _round(route.length_m, 3),
        "exposicion_media": _round(route.mean_exposure, 4),
        "exposicion_maxima": _round(route.max_exposure, 4),
        "longitud_sin_cobertura_m": _round(route.uncovered_m, 3),
        "coste": _round(route.cost, 3),
        "aristas": route.edge_ids,
        "corredores": route.corridors,
        "reglas": route.rules,
        "coordenadas": [[point[0], point[1], point[2]] for point in route.coordinates],
        "cambia_respecto_a_base": changed,
    }
