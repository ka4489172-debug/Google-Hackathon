"""Google Maps Routes wrapper with cache and mock mode."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from typing import Any

import googlemaps
import polyline as polyline_lib
import structlog

from greenwave.config import settings
from greenwave.tools.db import get_route_cache, set_route_cache
from greenwave.tools.mocks import mock_route_response

log = structlog.get_logger()

_client: googlemaps.Client | None = None


def _get_client() -> googlemaps.Client | None:
    global _client
    if _client is None and settings.google_maps_api_key:
        _client = googlemaps.Client(key=settings.google_maps_api_key)
    return _client


def _cache_key(origin: tuple[float, float], dest: tuple[float, float], hour: int) -> str:
    payload = (
        f"{round(origin[0], 3)},{round(origin[1], 3)}|"
        f"{round(dest[0], 3)},{round(dest[1], 3)}|{hour}"
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _haversine_m(a: tuple[float, float], b: tuple[float, float]) -> int:
    R = 6371000.0
    lat1, lng1 = map(radians, a)
    lat2, lng2 = map(radians, b)
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlng / 2) ** 2
    return int(2 * R * asin(sqrt(h)))


async def compute_route(
    origin: tuple[float, float],
    destination: tuple[float, float],
    severity: str = "critical",
) -> dict[str, Any]:
    """Returns {polyline, eta_s, distance_m, route_geom_wkt}.

    Cached by (origin_h3, dest_h3, hour_of_day) for 1 hour.
    """
    hour = datetime.now(timezone.utc).hour
    key = _cache_key(origin, destination, hour)

    cached = await get_route_cache(key)
    if cached is not None:
        log.debug("maps.cache_hit")
        return cached

    if settings.is_mock or not settings.google_maps_api_key:
        result = mock_route_response()
        await set_route_cache(key, origin, destination, hour, result)
        return result

    client = _get_client()
    if client is None:
        raise RuntimeError("GOOGLE_MAPS_API_KEY not configured")

    directions = client.directions(
        origin=origin,
        destination=destination,
        mode="driving",
        departure_time="now",
        traffic_model="best_guess",
    )
    if not directions:
        raise RuntimeError(f"No route from {origin} to {destination}")

    route = directions[0]
    leg = route["legs"][0]
    encoded = route["overview_polyline"]["points"]
    coords = polyline_lib.decode(encoded)  # list[(lat, lng)]

    duration = leg.get("duration_in_traffic", leg["duration"])
    result = {
        "polyline": coords,
        "eta_s": int(duration["value"]),
        "distance_m": int(leg["distance"]["value"]),
        "route_geom_wkt": "LINESTRING("
        + ", ".join(f"{lng} {lat}" for lat, lng in coords)
        + ")",
    }
    await set_route_cache(key, origin, destination, hour, result)
    return result


def distance_along_polyline_m(
    polyline: list[tuple[float, float]], idx: int
) -> int:
    """Arc-length from polyline[0] to polyline[idx]."""
    total = 0
    for i in range(min(idx, len(polyline) - 1)):
        total += _haversine_m(polyline[i], polyline[i + 1])
    return total


def total_polyline_length_m(polyline: list[tuple[float, float]]) -> int:
    return distance_along_polyline_m(polyline, len(polyline) - 1)
