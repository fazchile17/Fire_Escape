"""Regresión logística de laboratorio. Las etiquetas del fixture no salen de la fórmula base."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

PRECISION_DEFINICION = (
    "Precisión = verdaderos positivos / (verdaderos positivos + falsos positivos) "
    "de la clase positiva del conjunto de prueba. Este valor no es la meta de 85 % del PDF."
)


def _sigmoid(values: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(values, -30.0, 30.0)))


def entrenar(features: np.ndarray, labels: np.ndarray, seed: int = 20261021, pasos: int = 500, tasa: float = 0.4) -> dict:
    matrix = np.asarray(features, dtype=float)
    target = np.asarray(labels, dtype=float)
    if matrix.ndim != 2 or len(matrix) != len(target) or len(matrix) == 0:
        raise ValueError("El entrenamiento necesita una matriz y etiquetas del mismo largo.")
    media = matrix.mean(axis=0)
    escala = matrix.std(axis=0)
    escala[escala == 0.0] = 1.0
    normal = (matrix - media) / escala
    generator = np.random.default_rng(seed)
    weights = generator.normal(0.0, 0.01, size=matrix.shape[1])
    bias = 0.0
    for _ in range(pasos):
        probability = _sigmoid(normal @ weights + bias)
        error = probability - target
        weights = weights - tasa * (normal.T @ error) / len(target)
        bias = float(bias - tasa * error.mean())
    return {
        "pesos": weights,
        "sesgo": bias,
        "media": media,
        "escala": escala,
        "semilla": seed,
        "pasos": pasos,
        "tasa": tasa,
        "n_entrenamiento": int(len(target)),
    }


def probabilidades(modelo: dict, features: np.ndarray) -> np.ndarray:
    matrix = np.asarray(features, dtype=float)
    normal = (matrix - modelo["media"]) / modelo["escala"]
    return _sigmoid(normal @ modelo["pesos"] + modelo["sesgo"])


def metricas(labels: np.ndarray, probability: np.ndarray, umbral: float = 0.5) -> dict:
    target = np.asarray(labels, dtype=int)
    predicted = (np.asarray(probability) >= umbral).astype(int)
    true_positive = int(np.sum((predicted == 1) & (target == 1)))
    false_positive = int(np.sum((predicted == 1) & (target == 0)))
    false_negative = int(np.sum((predicted == 0) & (target == 1)))
    true_negative = int(np.sum((predicted == 0) & (target == 0)))
    total = max(len(target), 1)
    precision = None if true_positive + false_positive == 0 else true_positive / (true_positive + false_positive)
    recall = None if true_positive + false_negative == 0 else true_positive / (true_positive + false_negative)
    f1 = None
    if precision is not None and recall is not None and precision + recall > 0:
        f1 = 2 * precision * recall / (precision + recall)
    positive = int(np.sum(target == 1))
    return {
        "definicion_precision": PRECISION_DEFINICION,
        "es_meta_pdf": False,
        "accuracy": (true_positive + true_negative) / total,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "matriz": {
            "vp": true_positive,
            "fp": false_positive,
            "fn": false_negative,
            "vn": true_negative,
        },
        "balance": {"positiva": positive, "negativa": int(len(target) - positive), "n": int(len(target))},
        "calibracion": "no calculada: el fixture no alcanza para una curva fiable",
    }


def guardar(modelo: dict, path: Path) -> None:
    payload = {
        key: (value.tolist() if isinstance(value, np.ndarray) else value)
        for key, value in modelo.items()
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def cargar(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key in ("pesos", "media", "escala"):
        payload[key] = np.asarray(payload[key], dtype=float)
    return payload


def fixture_supervisado(seed: int = 20261021) -> dict:
    """Etiquetas simuladas por una regla distinta de baseline-v0.1. No son incendios observados."""
    generator = np.random.default_rng(seed)
    region = np.array([0] * 24 + [1] * 16)
    tiempo = np.array([0] * 16 + [1] * 8 + [2] * 16)
    ndvi = generator.uniform(0.05, 0.8, size=40)
    slope = generator.uniform(0.0, 40.0, size=40)
    humidity = generator.uniform(0.1, 0.95, size=40)
    wind = generator.uniform(0.0, 18.0, size=40)
    labels = ((slope > 18.0) & (ndvi < 0.35)).astype(int)
    features = np.column_stack([ndvi, slope, humidity, wind])
    train = (region == 0) & (tiempo == 0)
    validation = (region == 0) & (tiempo == 1)
    test = region == 1
    return {
        "procedencia": "fixture simulado; la etiqueta no se calcula con la fórmula de susceptibilidad",
        "negativos": "pendiente baja o NDVI alto dentro del mismo generador, no ausencia observada de incendio",
        "predictores_previos_al_evento": ["ndvi", "pendiente", "humedad", "viento"],
        "features": features,
        "etiquetas": labels,
        "entrenamiento": train,
        "validacion": validation,
        "prueba": test,
    }


def evaluar_fixture(seed: int = 20261021) -> dict:
    data = fixture_supervisado(seed)
    model = entrenar(data["features"][data["entrenamiento"]], data["etiquetas"][data["entrenamiento"]], seed=seed)
    validation = metricas(
        data["etiquetas"][data["validacion"]],
        probabilidades(model, data["features"][data["validacion"]]),
    )
    held_out = metricas(
        data["etiquetas"][data["prueba"]],
        probabilidades(model, data["features"][data["prueba"]]),
    )
    return {
        "modelo": model,
        "validacion": validation,
        "prueba": held_out,
        "desempeno_real": "pendiente",
        "nota": "El número de prueba pertenece al fixture simulado. No se informa como precisión del PDF.",
    }


def comparar_ventanas(series: dict[str, np.ndarray] | None) -> dict:
    if not series:
        return {
            "estado": "no_aplica",
            "motivo": "No hay una serie temporal distinta. Sumar días a una capa estática no es este experimento.",
            "es_fwi_observado": False,
        }
    required = {"7", "15", "30"}
    if set(series) != required or any(np.asarray(item).shape != np.asarray(series["7"]).shape for item in series.values()):
        return {"estado": "no_aplica", "motivo": "La serie no trae tres ventanas comparables.", "es_fwi_observado": False}
    if np.allclose(series["7"], series["15"]) and np.allclose(series["15"], series["30"]):
        return {"estado": "no_aplica", "motivo": "Las tres ventanas son la misma capa.", "es_fwi_observado": False}
    means = {key: float(np.mean(value)) for key, value in series.items()}
    return {
        "estado": "ensayo_simulado",
        "medias": means,
        "es_fwi_observado": False,
        "nota": "Serie simulada para ejercitar la comparación. No es FWI observado ni una ventana real de 7/15/30 días.",
    }
