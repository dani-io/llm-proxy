"""weather tool — current weather and daily forecast from Open-Meteo (no key)."""
from tools._http import ToolHTTPError, get_json

SUMMARY = "Weather now + forecast for a place (Open-Meteo)"
HINT = "For weather questions call weather (place name in English)."

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "weather",
        "description": "Get the current weather and a daily forecast (up to 7 days) for a city or place.",
        "parameters": {
            "type": "object",
            "properties": {
                "location": {"type": "string",
                             "description": "City or place name in English, e.g. 'Tehran', 'Shiraz', 'Vancouver'. Add the country if ambiguous: 'London, Canada'."},
                "days": {"type": "integer", "minimum": 1, "maximum": 7,
                         "description": "Forecast days including today (default 3)."},
            },
            "required": ["location"],
        },
    },
}

# WMO weather interpretation codes
WMO = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog",
    48: "depositing rime fog", 51: "light drizzle", 53: "drizzle", 55: "dense drizzle",
    56: "light freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "light freezing rain", 67: "freezing rain", 71: "light snow",
    73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light rain showers",
    81: "rain showers", 82: "violent rain showers", 85: "light snow showers",
    86: "snow showers", 95: "thunderstorm", 96: "thunderstorm with light hail",
    99: "thunderstorm with heavy hail",
}


def _place(r: dict) -> str:
    return ", ".join(x for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)


def format_forecast(place: dict, data: dict) -> str:
    cur, cu = data.get("current") or {}, data.get("current_units") or {}
    lines = [f"Weather for {_place(place)} (local time zone {data.get('timezone', '?')})"]
    if cur:
        lines.append(
            f"Now ({cur.get('time', '?')}): {WMO.get(cur.get('weather_code'), 'unknown')}, "
            f"{cur.get('temperature_2m')}{cu.get('temperature_2m', '°C')} "
            f"(feels like {cur.get('apparent_temperature')}{cu.get('apparent_temperature', '°C')}), "
            f"humidity {cur.get('relative_humidity_2m')}%, wind {cur.get('wind_speed_10m')} {cu.get('wind_speed_10m', 'km/h')}"
        )
    d = data.get("daily") or {}
    for i, day in enumerate(d.get("time") or []):
        def g(k):
            v = d.get(k) or []
            return v[i] if i < len(v) else None
        lines.append(
            f"{day}: {WMO.get(g('weather_code'), 'unknown')}, {g('temperature_2m_min')}…{g('temperature_2m_max')}°C, "
            f"precipitation {g('precipitation_sum')} mm (chance {g('precipitation_probability_max')}%)"
        )
    return "\n".join(lines)


async def execute(location: str, days: int = 3) -> str:
    name = (location or "").strip()
    if not name:
        return "Error: give a city or place."
    try:
        days = max(1, min(7, int(days)))
    except (TypeError, ValueError):
        days = 3
    try:
        geo = await get_json(GEOCODE, {"name": name.split(",")[0].strip(), "count": 5,
                                       "language": "en", "format": "json"})
        results = (geo or {}).get("results") or []
        if not results:
            return f"No place found for '{name}'. Try the English name, or add the country."
        # 'London, Canada' -> prefer a match whose country/region contains 'Canada'
        hint = name.split(",", 1)[1].strip().lower() if "," in name else ""
        place = next((r for r in results if hint and hint in _place(r).lower()), results[0])
        data = await get_json(FORECAST, {
            "latitude": place["latitude"], "longitude": place["longitude"],
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
            "timezone": "auto", "forecast_days": days,
        })
    except ToolHTTPError as e:
        return f"Error getting weather: {e}"
    return format_forecast(place, data)
