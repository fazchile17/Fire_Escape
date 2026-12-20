"""Constantes de la línea base reproducible. No son umbrales operativos."""

from datetime import datetime, timezone

VERSION = "0.3.0"
FORMULA_VERSION = "baseline-v0.1"
ROUTING_VERSION = "ruteo-v0.3"
ZONE_WEIGHTS_VERSION = "propuesta-sanitaria-v0.2"
TERRITORY_ID = "SYN-WUI-001"
SEED = 20261021
CELL_SIZE_M = 80.0
GRID_N = 16
CRS = "local:metros:SRID0"
REF_TIME = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)
MAX_DATA_AGE_HOURS = 6.0
BETA = 6.0
TERMINAL_METERS = 500.0
ROUTE_EXPOSURE_MAX = 0.70
EXCLUSION_THRESHOLD = 0.85
COVERAGE_TOLERANCE_M = 0.05
ZONE_EXPOSURE_MAX = 0.55
SAFE_INDEX_MIN = 0.25
RESOURCE_SCORE_MIN = 0.40
SNAP_M = 150.0
ACCESS_CONNECTOR_MAX_M = 50.0  # Límite conservador provisional de acceso fuera de la red.
MORAN_PERMUTATIONS = 199
FWI_SCALE = 50.0
SLOPE_SCALE_DEG = 45.0
WIND_SCALE_MS = 20.0
CAPACITY_REF_PERSONS = 200.0
VERTICAL_EXAGGERATION = 3.0

WEIGHTS = {
    "fwi": 0.35,
    "ndvi": 0.25,
    "pendiente": 0.15,
    "sequedad": 0.15,
    "viento": 0.10,
}
ZONE_WEIGHTS = {
    "salud": 0.30,
    "resguardo": 0.25,
    "agua": 0.20,
    "capacidad": 0.15,
    "acceso": 0.10,
}
ALERT_YELLOW = 0.33
ALERT_RED = 0.66

DATABASE_URL = "postgresql://fireescape:fireescape_dev@127.0.0.1:5433/fireescape"
TEST_DATABASE_URL = "postgresql://fireescape:fireescape_dev@127.0.0.1:5433/fireescape_test"
CRITICAL_VARIABLES = ("DEM", "NDVI", "FWI", "viento", "humedad", "red_vial", "zonas_seguras")
PILOT_ID = "PILOTO-EXP-001"

DISCLAIMER = (
    "Territorio sintético SYN-WUI-001. No representa un lugar real, "
    "no usa registros de CONAF ni datos meteorológicos observados, "
    "y no constituye una recomendación de evacuación."
)

LIMITACIONES = [
    "SYN-WUI-001 es sintético y no describe un territorio real.",
    "PILOTO-EXP-001 es un fixture georreferenciado simulado: el marco de coordenadas es real, las capas no. No hay FWI observado ni refugios oficiales.",
    "La susceptibilidad es una suma ponderada fija (baseline-v0.1), no un modelo de machine learning entrenado ni validado.",
    "El Índice de Moran de este ejercicio describe el campo sintético. No mide precisión y no acredita el hito del PDF.",
    "La exposición de cada tramo integra las celdas que atraviesa. No hay modelo físico de propagación.",
    "El umbral de exclusión y el tope de exposición media son provisionales y no están validados por especialistas ni por CONAF.",
    "Los pesos del índice de zona segura son una propuesta de laboratorio, pendientes de criterio sanitario.",
    "Un destino con agua o salud en el ensayo no es un refugio confirmado.",
    "El reloj fijo solo se usa en modo de reproducción. El reloj de ejecución no tapa una capa vencida.",
    "No hay medición del tiempo de reconocimiento ni comparación contra una línea base humana.",
    "La vista 3D usa CesiumJS. El ensayo local oculta el globo. El fixture georreferenciado usa grados WGS84. No es el visualizador original ni un terreno real.",
    "Esta cadena no recupera el prototipo, los modelos ni el lago de datos descritos en la postulación.",
]
