"""La fórmula del 20 % se prueba con eventos ficticios. Eso no mide personas."""

from fireescape.evaluacion import medir_latencia, resumir_participantes
from fireescape.scenarios import run_scenario


def test_sin_participantes_la_meta_queda_sin_medicion():
    empty = resumir_participantes([])
    assert empty["meta_humana_medida"] is False


def test_la_instrumentacion_calcula_la_reduccion_de_un_ensayo():
    events = [
        {"participante": "ensayo", "tarea": "reconocer", "condicion": "base_sin_sistema", "segundos": 100, "acierto": True, "orden": 1},
        {"participante": "ensayo", "tarea": "reconocer", "condicion": "con_sistema", "segundos": 80, "acierto": False, "orden": 2},
    ]
    summary = resumir_participantes(events)
    assert summary["meta_humana_medida"] is True
    assert summary["reduccion_media_porcentual"] == 20
    assert summary["errores"] == 1
    assert "no acredita" in summary["nota"]


def test_la_latencia_no_se_informa_como_tiempo_humano():
    measure = medir_latencia(lambda: run_scenario("base"), repeticiones=1)
    assert measure["es_tiempo_humano"] is False
    assert measure["sla"] is None
    assert measure["latencia_mediana_s"] >= 0
    assert measure["tamano_entrada"]["celdas"] == 256
