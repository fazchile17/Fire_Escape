"""Proyección local frente a un ida y vuelta, sin llamar SRID 0 longitud/latitud."""

import math

from fireescape.crs import utm_to_wgs84, wgs84_to_utm, zone_of


def test_el_ancla_chilena_cae_en_la_zona_19_y_el_viaje_es_corto():
    lon, lat = -70.65, -33.45
    assert zone_of(lon) == 19
    east, north = wgs84_to_utm(lon, lat)
    back_lon, back_lat = utm_to_wgs84(east, north)
    again_east, again_north = wgs84_to_utm(back_lon, back_lat)
    assert math.hypot(again_east - east, again_north - north) < 0.01
    assert abs(back_lon - lon) < 1e-8
    assert abs(back_lat - lat) < 1e-8
    assert 200000 < east < 800000
    assert north > 5000000
