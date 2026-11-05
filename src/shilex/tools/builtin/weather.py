"""Weather from Open-Meteo (no key). Only the city name / coordinates are sent.

Open-Meteo's free API is for non-commercial use; a paid plan or another
provider is needed before a commercial release (see docs/PROVENANCE.md).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, Field

from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

DAILY = "temperature_2m_max,temperature_2m_min,precipitation_probability_max"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# WMO weather codes -> words
_CODES = {
    0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers",
    81: "rain showers", 82: "heavy showers", 95: "thunderstorm", 96: "thunderstorm with hail",
    99: "thunderstorm with hail",
}  # fmt: skip


class WeatherArgs(BaseModel):
    city: str = Field(default="", max_length=80, description="City; empty = the user's city.")


class WeatherProblem(Exception):
    """A user-facing reason the weather couldn't be fetched."""


async def fetch_weather(client: httpx.AsyncClient, city: str) -> str:
    """One line, e.g. "Pune: 29°C now, clear; today 21-33°C, 10% chance of rain."."""
    try:
        geo = await client.get(GEOCODE_URL, params={"name": city, "count": 1})
        places: list[dict[str, Any]] = geo.json().get("results") or []
        if not places:
            raise WeatherProblem(f"I couldn't find a place called {city}.")
        place = places[0]
        resp = await client.get(
            FORECAST_URL,
            params={
                "latitude": place["latitude"], "longitude": place["longitude"],
                "current": "temperature_2m,weather_code",
                "daily": DAILY,
                "forecast_days": 1, "timezone": "auto",
            },
        )  # fmt: skip
        data = resp.json()
    except (httpx.HTTPError, ValueError, KeyError):
        raise WeatherProblem("The weather service didn't answer.") from None
    current, daily = data.get("current") or {}, data.get("daily") or {}
    sky = _CODES.get(int(current.get("weather_code", -1)), "")
    rain = (daily.get("precipitation_probability_max") or [None])[0]
    high = (daily.get("temperature_2m_max") or [None])[0]
    low = (daily.get("temperature_2m_min") or [None])[0]
    name = place.get("name", city)
    return f"{name}: {current.get('temperature_2m')}°C now, {sky}; today {low}–{high}°C" + (
        f", {rain}% chance of rain." if rain is not None else "."
    )


def weather_tool(home_city: Callable[[], str], http: httpx.AsyncClient | None = None) -> ToolSpec:
    client = http or httpx.AsyncClient(timeout=10)

    async def weather(args: WeatherArgs, ctx: ToolContext) -> ToolResult:
        city = args.city.strip() or home_city().strip()
        if not city:
            return ToolResult.failure(
                "needs_clarification",
                "Which city? (The user can also set their city in Settings → General.)",
            )
        with ctx.reporter.step("Check weather"):
            try:
                line = await fetch_weather(client, city)
            except WeatherProblem as problem:
                code = "not_found" if "couldn't find" in str(problem) else "weather_failed"
                return ToolResult.failure(code, str(problem))
        return ToolResult.success(line)

    return ToolSpec(
        id="system.weather",
        model_name="get_weather",
        display_name="Check weather",
        description="Current weather and today's forecast for a city (default: the user's city).",
        input_model=WeatherArgs,
        handler=weather,
        risk=RiskLevel.READ_ONLY,
        permissions=frozenset({Permission.NETWORK}),
        timeout_s=20,
    )
