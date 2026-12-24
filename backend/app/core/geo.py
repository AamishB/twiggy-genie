"""Delivery locations. Users pick a city and an area; coordinates are derived, never typed in.

City centres are the mean of each city's restaurant coordinates in the dataset.
"""

CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Mumbai": (19.0590, 72.8782),
    "Pune": (18.5116, 73.8745),
}

# About 4 km from the centre (0.04 degrees of latitude is about 4.4 km)
AREA_OFFSETS: dict[str, tuple[float, float]] = {
    "Central": (0.0, 0.0),
    "North": (0.04, 0.0),
    "South": (-0.04, 0.0),
    "East": (0.0, 0.04),
    "West": (0.0, -0.04),
}

CITIES = tuple(CITY_CENTRES)
AREAS = tuple(AREA_OFFSETS)


def area_coordinates(city: str, area: str) -> tuple[float, float]:
    lat, lng = CITY_CENTRES[city]
    d_lat, d_lng = AREA_OFFSETS[area]
    return lat + d_lat, lng + d_lng