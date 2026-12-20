"""Ruteo de laboratorio v0.2.

La exposición de un tramo es la de todas las celdas que atraviesa, ponderada por
longitud. Un cruce de zona excluida no se compensa con una media baja. El grafo
es dirigido y admite calles paralelas. Los umbrales no están validados por expertos.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import networkx as nx

from fireescape.config import (
    BETA,
    ACCESS_CONNECTOR_MAX_M,
    COVERAGE_TOLERANCE_M,
    CRITICAL_VARIABLES,
    EXCLUSION_THRESHOLD,
    MAX_DATA_AGE_HOURS,
    ROUTE_EXPOSURE_MAX,
    SNAP_M,
    TERMINAL_METERS,
)
from fireescape.territory import RoadEdge, Territory


@dataclass
class ExposureProfile:
    mean: float
    maximum: float
    length_m: float
    uncovered_m: float
    admissible: bool
    reason: str | None = None


@dataclass
class RouteResult:
    status: str
    reason: str | None
    message: str
    origin_id: str
    destination_zone_id: str | None = None
    length_m: float | None = None
    mean_exposure: float | None = None
    max_exposure: float | None = None
    uncovered_m: float | None = None
    cost: float | None = None
    coordinates: list[tuple[float, float, float]] = field(default_factory=list)
    edge_ids: list[str] = field(default_factory=list)
    corridors: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    operational_use: bool = False
    objective: str = "riesgo"


@dataclass
class _Use:
    key: str
    edge_id: str
    corridor: str
    length: float
    mean: float
    maximum: float
    uncovered: float
    weight: float
    start: tuple[float, float]
    end: tuple[float, float]


def _key(point: tuple[float, float]) -> tuple[float, float]:
    return (float(round(point[0], 3)), float(round(point[1], 3)))


def _is_xy(node: object) -> bool:
    return (
        isinstance(node, tuple)
        and len(node) == 2
        and isinstance(node[0], (int, float))
        and not isinstance(node[0], bool)
        and isinstance(node[1], (int, float))
        and not isinstance(node[1], bool)
    )


def _finite(value: float | None) -> bool:
    return value is not None and isinstance(value, (int, float)) and math.isfinite(value)


def _cross(ax: float, ay: float, bx: float, by: float, level: float, horizontal: bool) -> float | None:
    start = ay if horizontal else ax
    end = by if horizontal else bx
    if abs(end - start) < 1e-12:
        return None
    t = (level - start) / (end - start)
    if 0.0 < t < 1.0:
        return t
    return None


def segment_parts(territory: Territory, ax: float, ay: float, bx: float, by: float) -> list[tuple[str | None, float, float | None]]:
    """Parte el segmento en las fronteras de las celdas. No muestrea solo el punto medio."""
    length = math.hypot(bx - ax, by - ay)
    if length <= 1e-9:
        cell = territory.cell_at(ax, ay)
        susceptibility = None if cell is None or not _finite(cell.susceptibility) else cell.susceptibility
        return [(None if cell is None else cell.cell_id, 0.0, susceptibility)]
    cuts = {0.0, 1.0}
    for cell in territory.cells:
        minx, miny, maxx, maxy = cell.bounds
        for boundary in (minx, maxx):
            found = _cross(ax, ay, bx, by, boundary, horizontal=False)
            if found is not None:
                cuts.add(found)
        for boundary in (miny, maxy):
            found = _cross(ax, ay, bx, by, boundary, horizontal=True)
            if found is not None:
                cuts.add(found)
    ordered = sorted(cuts)
    parts: list[tuple[str | None, float, float | None]] = []
    for left, right in zip(ordered, ordered[1:]):
        if right - left <= 1e-12:
            continue
        middle = (left + right) / 2.0
        x = ax + (bx - ax) * middle
        y = ay + (by - ay) * middle
        piece = length * (right - left)
        cell = territory.cell_at(x, y)
        if cell is None or not _finite(cell.susceptibility):
            parts.append((None, piece, None))
        else:
            parts.append((cell.cell_id, piece, cell.susceptibility))
    return parts


def profile_edge(territory: Territory, edge: RoadEdge) -> ExposureProfile:
    geometric = math.hypot(edge.b[0] - edge.a[0], edge.b[1] - edge.a[1])
    scale = 1.0 if geometric <= 1e-9 else edge.length_m / geometric
    if edge.exposure_override is not None:
        if not _finite(edge.exposure_override):
            return ExposureProfile(1.0, 1.0, edge.length_m, edge.length_m, False, "dato_faltante")
        value = max(0.0, min(1.0, float(edge.exposure_override)))
        reason = "zona_excluida" if value >= EXCLUSION_THRESHOLD else None
        return ExposureProfile(value, value, edge.length_m, 0.0, reason is None, reason)
    parts = segment_parts(territory, edge.a[0], edge.a[1], edge.b[0], edge.b[1])
    uncovered = sum(length * scale for _cell, length, susceptibility in parts if susceptibility is None and length > 0)
    covered = [(length * scale, susceptibility) for _cell, length, susceptibility in parts if susceptibility is not None]
    covered_length = sum(length for length, _susceptibility in covered)
    if covered_length <= 1e-9:
        return ExposureProfile(1.0, 1.0, edge.length_m, max(edge.length_m, uncovered), False, "cobertura_ausente")
    mean = sum(length * susceptibility for length, susceptibility in covered) / covered_length
    maximum = max(susceptibility for _length, susceptibility in covered)
    reason = None
    if uncovered > COVERAGE_TOLERANCE_M:
        reason = "cobertura_ausente"
    elif maximum >= EXCLUSION_THRESHOLD:
        reason = "zona_excluida"
    return ExposureProfile(mean, maximum, covered_length + uncovered, uncovered, reason is None, reason)


def edge_exposure(territory: Territory, edge: RoadEdge) -> float:
    return profile_edge(territory, edge).mean


def _abstain(origin_id: str, reason: str, message: str) -> RouteResult:
    return RouteResult(
        status="abstencion",
        reason=reason,
        message=message,
        origin_id=origin_id,
        coordinates=[],
        rules=_rules(),
    )


def _rules() -> list[str]:
    return [
        "grafo_dirigido_con_aristas_paralelas",
        "exposicion_integrada_por_longitud",
        f"exclusion_provisional_{EXCLUSION_THRESHOLD}",
        f"tope_medio_provisional_{ROUTE_EXPOSURE_MAX}",
        "cobertura_critica_obligatoria",
        "cruce_geometrico_sin_nodo_no_conecta",
    ]


def revisar_tiempo_y_datos(territory: Territory) -> tuple[str, str] | None:
    for cell in territory.cells:
        for value in (cell.ndvi, cell.fwi, cell.humidity, cell.elevation_m, cell.wind_speed_ms, cell.slope_deg):
            if not _finite(value):
                return (
                    "dato_faltante",
                    "Hay celdas con valores vacíos o no numéricos. No se imputan como cero y el motor no entrega una ruta.",
                )
    clock = territory.evaluated_at
    if clock.tzinfo is None:
        return ("reloj_invalido", "El reloj de evaluación no tiene zona horaria UTC.")

    def revisar(moment, nombre: str) -> tuple[str, str] | None:
        if moment.tzinfo is None:
            return ("reloj_invalido", f"La fecha de {nombre} no tiene zona horaria.")
        if moment > clock:
            return (
                "fecha_futura",
                f"La capa {nombre} está fechada después del reloj de evaluación. El motor no entrega una ruta.",
            )
        age = (clock - moment).total_seconds() / 3600.0
        if age > MAX_DATA_AGE_HOURS:
            return (
                "datos_vencidos",
                f"La capa {nombre} supera {MAX_DATA_AGE_HOURS:g} h ({age:.1f} h). El motor no entrega una ruta.",
            )
        return None

    if territory.layers:
        present = {layer.variable for layer in territory.layers}
        for variable in CRITICAL_VARIABLES:
            if variable not in present:
                return (
                    "capa_faltante",
                    f"Falta la capa crítica {variable}. El motor no entrega una ruta.",
                )
        for layer in territory.layers:
            if layer.variable in CRITICAL_VARIABLES:
                problem = revisar(layer.observed_at, layer.variable)
                if problem:
                    return problem
        for cell in territory.cells:
            problem = revisar(cell.observed_at, f"celda {cell.cell_id}")
            if problem:
                return problem
    else:
        problem = revisar(territory.observed_at, "territorio de ensayo")
        if problem:
            return problem
    return None


def _add_use(graph: nx.MultiDiGraph, start, end, use: _Use) -> None:
    graph.add_edge(
        start,
        end,
        key=use.key,
        use=use,
        weight=use.weight,
        length=use.length,
    )


def _road_graph(territory: Territory) -> tuple[nx.MultiDiGraph, list[str]]:
    graph: nx.MultiDiGraph = nx.MultiDiGraph()
    rejected: list[str] = []
    for edge in territory.roads:
        if edge.blocked:
            rejected.append("bloqueo_vial")
            continue
        profile = profile_edge(territory, edge)
        if not profile.admissible:
            rejected.append(profile.reason or "no_admisible")
            continue
        weight = profile.length_m * (1.0 + BETA * profile.mean)
        forward = _Use(
            key=f"{edge.edge_id}:ab",
            edge_id=edge.edge_id,
            corridor=edge.corridor,
            length=profile.length_m,
            mean=profile.mean,
            maximum=profile.maximum,
            uncovered=profile.uncovered_m,
            weight=weight,
            start=_key(edge.a),
            end=_key(edge.b),
        )
        _add_use(graph, forward.start, forward.end, forward)
        if not edge.oneway:
            backward = _Use(
                key=f"{edge.edge_id}:ba",
                edge_id=edge.edge_id,
                corridor=edge.corridor,
                length=profile.length_m,
                mean=profile.mean,
                maximum=profile.maximum,
                uncovered=profile.uncovered_m,
                weight=weight,
                start=_key(edge.b),
                end=_key(edge.a),
            )
            _add_use(graph, backward.start, backward.end, backward)
    return graph, rejected


def _connector(territory: Territory, start: tuple[float, float], end: tuple[float, float], edge_id: str) -> ExposureProfile:
    length = math.dist(start, end)
    def cross(a, b):
        return a[0] * b[1] - a[1] * b[0]
    direction = (end[0] - start[0], end[1] - start[1])
    for edge in territory.roads:
        if not edge.blocked:
            continue
        other = (edge.b[0] - edge.a[0], edge.b[1] - edge.a[1])
        offset = (edge.a[0] - start[0], edge.a[1] - start[1])
        denominator = cross(direction, other)
        blocked = False
        if abs(denominator) > 1e-10:
            t, u = cross(offset, other) / denominator, cross(offset, direction) / denominator
            blocked = 1e-6 < t < 1 - 1e-6 and -1e-6 <= u <= 1 + 1e-6
        elif length > 1e-6 and abs(cross(offset, direction)) < 1e-8:
            squared = length * length
            t1 = (offset[0] * direction[0] + offset[1] * direction[1]) / squared
            t2 = t1 + (other[0] * direction[0] + other[1] * direction[1]) / squared
            blocked = min(max(t1, t2), 1) - max(min(t1, t2), 0) > 1e-6
        if blocked:
            return ExposureProfile(1, 1, length, 0, False, "bloqueo_vial")
    fake = RoadEdge(edge_id, "acceso", start, end, length)
    return profile_edge(territory, fake)


def _anchors_within(point: tuple[float, float], graph: nx.MultiDiGraph) -> list[tuple[float, float]]:
    found = []
    for node in graph.nodes:
        if _is_xy(node) and math.dist(point, node) <= min(SNAP_M, ACCESS_CONNECTOR_MAX_M):
            found.append(node)
    found.sort(key=lambda node: (math.dist(point, node), node[0], node[1]))
    return found


def _dijkstra(graph: nx.MultiDiGraph, start, goal, weight_name: str, banned: set[str]) -> list[_Use] | None:
    if start not in graph and start != goal:
        return None
    distances = {start: 0.0}
    previous: dict = {}
    heap = [(0.0, 0, start)]
    seen = 0
    while heap:
        cost, _order, node = heapq.heappop(heap)
        if cost != distances.get(node):
            continue
        if node == goal:
            break
        if node not in graph:
            continue
        for _origin, destination, key, data in graph.out_edges(node, keys=True, data=True):
            if key in banned:
                continue
            step = data["length"] if weight_name == "length" else data["weight"]
            updated = cost + step
            if updated < distances.get(destination, math.inf):
                seen += 1
                distances[destination] = updated
                previous[destination] = (node, data["use"])
                heapq.heappush(heap, (updated, seen, destination))
    if goal not in distances:
        return None
    uses: list[_Use] = []
    cursor = goal
    while cursor != start:
        if cursor not in previous:
            return None
        cursor, use = previous[cursor]
        uses.append(use)
    uses.reverse()
    return uses


class SearchBudgetExceeded(RuntimeError):
    """El límite de búsqueda no demuestra inexistencia de una ruta."""


def _search(graph: nx.MultiDiGraph, start, goal, objective: str,
            max_states: int = 50000) -> tuple[list[_Use] | None, bool]:
    """Coste uniforme sobre caminos simples; conserva aristas paralelas.

    Con pesos no negativos, el primer destino factible es el óptimo. El límite
    acota memoria y trabajo y nunca se interpreta como ausencia de camino.
    """
    if start not in graph or goal not in graph:
        return None, False
    # El caso habitual no necesita enumerar alternativas.
    weight_name = "length" if objective == "longitud" else "weight"
    first = _dijkstra(graph, start, goal, weight_name, set())
    if first is None:
        return None, False
    def admissible(path):
        length = sum(u.length for u in path)
        return (objective == "longitud" or length <= 1e-9 or
                sum(u.length * u.mean for u in path) <= ROUTE_EXPOSURE_MAX * length + 1e-9)
    if admissible(first):
        return first, False
    heap = [(0.0, 0, start, frozenset([start]), [])]
    serial = 0
    expanded = 0
    while heap:
        if expanded >= max_states or len(heap) > max_states:
            raise SearchBudgetExceeded("Búsqueda acotada sin conclusión de factibilidad.")
        cost, _, node, visited, uses = heapq.heappop(heap)
        expanded += 1
        if node == goal:
            if admissible(uses):
                return uses, False
            continue
        for _, end, _, data in graph.out_edges(node, keys=True, data=True):
            if end in visited:
                continue
            use = data["use"]
            serial += 1
            step = use.length if objective == "longitud" else use.weight
            heapq.heappush(heap, (cost + step, serial, end, visited | {end}, uses + [use]))
    return None, True


def solve_route(territory: Territory, origin_id: str = "O-01", objective: str = "riesgo") -> RouteResult:
    if objective not in {"riesgo", "longitud"}:
        return _abstain(origin_id, "objetivo_desconocido", "El objetivo de ruteo no está definido.")
    origin = next((item for item in territory.origins if item.origin_id == origin_id), None)
    if origin is None:
        return _abstain(origin_id, "origen_desconocido", "El origen indicado no existe en el territorio de prueba.")
    problem = revisar_tiempo_y_datos(territory)
    if problem:
        return _abstain(origin_id, problem[0], problem[1])

    eligible = [zone for zone in territory.zones if zone.eligible and not zone.closed]
    if not eligible:
        closed = [zone for zone in territory.zones if zone.closed]
        if closed and not any(zone.eligible for zone in territory.zones):
            return _abstain(origin_id, "sin_destino_seguro", "No hay un destino de prueba elegible. El motor no entrega una ruta.")
        return _abstain(origin_id, "sin_destino_seguro", "No hay un destino de prueba elegible. El motor no entrega una ruta.")

    for zone in eligible:
        if math.hypot(zone.x - origin.x, zone.y - origin.y) <= 1.0:
            return _abstain(
                origin_id,
                "origen_en_destino",
                "El origen de prueba ya está en un destino elegible. No se dibuja una ruta.",
            )

    graph, rejected = _road_graph(territory)
    if graph.number_of_edges() == 0:
        if "zona_excluida" in rejected:
            reason = "zona_excluida"
            message = (
                "Los tramos disponibles cruzan una zona sobre el umbral de exclusión provisional. "
                "El motor no entrega una ruta."
            )
        elif "cobertura_ausente" in rejected:
            reason = "cobertura_ausente"
            message = "Hay tramos sin cobertura de susceptibilidad. El motor no entrega una ruta."
        elif "dato_faltante" in rejected:
            reason = "dato_faltante"
            message = "Hay tramos con datos faltantes. El motor no entrega una ruta."
        else:
            reason = "sin_camino"
            message = "No quedan caminos de prueba utilizables. El motor no entrega una ruta."
        return _abstain(origin_id, reason, message)

    origin_key = _key((origin.x, origin.y))
    if origin_key not in graph:
        linked = False
        connector_reason = None
        for anchor in _anchors_within(origin_key, graph):
            profile = _connector(territory, origin_key, anchor, f"E-acceso-origen-{origin_id}")
            if not profile.admissible:
                connector_reason = profile.reason
                continue
            weight = profile.length_m * (1.0 + BETA * profile.mean)
            _add_use(
                graph,
                origin_key,
                anchor,
                _Use(
                    key=f"acceso-origen-{origin_id}:{anchor}",
                    edge_id=f"E-acceso-origen-{origin_id}",
                    corridor="acceso",
                    length=profile.length_m,
                    mean=profile.mean,
                    maximum=profile.maximum,
                    uncovered=profile.uncovered_m,
                    weight=weight,
                    start=origin_key,
                    end=anchor,
                ),
            )
            linked = True
        if not linked:
            if connector_reason == "zona_excluida":
                return _abstain(
                    origin_id,
                    "conector_expuesto",
                    "El enlace desde el origen cruza una zona excluida o sale de cobertura. El motor no entrega una ruta.",
                )
            if connector_reason == "cobertura_ausente":
                return _abstain(origin_id, "cobertura_ausente", "El enlace desde el origen no tiene cobertura. El motor no entrega una ruta.")
            return _abstain(origin_id, "origen_sin_red", "El origen de prueba no enlaza con la red caminera.")

    best = None
    saw_overexposed = False
    saw_connector_block = False
    for zone in eligible:
        zone_point = _key((zone.x, zone.y))
        anchors = _anchors_within(zone_point, graph) or ([zone_point] if zone_point in graph else [])
        working = graph.copy()
        target = ("zona", zone.zone_id)
        attached = False
        # Un destino que ya es nodo se alcanza por la red, sin atajos ficticios.
        if zone_point in graph:
            target = zone_point
            attached = True
        else:
            for anchor in anchors:
                profile = _connector(territory, anchor, zone_point, f"E-acceso-{zone.zone_id}")
                if not profile.admissible:
                    saw_connector_block = True
                    continue
                attached = True
                weight = profile.length_m * (1.0 + BETA * profile.mean)
                _add_use(working, anchor, target, _Use(
                    key=f"acceso-{zone.zone_id}:{anchor}",
                    edge_id=f"E-acceso-{zone.zone_id}", corridor="acceso",
                    length=profile.length_m, mean=profile.mean,
                    maximum=profile.maximum, uncovered=profile.uncovered_m,
                    weight=weight, start=anchor, end=zone_point))
        if not attached:
            continue
        try:
            uses, overexposed = _search(working, origin_key, target, objective)
        except SearchBudgetExceeded:
            return _abstain(origin_id, "busqueda_inconclusa",
                "Se alcanzó el límite de búsqueda. No se puede concluir si existe una ruta admisible.")
        if overexposed:
            saw_overexposed = True
        if not uses and target != origin_key:
            continue
        uses = uses or []
        length = sum(item.length for item in uses)
        if length <= 1e-9:
            continue
        mean = sum(item.length * item.mean for item in uses) / length
        maximum = max(item.maximum for item in uses)
        uncovered = sum(item.uncovered for item in uses)
        travel = sum(item.weight for item in uses) if objective == "riesgo" else length
        terminal = 0.0 if objective == "longitud" else TERMINAL_METERS * (1.0 - (zone.safe_index or 0.0))
        total = travel + terminal
        candidate = (total, zone.zone_id, zone, uses, length, mean, maximum, uncovered)
        if best is None or (total, zone.zone_id) < (best[0], best[1]):
            best = candidate

    if best is None:
        if saw_overexposed:
            return _abstain(
                origin_id,
                "exposicion_excesiva",
                "Las rutas de menor coste superan el tope medio provisional y no quedó una alternativa admisible. "
                "El motor no entrega una ruta.",
            )
        if saw_connector_block:
            return _abstain(
                origin_id,
                "conector_expuesto",
                "El enlace hacia el destino cruza riesgo excluido o queda fuera de cobertura. El motor no entrega una ruta.",
            )
        return _abstain(
            origin_id,
            "sin_camino",
            "Ningún destino de prueba elegible es alcanzable con los caminos disponibles. El motor no entrega una ruta.",
        )

    _total, zone_id, zone, uses, length, mean, maximum, uncovered = best
    coordinates: list[tuple[float, float, float]] = []
    for item in uses:
        for point in (item.start, item.end):
            cell = territory.cell_at(point[0], point[1])
            height = 0.0 if cell is None or not _finite(cell.elevation_m) else cell.elevation_m
            if not coordinates or math.hypot(coordinates[-1][0] - point[0], coordinates[-1][1] - point[1]) > 1e-6:
                coordinates.append((point[0], point[1], height))
    if not coordinates or math.hypot(coordinates[-1][0] - zone.x, coordinates[-1][1] - zone.y) > 1e-3:
        cell = territory.cell_at(zone.x, zone.y)
        height = 0.0 if cell is None or not _finite(cell.elevation_m) else cell.elevation_m
        coordinates.append((zone.x, zone.y, height))
    criterion = (
        "Coste blando longitud × (1 + beta × exposición media), sobre el grafo que ya excluye bloqueos, "
        "huecos de cobertura y tramos que tocan el umbral de exclusión."
        if objective == "riesgo"
        else "Misma red admisible, con peso igual a la longitud. No es una recomendación de evacuación."
    )
    return RouteResult(
        status="ruta_de_prueba",
        reason=None,
        message=criterion + " Resultado de laboratorio. No es una recomendación de evacuación.",
        origin_id=origin_id,
        destination_zone_id=zone_id,
        length_m=length,
        mean_exposure=mean,
        max_exposure=maximum,
        uncovered_m=uncovered,
        cost=_total,
        coordinates=coordinates,
        edge_ids=[item.edge_id for item in uses],
        corridors=[item.corridor for item in uses],
        rules=_rules(),
        objective=objective,
    )
