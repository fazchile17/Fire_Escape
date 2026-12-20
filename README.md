# LiveDecision / FireEscape

Prototipo local que compara rutas en escenarios **simulados** de incendio. Muestra exposición y restricciones, y no recomienda una ruta si faltan condiciones para calcularla. **No usar para evacuar ni tomar decisiones de emergencia.**

## Arranque rápido en Windows

Requiere Python 3.14 con pip. Desde esta carpeta, en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\INICIAR_DEMO.cmd --sin-base
```

Presentación: http://127.0.0.1:8080/presentacion.html · Demo: http://127.0.0.1:8080/ · Cierre: **Ctrl+C** en su consola.

```mermaid
flowchart LR
    A["Escenario de laboratorio"] --> B["FastAPI: capas, índices y restricciones"]
    B --> C{"¿Ruta admisible?"}
    C -->|Sí| D["Visualización y exportación"]
    C -->|No o búsqueda inconclusa| E["Estado explícito sin ruta de riesgo"]
```

- [Arquitectura y decisiones](docs/ARQUITECTURA.md)
- [Instalación, PostGIS y pruebas](docs/OPERACION.md)
- [Procedencia, límites y publicación](docs/DATOS_Y_VALIDACION.md)

**Estado:** prototipo v0.3.0. El banco de laboratorio no constituye acreditación TRL ni validación operativa.
