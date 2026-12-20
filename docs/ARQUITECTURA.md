# Arquitectura y decisiones

FireEscape ejecuta una aplicación Python local con una API HTTP y un cliente HTML/CSS/JavaScript servido por la misma aplicación. No requiere un servicio externo para la demo sintética. El historial del Maule es un visor separado; sus puntos no alimentan el cálculo de rutas.

```mermaid
flowchart LR
    U["Navegador"] --> W["web: plano 2D y Cesium 3D"]
    W --> A["FastAPI: salud, catálogo, escenarios, GeoJSON"]
    A --> S["Selección de territorio y fuente"]
    M["Generador SYN-WUI-001 y fixture PILOTO-EXP-001"] --> S
    P[("PostgreSQL 16 / PostGIS")] --> S
    S --> I["Susceptibilidad, autocorrelación y destinos"]
    I --> R["Ruteo dirigido y evaluación de exposición"]
    R --> A
    X["XLSX autorizado"] -. "Importación opcional" .-> H["Catálogo histórico de puntos"]
    H --> V["Visor histórico independiente"]
```

| Componente | Responsabilidad | Archivos |
| --- | --- | --- |
| API y arranque | Expone escenarios y recursos locales; declara la fuente | `iniciar.py`, `presentar.py`, `src/fireescape/api.py` |
| Importación espacial | Valida geometría métrica y proyección; rechaza celdas fuera de contrato | `geoimport.py`, `crs.py` |
| Persistencia | Carga territorios y permite verificar por separado la base de pruebas | `store.py`, `sql/`, `docker-compose.yml` |
| Índices y rutas | Susceptibilidad de pesos fijos; índice provisional de destinos; planificación con restricciones | `indices.py`, `routing.py`, `config.py` |
| Evaluación | Ensayo de regresión logística separado del mapa y de la política de ruteo | `evaluacion.py`, `tests/` |
| Presentación | Cliente 2D, CesiumJS 1.121 local para datos georreferenciados, exportación de la instantánea | `web/`, `exportar_respaldo.py` |

## Una consulta de ruta

```mermaid
sequenceDiagram
    participant W as Navegador
    participant A as API
    participant S as Fuente de escenarios
    participant R as Motor de rutas
    W->>A: GET /api/escenario/{nombre}
    A->>S: Resolver territorio, escenario y reloj
    S-->>A: Capas, tramos y destinos
    A->>R: Evaluar vigencia, cobertura y destinos
    alt Condiciones y camino admisibles
        R-->>A: Camino y exposición
    else Datos insuficientes o camino no admisible
        R-->>A: Abstención o búsqueda inconclusa
    end
    A-->>W: Estado, motivo y geometría si corresponde
```

- Las celdas importadas deben ser rectángulos alineados, sin huecos ni solapes. La cobertura faltante no se trata como segura.
- La susceptibilidad pondera FWI, NDVI, pendiente, sequedad y viento; **no** simula propagación. El Moran describe autocorrelación espacial; no es una medida de precisión.
- El buscador integra exposición a lo largo de los tramos dirigidos. Usa límites provisionales (exclusión 0,85; exposición media 0,70; acceso fuera de la red hasta 50 m) y una cota de 50.000 estados. Agotar la cota no prueba que no exista ruta.
- El reloj de reproducción es 2026-10-21T12:00:00Z. Usar el reloj de ejecución no rejuvenece capas vencidas. El escenario de respaldo no prueba persistencia.
- La vista 3D usa alturas visuales, no elevaciones reales. La escena local usa metros/SRID 0 y se exporta en JSON, no como GeoJSON geográfico; el fixture georreferenciado entra en EPSG:4326, se calcula en EPSG:32719 y se exporta en WGS84.
