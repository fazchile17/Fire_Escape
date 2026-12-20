"""Instrumentación del protocolo de tiempo. La latencia del algoritmo no es tiempo humano."""

from __future__ import annotations

import statistics
import time
from typing import Callable


PROTOCOLO = {
    "meta": "Reducción de al menos 20 % en el tiempo de reconocimiento de caminos viables.",
    "fuente": "PDF §1.13",
    "formula": "100 * (tiempo_base - tiempo_con_sistema) / tiempo_base",
    "unidad": "segundos de una persona que completa la misma tarea",
    "condiciones": ["base_sin_sistema", "con_sistema"],
    "diseno": "Mismas tareas y escenarios, orden contrabalanceado, registro de aciertos y errores.",
    "exclusiones": [
        "La latencia del ruteo no sustituye el tiempo de decisión.",
        "Sin participantes, la meta queda sin medición.",
    ],
    "meta_humana_medida": False,
}


def reduccion_porcentual(tiempo_base_s: float, tiempo_sistema_s: float) -> float:
    if tiempo_base_s <= 0:
        raise ValueError("El tiempo base debe ser positivo.")
    return 100.0 * (tiempo_base_s - tiempo_sistema_s) / tiempo_base_s


def resumir_participantes(eventos: list[dict]) -> dict:
    if not eventos:
        return {
            "meta_humana_medida": False,
            "motivo": "No hay participantes. La meta del 20 % queda sin medición.",
            "eventos": 0,
        }
    grupos: dict[tuple, list[float]] = {}
    for event in eventos:
        key = (event["participante"], event["tarea"], event["condicion"])
        grupos.setdefault(key, []).append(float(event["segundos"]))
    participantes = {event["participante"] for event in eventos}
    tareas = {event["tarea"] for event in eventos}
    reducciones = []
    for participant in participantes:
        for task in tareas:
            base = grupos.get((participant, task, "base_sin_sistema"))
            system = grupos.get((participant, task, "con_sistema"))
            if base and system:
                reducciones.append(reduccion_porcentual(statistics.fmean(base), statistics.fmean(system)))
    aciertos = [bool(event.get("acierto")) for event in eventos if "acierto" in event]
    return {
        "meta_humana_medida": bool(reducciones),
        "reduccion_media_porcentual": None if not reducciones else statistics.fmean(reducciones),
        "n_comparaciones": len(reducciones),
        "aciertos": sum(aciertos),
        "errores": len(aciertos) - sum(aciertos),
        "eventos": len(eventos),
        "nota": "Un ensayo automático de la fórmula no acredita la meta del PDF.",
    }


def medir_latencia(funcion: Callable[[], object], repeticiones: int = 3) -> dict:
    durations = []
    last = None
    for _ in range(repeticiones):
        started = time.perf_counter()
        last = funcion()
        durations.append(time.perf_counter() - started)
    size = None
    if isinstance(last, dict):
        cells = last.get("celdas")
        roads = last.get("caminos")
        size = {
            "celdas": None if cells is None else len(cells),
            "caminos": None if roads is None else len(roads),
        }
    return {
        "latencia_mediana_s": statistics.median(durations),
        "latencia_min_s": min(durations),
        "latencia_max_s": max(durations),
        "repeticiones": repeticiones,
        "tamano_entrada": size,
        "es_tiempo_humano": False,
        "sla": None,
    }
