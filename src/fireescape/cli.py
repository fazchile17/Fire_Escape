"""Comandos locales: cargar PostGIS, servir la interfaz y verificar."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

from fireescape.config import DATABASE_URL, PILOT_ID, TEST_DATABASE_URL, VERSION
from fireescape.crs import wgs84_to_utm
from fireescape.geoimport import ANCHOR_LAT, ANCHOR_LON, cargar_piloto
from fireescape.scenarios import SCENARIOS, run_scenario
from fireescape.store import (
    demo_matches_database,
    ensure_database,
    load_territory,
    ping,
    read_territory,
    spatial_zone_hits,
    transformed_point,
)
from fireescape.territory import build_demo_territory


def _url() -> str:
    return os.environ.get("FIREESCAPE_DATABASE_URL", DATABASE_URL)


def command_load() -> int:
    territory = build_demo_territory()
    load_territory(territory, _url())
    hits = spatial_zone_hits(_url(), "ZS-01", territory.territory_id)
    print(
        json.dumps(
            {
                "accion": "carga",
                "version": VERSION,
                "territorio": territory.territory_id,
                "sintetico": True,
                "base": "fireescape",
                "celdas": len(territory.cells),
                "caminos": len(territory.roads),
                "interseccion_ZS-01": hits,
            },
            ensure_ascii=False,
        )
    )
    return 0


def command_load_pilot() -> int:
    territory = cargar_piloto()
    load_territory(territory, _url())
    print(
        json.dumps(
            {
                "accion": "carga_piloto",
                "version": VERSION,
                "territorio": territory.territory_id,
                "modo": territory.mode,
                "clase": "fixture_simulado",
                "srid": territory.srid,
                "uso_operativo": False,
            },
            ensure_ascii=False,
        )
    )
    return 0


def command_serve(port: int) -> int:
    import uvicorn

    from fireescape.api import app

    uvicorn.run(app, host="127.0.0.1", port=port)
    return 0


def _postgis_report() -> tuple[dict | str, bool]:
    try:
        ensure_database(TEST_DATABASE_URL)
        if not ping(TEST_DATABASE_URL):
            return "no_disponible", False
        load_territory(build_demo_territory(), TEST_DATABASE_URL)
        matches = demo_matches_database(TEST_DATABASE_URL)
        hits = spatial_zone_hits(TEST_DATABASE_URL, "ZS-01", "SYN-WUI-001")
        pilot = cargar_piloto()
        load_territory(pilot, TEST_DATABASE_URL)
        stored = read_territory(TEST_DATABASE_URL, PILOT_ID)
        projected = transformed_point(ANCHOR_LON, ANCHOR_LAT, TEST_DATABASE_URL)
        local = wgs84_to_utm(ANCHOR_LON, ANCHOR_LAT)
        delta = math.hypot(projected[0] - local[0], projected[1] - local[1])
        report = {
            "base": "fireescape_test",
            "coincide_con_generador": matches,
            "celdas_que_intersectan_ZS-01": hits,
            "piloto_srid": stored.srid,
            "piloto_modo": stored.mode,
            "delta_utm_m": round(delta, 3),
        }
        return report, bool(matches and hits and stored.srid == 32719 and delta <= 2.0)
    except Exception:
        return "no_disponible", False


def command_verificar() -> int:
    report: dict = {"version": VERSION, "uso_operativo": False, "escenarios": {}}
    ok = True
    for name in SCENARIOS:
        payload = run_scenario(name)
        route = payload["ruta"]
        report["escenarios"][name] = {
            "estado": route["estado"],
            "motivo": route["motivo"],
            "destino": route["destino"],
            "longitud_m": route["longitud_m"],
            "exposicion_media": route["exposicion_media"],
            "exposicion_maxima": route["exposicion_maxima"],
            "uso_operativo": route["uso_operativo"],
        }
        if route["uso_operativo"]:
            ok = False
        if route["estado"] == "abstencion" and route["coordenadas"]:
            ok = False
    base = run_scenario("base")
    report["moran_I"] = base["moran"]["I"]
    report["moran_alternativa"] = base["moran"]["alternativa"]
    report["moran_equivale_a_precision"] = base["moran"]["equivale_a_precision"]
    report["moran_cumple_hito_pdf"] = base["moran"]["cumple_hito_pdf"]
    if base["ruta"]["estado"] != "ruta_de_prueba" or base["ruta"]["destino"] != "ZS-01":
        ok = False
    forced = run_scenario("viento_en_corredor")
    if forced["ruta"]["aristas"] == base["ruta"]["aristas"]:
        ok = False
    postgis, postgis_ok = _postgis_report()
    report["postgis"] = postgis
    if not postgis_ok:
        ok = False
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-m", "integracion", "-q", "--tb=line"],
        cwd=str((__import__("pathlib").Path(__file__).resolve().parents[2])),
        capture_output=True,
        text=True,
    )
    report["pytest_integracion_codigo"] = completed.returncode
    report["pytest_integracion_salida"] = (completed.stdout + completed.stderr)[-1500:]
    if completed.returncode != 0:
        ok = False
    report["resultado"] = "correcto" if ok else "fallo"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Cadena de laboratorio LiveDecision / FireEscape v{VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("cargar", help="Carga SYN-WUI-001 en la base de trabajo")
    sub.add_parser("cargar-piloto", help="Carga el fixture simulado PILOTO-EXP-001 en la base de trabajo")
    serve = sub.add_parser("servir", help="Sirve la API y la interfaz en 127.0.0.1")
    serve.add_argument("--puerto", type=int, default=8080)
    sub.add_parser("verificar", help="Exige escenarios y PostGIS en fireescape_test; un fallo no se omite")
    args = parser.parse_args(argv)
    if args.command == "cargar":
        return command_load()
    if args.command == "cargar-piloto":
        return command_load_pilot()
    if args.command == "servir":
        return command_serve(args.puerto)
    if args.command == "verificar":
        return command_verificar()
    return 2


if __name__ == "__main__":
    sys.exit(main())
