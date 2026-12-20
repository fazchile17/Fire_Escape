# Instalación, operación y pruebas

Los pasos de [inicio rápido](../README.md) no necesitan Docker. `--sin-base` fuerza la fuente de memoria. Para evitar que el lanzador abra un navegador, añade `--sin-abrir`; permite también `--puerto 8081`. El API queda en localhost.

## PostGIS

Desde la raíz, con Docker Desktop iniciado y el entorno Python ya instalado:

```powershell
docker compose up -d
docker compose ps
.\.venv\Scripts\python.exe iniciar.py cargar
.\.venv\Scripts\python.exe iniciar.py cargar-piloto
.\.venv\Scripts\python.exe iniciar.py verificar
.\INICIAR_DEMO.cmd
```

La base local de trabajo es `fireescape`, puerto 5433 del host; integración usa `fireescape_test`. Los valores de desarrollo están documentados en `.env.example`; suministra cambios como variables de entorno. No reutilices credenciales de demo ni expongas estos servicios a Internet. `Ctrl+C` detiene la app; `docker compose stop` detiene el contenedor sin borrar el volumen.

## Verificación

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integracion"
.\.venv\Scripts\python.exe -m pytest -m integracion
Invoke-RestMethod http://127.0.0.1:8080/api/salud
```

La primera batería no verifica PostGIS real. La segunda y `iniciar.py verificar` requieren una base disponible; no cuentes omisiones como aprobaciones. En el mapa compara `base` con `vias_bloqueadas` y `viento_en_corredor`; con `datos_vencidos` o `sin_destino_seguro`, comprueba que no se dibuje una ruta de riesgo. El catálogo histórico se verifica por separado si se instaló el conjunto autorizado.
