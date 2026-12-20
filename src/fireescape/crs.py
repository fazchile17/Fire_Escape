"""Transformación WGS84 ↔ UTM 19S. Las distancias del piloto se miden en metros proyectados."""

from __future__ import annotations

import math

A = 6378137.0
F = 1.0 / 298.257223563
K0 = 0.9996
E2 = F * (2.0 - F)
EP2 = E2 / (1.0 - E2)
FALSE_EASTING = 500000.0
FALSE_NORTHING_SOUTH = 10000000.0


def zone_of(lon_deg: float) -> int:
    return int((lon_deg + 180.0) // 6.0) + 1


def _central_meridian(zone: int) -> float:
    return math.radians((zone - 1) * 6 - 180 + 3)


def wgs84_to_utm(lon_deg: float, lat_deg: float, zone: int = 19, south: bool = True) -> tuple[float, float]:
    lon0 = _central_meridian(zone)
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    tan_lat = math.tan(lat)
    n = A / math.sqrt(1.0 - E2 * sin_lat * sin_lat)
    t = tan_lat * tan_lat
    c = EP2 * cos_lat * cos_lat
    aa = cos_lat * (lon - lon0)
    m = A * (
        (1.0 - E2 / 4.0 - 3.0 * E2**2 / 64.0 - 5.0 * E2**3 / 256.0) * lat
        - (3.0 * E2 / 8.0 + 3.0 * E2**2 / 32.0 + 45.0 * E2**3 / 1024.0) * math.sin(2.0 * lat)
        + (15.0 * E2**2 / 256.0 + 45.0 * E2**3 / 1024.0) * math.sin(4.0 * lat)
        - (35.0 * E2**3 / 3072.0) * math.sin(6.0 * lat)
    )
    easting = FALSE_EASTING + K0 * n * (
        aa
        + (1.0 - t + c) * aa**3 / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * EP2) * aa**5 / 120.0
    )
    northing = K0 * (
        m
        + n * tan_lat
        * (
            aa**2 / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * aa**4 / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * EP2) * aa**6 / 720.0
        )
    )
    if south:
        northing += FALSE_NORTHING_SOUTH
    return easting, northing


def utm_to_wgs84(easting: float, northing: float, zone: int = 19, south: bool = True) -> tuple[float, float]:
    x = easting - FALSE_EASTING
    y = northing - FALSE_NORTHING_SOUTH if south else northing
    lon0 = _central_meridian(zone)
    e1 = (1.0 - math.sqrt(1.0 - E2)) / (1.0 + math.sqrt(1.0 - E2))
    mu = y / (K0 * A * (1.0 - E2 / 4.0 - 3.0 * E2**2 / 64.0 - 5.0 * E2**3 / 256.0))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4.0 * mu)
        + (151.0 * e1**3 / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * e1**4 / 512.0) * math.sin(8.0 * mu)
    )
    sin_phi = math.sin(phi1)
    cos_phi = math.cos(phi1)
    n1 = A / math.sqrt(1.0 - E2 * sin_phi * sin_phi)
    t1 = math.tan(phi1) ** 2
    c1 = EP2 * cos_phi * cos_phi
    r1 = A * (1.0 - E2) / (1.0 - E2 * sin_phi * sin_phi) ** 1.5
    d = x / (n1 * K0)
    lat = phi1 - (n1 * math.tan(phi1) / r1) * (
        d**2 / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * EP2) * d**4 / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * EP2 - 3.0 * c1 * c1) * d**6 / 720.0
    )
    lon = lon0 + (
        d
        - (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * EP2 + 24.0 * t1 * t1) * d**5 / 120.0
    ) / cos_phi
    return math.degrees(lon), math.degrees(lat)
