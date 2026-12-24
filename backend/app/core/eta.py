import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.config import get_settings

IST = ZoneInfo("Asia/Kolkata")
ROAD_FACTOR = 1.3  # roads are longer than the straight line
SPEED_KMH = 25  # average city delivery speed
EARTH_RADIUS_KM = 6371.0


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Straight-line distance between two (lat, lng) points on the Earth's surface."""
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def travel_minutes(distance_km: float) -> int:
    return math.ceil(distance_km * ROAD_FACTOR / SPEED_KMH * 60)


def delivery_eta(prep_minutes: int, distance_km: float) -> int:
    return prep_minutes + travel_minutes(distance_km)


def _parse(hhmm: str) -> time:
    hours, minutes = hhmm.split(":")
    return time(int(hours), int(minutes))


def is_open_now(is_open: bool, open_hours: str, now: datetime | None = None) -> bool:
    if not is_open:
        return False
    if not get_settings().enforce_open_hours:
        return True
    start, end = (_parse(part) for part in open_hours.split("-"))
    current = (now or datetime.now(IST)).astimezone(IST).time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end  # window crosses midnight, e.g. 18:00-02:00