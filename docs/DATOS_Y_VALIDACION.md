# Datos, validación y redistribución

- **SYN-WUI-001:** grilla 16 × 16, celdas de 80 m, semilla 20261021; una red y destinos sintéticos para reproducción.
- **PILOTO-EXP-001:** fixture simulado incluido en `datos/`. Su marco geográfico es real, pero las capas y destinos no son observaciones ni refugios oficiales.
- **Histórico del Maule:** el código de importación y el visor se conservan. Ni el XLSX de origen ni el GeoJSON derivado se distribuyen en esta copia porque no está acreditado el permiso de publicación. Una instalación limpia muestra que el catálogo no está disponible. Un operador con una copia autorizada puede regenerar el catálogo localmente:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-historico.txt
.\.venv\Scripts\python.exe preparar_historico.py .\datos\privados\Incendios_UTM.xlsx --evidencias .\salidas\historico
```

El importador controla fecha, zona UTM 18S/19S y concordancia de coordenadas. El resultado son puntos históricos, no perímetros ni riesgo actual. El ensayo específico de 6.537 registros requiere el archivo base autorizado y su derivado; la demo y los casos de abstención funcionan sin ambos. Cualquier evidencia de laboratorio anterior no valida que personas puedan interpretar o ejecutar las decisiones.

## Antes de publicar

Verifica derechos sobre el código y sobre cualquier dato agregado; no se asignó una licencia al proyecto. Conserva las licencias y avisos de CesiumJS incluidos en `web/vendor/cesium/`. Mantén fuera originales, GeoJSON del histórico, salidas, caché, entornos, secretos y carpetas administrativas. Para un piloto, quedan pendientes la fuente y vigencia de capas oficiales, la validación de destinos y el protocolo de quién recibe y resuelve una abstención.
