"""Weather tool backed by the free, key-less Open-Meteo API.

This module exposes a single function, ``get_weather``, designed to be used as a
tool by a Microsoft Agent Framework agent. The function's type annotations and
docstring are turned into the tool's JSON schema automatically by the framework,
so the LLM knows what argument to pass and what the tool does.
"""

import asyncio
from typing import Annotated, Any

import httpx
from pydantic import Field

# https://open-meteo.com/en/docs#weathervariables — WMO weather interpretation codes.
WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


async def _get_json(http: httpx.AsyncClient, url: str, params: dict[str, Any], *, retries: int = 3) -> Any:
    """GET ``url`` and return parsed JSON, retrying on transient 5xx errors.

    Open-Meteo's gateway occasionally returns a 502/503; a couple of quick
    retries make the tool reliable without masking real client errors (4xx).
    """
    last_exc: httpx.HTTPStatusError | None = None
    for attempt in range(retries):
        resp = await http.get(url, params=params)
        if resp.status_code < 500:
            resp.raise_for_status()
            return resp.json()
        last_exc = httpx.HTTPStatusError(
            f"{resp.status_code} from {url}", request=resp.request, response=resp
        )
        if attempt < retries - 1:
            await asyncio.sleep(0.5 * (attempt + 1))
    raise last_exc  # type: ignore[misc]


async def get_weather(
    city: Annotated[
        str,
        Field(description="The city to look up, e.g. 'London', 'Tokyo' or 'San Francisco'."),
    ],
) -> str:
    """Get the current weather conditions for a given city.

    Uses the free Open-Meteo API (no API key required). It first geocodes the
    city name to coordinates, then fetches the current conditions for those
    coordinates.
    """
    async with httpx.AsyncClient(timeout=15.0) as http:
        # 1. Resolve the city name to latitude/longitude.
        geo = await _get_json(http, GEOCODE_URL, {"name": city, "count": 1, "language": "en"})
        results = geo.get("results")
        if not results:
            return f"Sorry, I couldn't find a place called {city!r}."

        place = results[0]
        lat, lon = place["latitude"], place["longitude"]
        label = ", ".join(
            part for part in (place.get("name"), place.get("admin1"), place.get("country")) if part
        )

        # 2. Fetch current conditions for those coordinates.
        forecast = await _get_json(
            http,
            FORECAST_URL,
            {
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
            },
        )
        current = forecast["current"]

    description = WMO_WEATHER_CODES.get(current["weather_code"], "Unknown conditions")
    return (
        f"Current weather in {label}: {description}, "
        f"{current['temperature_2m']}°C, "
        f"humidity {current['relative_humidity_2m']}%, "
        f"wind {current['wind_speed_10m']} km/h."
    )
