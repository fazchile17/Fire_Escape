"""Compila el catálogo histórico de FireEscape. No alimenta rutas ni alertas."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from datetime import date, datetime
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from fireescape.crs import wgs84_to_utm, zone_of

COLUMNS = ("Región", "Comuna", "Inicio", "Huso", "UTM Zone", "UTM East",
           "UTM North", "Lat Decimal", "Lon Decimal", "Superficie total Has")
WARNING = "Puntos históricos del archivo aportado. No son perímetros, riesgo actual ni rutas de evacuación."

def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("valor no numérico o no finito")
    return value

def validar(d):
    try:
        zone = number(d["UTM Zone"])
        lat, lon = number(d["Lat Decimal"]), number(d["Lon Decimal"])
        east, north = number(d["UTM East"]), number(d["UTM North"])
    except ValueError:
        return "coordenadas_invalidas", None
    if zone not in (18, 19):
        return "zona_utm_fuera_de_alcance", None
    if d["Huso"] != f"{int(zone)}H" or zone_of(lon) != zone:
        return "huso_inconsistente", None
    if d["Región"] != "Maule" or not (-37 <= lat <= -34 and -73 <= lon <= -69):
        return "fuera_de_ventana_preliminar", None
    check = wgs84_to_utm(lon, lat, zone=int(zone), south=True)
    dist = math.hypot(check[0] - east, check[1] - north)
    if dist > 2:
        return "desfase_utm_mayor_a_2m", None
    if not isinstance(d["Inicio"], date):
        return "fecha_no_reconocida", None
    return None, round(dist, 4)

def escribir_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n", encoding="utf-8")

def importar(xlsx, web, evidencias):
    from openpyxl import load_workbook
    w = load_workbook(xlsx, read_only=True, data_only=True, keep_links=False)
    features, descartes = [], []
    filas = 0
    fechas, zonas, comunas = Counter(), Counter(), Counter()
    residual, area_faltante = 0.0, 0
    try:
        s = w["Sheet1"]
        rows = iter(s.values)
        header = list(next(rows))
        if any(header.count(col) != 1 for col in COLUMNS):
            raise ValueError("Faltan columnas obligatorias o están duplicadas")
        idx = [header.index(col) for col in COLUMNS]
        for n, row in enumerate(rows, start=2):
            if not any(v is not None for v in row):
                continue
            filas += 1
            d = dict(zip(COLUMNS, (row[i] for i in idx)))
            motivo, dist = validar(d)
            if motivo:
                descartes.append((n, motivo, d["Huso"], d["UTM Zone"]))
                continue
            fecha = d["Inicio"].date() if isinstance(d["Inicio"], datetime) else d["Inicio"]
            zona = int(d["UTM Zone"])
            comuna = str(d["Comuna"] or "Sin comuna informada")
            try:
                area = number(d["Superficie total Has"])
                if area < 0:
                    raise ValueError()
            except ValueError:
                area = None
                area_faltante += 1
            fechas[fecha.year] += 1
            zonas[zona] += 1
            comunas[comuna] += 1
            residual = max(residual, dist)
            features.append({"type":"Feature","id":f"fila-{n}","geometry":
               {"type":"Point","coordinates":[d["Lon Decimal"], d["Lat Decimal"]]},
               "properties":{"fila_excel":n,"fecha_local_reportada":fecha.isoformat(),"anio":fecha.year,
                             "comuna":comuna,"utm_epsg":32700+zona,"superficie_reportada_ha":area}})
    finally:
        w.close()
    if not features:
        raise ValueError("Ninguna fila supera el control de calidad")
    report = dict(archivo=xlsx.name, hoja="Sheet1", sha256=hashlib.sha256(xlsx.read_bytes()).hexdigest(),
                  filas=filas, admitidas=len(features), cuarentena=len(descartes),
                  cuarentena_por_motivo=dict(Counter(d[1] for d in descartes)),
                  por_anio=dict(sorted(fechas.items())), por_huso=dict(sorted(zonas.items())),
                  por_comuna=dict(sorted(comunas.items())), superficie_ausente=area_faltante,
                  max_desfase_utm_m=residual, tolerancia_utm_m=2,
                  ventana_control_lon_lat=[-73,-37,-69,-34], crs_salida="EPSG:4326",
                  datum="Hipótesis WGS84 congruente con columnas numéricas; procedencia y datum de captura no certificados.",
                  uso_operativo=False, ruteo_historico=False, aviso=WARNING)
    assert filas == len(features) + len(descartes)
    web.mkdir(parents=True, exist_ok=True)
    evidencias.mkdir(parents=True, exist_ok=True)
    escribir_json(web/"Incendios_Maule.geojson",
                  {"type":"FeatureCollection","fireescape":report,"features":features})
    escribir_json(evidencias/"auditoria_dataset.json", report)
    with (evidencias/"cuarentena.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer=csv.writer(f)
        writer.writerow(("fila_excel","motivo","huso_original","zona_numerica"))
        for n, reason, band, zone in descartes:
            # Evita que Excel ejecute fórmulas presentes en el origen.
            safe = lambda x: "'" + str(x) if str(x).lstrip().startswith(("=", "+", "-", "@")) else x
            writer.writerow((n,reason,safe(band),safe(zone)))
    return report

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("xlsx", type=Path)
    p.add_argument("--web", type=Path, default=ROOT/"web")
    p.add_argument("--evidencias", type=Path, default=ROOT/"salidas"/"historico")
    a=p.parse_args()
    print(json.dumps(importar(a.xlsx,a.web,a.evidencias),ensure_ascii=False,indent=2))
