"""Сколько минимум нужно времени, чтобы попасть из одного города в другой.

Расстояние берём по прямой, поэтому время получается меньше настоящего:
так честный клиент реже попадает под подозрение.
"""

from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371
CAR_KM_PER_HOUR = 110
PLANE_KM_PER_HOUR = 800
AIRPORTS_HOURS = 1.5
# Если города нет в списке, расстояние неизвестно.
UNKNOWN_CITY_TIME = timedelta(hours=2)

# Широта и долгота.
CITIES = {
    "Актау": (43.65, 51.17),
    "Актобе": (50.28, 57.17),
    "Алматы": (43.24, 76.89),
    "Астана": (51.17, 71.43),
    "Атырау": (47.11, 51.92),
    "Жезказган": (47.78, 67.71),
    "Караганда": (49.80, 73.10),
    "Кокшетау": (53.28, 69.39),
    "Конаев": (43.87, 77.07),
    "Костанай": (53.21, 63.62),
    "Кызылорда": (44.85, 65.51),
    "Павлодар": (52.29, 76.97),
    "Петропавловск": (54.87, 69.15),
    "Семей": (50.41, 80.23),
    "Талдыкорган": (45.02, 78.37),
    "Тараз": (42.90, 71.37),
    "Туркестан": (43.30, 68.25),
    "Уральск": (51.23, 51.37),
    "Усть-Каменогорск": (49.95, 82.61),
    "Шымкент": (42.32, 69.59),
}


def shortest_trip(first, second):
    """Минимальное время в пути: на машине или самолётом, что быстрее."""
    if first not in CITIES or second not in CITIES:
        return UNKNOWN_CITY_TIME
    distance = _distance_km(CITIES[first], CITIES[second])
    by_car = distance / CAR_KM_PER_HOUR
    by_plane = AIRPORTS_HOURS + distance / PLANE_KM_PER_HOUR
    return timedelta(hours=min(by_car, by_plane))


def _distance_km(first, second):
    lat1, lon1, lat2, lon2 = [radians(value) for value in first + second]
    part = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(part))
