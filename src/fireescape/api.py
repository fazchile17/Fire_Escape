"""API local. Un fallo de PostGIS no sustituye un modo histórico o experimental por el generador."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from fireescape.config import (
    DATABASE_URL,
    DISCLAIMER,
    EXCLUSION_THRESHOLD,
    LIMITACIONES,
    MAX_DATA_AGE_HOURS,
    PILOT_ID,
    ROUTE_EXPOSURE_MAX,
    TERRITORY_ID,
    VERSION,
)
from fireescape.crs import utm_to_wgs84
from fireescape.evaluacion import PROTOCOLO
from fireescape.geoimport import FIXTURE_PATH, cargar_piloto
from fireescape.scenarios import SCENARIOS, run_scenario
from fireescape.store import has_territory, list_territories, ping, read_territory
from fireescape.territory import build_demo_territory

WEB_DIR = Path(__file__).resolve().parents[2] / "web"

app = FastAPI(
    title="LiveDecision / FireEscape",
    version=VERSION,
    description="Cadena de laboratorio. No es una herramienta de emergencia.",
)


def _url() -> str:
    return os.environ.get("FIREESCAPE_DATABASE_URL", DATABASE_URL)


def _fuente_forzada() -> str:
    return os.environ.get("FIREESCAPE_SOURCE", "auto")


def _db_ready() -> bool:
    return _fuente_forzada() != "memoria" and ping(_url())


def resolver_territorio(territorio_id: str, fuente: str | None):
    forced = _fuente_forzada()
    chosen = fuente or ("memoria" if forced == "memoria" else "auto")
    if chosen not in {"auto", "memoria", "postgis", "fixture"}:
        raise HTTPException(status_code=400, detail="La fuente pedida no está admitida.")
    if territorio_id == PILOT_ID:
        postgis_pedido = chosen == "postgis" or (chosen == "auto" and forced != "memoria")
        if postgis_pedido and ping(_url()) and has_territory(_url(), PILOT_ID):
            return read_territory(_url(), PILOT_ID), "postgis", "Piloto leído desde PostGIS."
        if chosen == "postgis" or forced == "postgis":
            if not ping(_url()):
                raise HTTPException(
                    status_code=503,
                    detail="PostGIS no está disponible. El modo experimental no vuelve al generador sintético.",
                )
            raise HTTPException(status_code=404, detail="El piloto no está cargado en PostGIS.")
        if not FIXTURE_PATH.exists():
            raise HTTPException(status_code=503, detail="El fixture georreferenciado no está disponible.")
        return (
            cargar_piloto(),
            "fixture",
            "Fixture simulado en EPSG:32719. No es una sustitución del generador ni un dato oficial.",
        )
    if territorio_id != TERRITORY_ID:
        if not ping(_url()) or not has_territory(_url(), territorio_id):
            raise HTTPException(status_code=404, detail="El territorio pedido no está disponible.")
        stored = read_territory(_url(), territorio_id)
        if stored.mode != "sintetico":
            return stored, "postgis", "Territorio leído desde PostGIS, sin generador de respaldo."
        raise HTTPException(status_code=404, detail="El territorio pedido no está disponible.")
    if chosen == "postgis" or forced == "postgis":
        if not ping(_url()):
            raise HTTPException(status_code=503, detail="PostGIS no está disponible.")
        if not has_territory(_url(), TERRITORY_ID):
            raise HTTPException(status_code=503, detail="PostGIS no contiene el territorio sintético SYN-WUI-001.")
        return read_territory(_url(), TERRITORY_ID), "postgis", "Capas leídas desde PostgreSQL/PostGIS local."
    if chosen == "fixture":
        raise HTTPException(status_code=400, detail="El fixture georreferenciado no reemplaza a SYN-WUI-001.")
    if chosen == "memoria" or forced == "memoria" or chosen == "auto":
        if chosen == "auto" and forced != "memoria" and ping(_url()) and has_territory(_url(), TERRITORY_ID):
            return read_territory(_url(), TERRITORY_ID), "postgis", "Capas leídas desde PostgreSQL/PostGIS local."
        return (
            build_demo_territory(),
            "memoria",
            "Territorio sintético generado en memoria para este proceso.",
        )
    raise HTTPException(status_code=400, detail="No se pudo resolver el territorio.")


def _reloj(value: str | None) -> datetime | None:
    if value in (None, "", "reproduccion"):
        return None
    if value == "ahora":
        return datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="El reloj debe ser una fecha ISO con zona horaria.") from exc
    if parsed.tzinfo is None:
        raise HTTPException(status_code=400, detail="El reloj debe incluir zona horaria UTC.")
    return parsed.astimezone(timezone.utc)


def calcular(
    nombre: str,
    territorio_id: str,
    origen: str,
    reloj: str | None,
    cerrar: str,
    modo: str | None,
    fuente: str | None,
) -> dict:
    if nombre not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Escenario de prueba desconocido.")
    try:
        territory, source, note = resolver_territorio(territorio_id, fuente)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="No se pudo leer el territorio pedido.") from exc
    if modo is not None and modo != territory.mode:
        raise HTTPException(status_code=400, detail="El modo pedido no corresponde al territorio.")
    if origen not in {item.origin_id for item in territory.origins}:
        raise HTTPException(status_code=400, detail="El origen no pertenece al territorio.")
    closed = [item.strip() for item in cerrar.split(",") if item.strip()]
    if len(closed) > 20:
        raise HTTPException(status_code=400, detail="Hay demasiados destinos en el cierre.")
    known = {zone.zone_id for zone in territory.zones}
    if any(item not in known for item in closed):
        raise HTTPException(status_code=400, detail="Un destino indicado para cierre no existe.")
    try:
        payload = run_scenario(nombre, territory=territory, origin_id=origen, reloj=_reloj(reloj), cerrar=set(closed))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="No se pudo calcular el escenario.") from exc
    payload["fuente_capas"] = source
    payload["nota_fuente"] = note
    payload["protocolo_tiempo"] = PROTOCOLO
    return payload


@app.get("/api/salud")
def salud() -> dict:
    return {
        "estado": "ok",
        "version": VERSION,
        "uso_operativo": False,
        "advertencia": DISCLAIMER,
        "postgis": "disponible" if _db_ready() else "no_utilizado_o_no_disponible",
    }


@app.get("/api/meta")
def meta() -> dict:
    forced = _fuente_forzada()
    catalog = []
    for territory in (build_demo_territory(), cargar_piloto()):
        names = list(SCENARIOS) if territory.territory_id == TERRITORY_ID else [
            "base", "datos_vencidos", "fecha_futura", "sin_destino_seguro"]
        catalog.append({"id": territory.territory_id, "modo": territory.mode,
                        "clase": "sintetica" if territory.srid == 0 else "fixture_simulado",
                        "origenes": [{"id": p.origin_id, "nombre": p.name} for p in territory.origins],
                        "escenarios": names})
    return {
        "version": VERSION,
        "uso_operativo": False,
        "advertencia": DISCLAIMER,
        "limitaciones": LIMITACIONES,
        "fuente_forzada": forced,
        "postgis": "disponible" if _db_ready() else "no_utilizado_o_no_disponible",
        "territorios_postgis": list_territories(_url()) if _db_ready() else [],
        "territorios": catalog,
        "umbrales": {
            "exposicion_maxima_ruta": ROUTE_EXPOSURE_MAX,
            "exclusion_tramo": EXCLUSION_THRESHOLD,
            "edad_maxima_horas": MAX_DATA_AGE_HOURS,
            "validados_por_especialistas": False,
        },
        "protocolo_tiempo": PROTOCOLO,
        "escenarios": [
            {"id": scenario.name, "titulo": scenario.title, "descripcion": scenario.description}
            for scenario in SCENARIOS.values()
        ],
    }


@app.get("/api/escenario/{nombre}")
def escenario(
    nombre: str,
    territorio: str = TERRITORY_ID,
    origen: str = "O-01",
    reloj: str | None = None,
    cerrar: str = "",
    modo: str | None = None,
    fuente: str | None = None,
) -> dict:
    return calcular(nombre, territorio, origen, reloj, cerrar, modo, fuente)


@app.get("/api/escenario/{nombre}/geojson")
def escenario_geojson(
    nombre: str,
    territorio: str = TERRITORY_ID,
    origen: str = "O-01",
    reloj: str | None = None,
    cerrar: str = "",
    modo: str | None = None,
    fuente: str | None = None,
) -> dict:
    payload = calcular(nombre, territorio, origen, reloj, cerrar, modo, fuente)
    srid = payload["territorio"]["srid"]
    if srid != 32719:
        raise HTTPException(status_code=422, detail="El marco local no tiene georreferencia. Exporte JSON local.")

    def coordinates(points: list[list[float]]) -> list[list[float]]:
        if srid == 32719:
            return [list(utm_to_wgs84(point[0], point[1])) for point in points]
        return [[point[0], point[1]] for point in points]

    route = payload["ruta"]
    length_route = payload["comparacion"]["por_longitud"]
    return {
        "type": "FeatureCollection",
        "fireescape": {
            "ejecucion_id": payload["ejecucion_id"],
            "version": payload["version"],
            "uso_operativo": False,
            "crs": "EPSG:4326" if srid == 32719 else "local:SRID0",
            "advertencia": payload["advertencia"],
        },
        "features": [
            {
                "type": "Feature",
                "properties": {"tipo": "ruta_riesgo", "estado": route["estado"], "motivo": route["motivo"]},
                "geometry": {"type": "LineString", "coordinates": coordinates(route["coordenadas"])}
                if len(route["coordenadas"]) > 1
                else None,
            },
            {
                "type": "Feature",
                "properties": {"tipo": "ruta_longitud", "estado": length_route["estado"], "motivo": length_route["motivo"]},
                "geometry": {"type": "LineString", "coordinates": coordinates(length_route["coordenadas"])}
                if len(length_route["coordenadas"]) > 1
                else None,
            },
        ],
    }


app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
