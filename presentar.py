"""Inicio único de la presentación local, sin instalar ni modificar servicios."""
from pathlib import Path
import argparse
import os
import sys
import threading
import webbrowser
import json
import urllib.request

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from fireescape.store import ping, has_territory
from fireescape.config import DATABASE_URL, TERRITORY_ID, PILOT_ID


def main():
    parser=argparse.ArgumentParser(description='Demo local FireEscape 0.3.0')
    parser.add_argument('--puerto',type=int,default=8080)
    parser.add_argument('--sin-base',action='store_true',help='Modo explícito de respaldo con datos simulados')
    parser.add_argument('--sin-abrir',action='store_true')
    args=parser.parse_args()
    try:
        health=json.load(urllib.request.urlopen(f'http://127.0.0.1:{args.puerto}/api/salud',timeout=2))
        if health.get('version')=='0.3.0':
            print(f'La demo 0.3.0 ya está disponible en http://127.0.0.1:{args.puerto}')
            if not args.sin_abrir: webbrowser.open(f'http://127.0.0.1:{args.puerto}/presentacion.html')
            return
    except Exception:
        pass
    url=os.environ.get('FIREESCAPE_DATABASE_URL',DATABASE_URL)
    database=False
    if not args.sin_base and ping(url):
        try: database=all(has_territory(url,t) for t in (TERRITORY_ID,PILOT_ID))
        except Exception: database=False
    os.environ['FIREESCAPE_SOURCE']='postgis' if database else 'memoria'
    print('FireEscape 0.3.0 - datos simulados, uso no operativo.')
    print('Fuente: PostGIS.' if database else 'RESPALDO SIN BASE: generador sintético y fixture local. No demuestra persistencia PostGIS.')
    print(f'Demostración: http://127.0.0.1:{args.puerto}')
    print(f'Presentación: http://127.0.0.1:{args.puerto}/presentacion.html')
    if not (ROOT/'web/vendor/cesium/Cesium.js').exists():
        print('Recursos Cesium ausentes: la vista 2D continúa disponible.')
    if not args.sin_abrir:
        threading.Timer(2,lambda:webbrowser.open(f'http://127.0.0.1:{args.puerto}/presentacion.html')).start()
    import uvicorn
    from fireescape.api import app
    uvicorn.run(app,host='127.0.0.1',port=args.puerto)


if __name__=='__main__': main()
