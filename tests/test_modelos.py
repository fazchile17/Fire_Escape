"""El modelo de prueba no se entrena con la fórmula ni se ajusta sobre el conjunto final."""

from pathlib import Path

import numpy as np

from fireescape.modelos import (
    PRECISION_DEFINICION,
    cargar,
    comparar_ventanas,
    entrenar,
    evaluar_fixture,
    fixture_supervisado,
    guardar,
    probabilidades,
)


def test_el_conjunto_final_no_cambia_los_coeficientes(tmp_path: Path):
    data = fixture_supervisado()
    model = entrenar(data["features"][data["entrenamiento"]], data["etiquetas"][data["entrenamiento"]])
    flipped = data["etiquetas"].copy()
    flipped[data["prueba"]] = 1 - flipped[data["prueba"]]
    again = entrenar(data["features"][data["entrenamiento"]], data["etiquetas"][data["entrenamiento"]])
    untouched = entrenar(data["features"][data["entrenamiento"]], flipped[data["entrenamiento"]])
    assert np.allclose(model["pesos"], again["pesos"])
    assert np.allclose(model["pesos"], untouched["pesos"])
    path = tmp_path / "modelo.json"
    guardar(model, path)
    restored = cargar(path)
    assert np.allclose(restored["pesos"], model["pesos"])
    report = evaluar_fixture()
    assert report["desempeno_real"] == "pendiente"
    assert report["prueba"]["es_meta_pdf"] is False
    assert "85" in PRECISION_DEFINICION
    assert report["prueba"]["precision"] is None or 0.0 <= report["prueba"]["precision"] <= 1.0
    probabilities = probabilidades(model, data["features"][data["prueba"]])
    assert len(probabilities) == int(np.sum(data["prueba"]))


def test_ventanas_estaticas_no_cuentan_como_serie():
    static = comparar_ventanas(None)
    assert static["estado"] == "no_aplica"
    assert static["es_fwi_observado"] is False
    same = np.ones(4)
    repeated = comparar_ventanas({"7": same, "15": same, "30": same})
    assert repeated["estado"] == "no_aplica"
    distinct = comparar_ventanas({"7": np.array([1.0, 2.0]), "15": np.array([2.0, 3.0]), "30": np.array([3.0, 4.0])})
    assert distinct["estado"] == "ensayo_simulado"
    assert distinct["es_fwi_observado"] is False
