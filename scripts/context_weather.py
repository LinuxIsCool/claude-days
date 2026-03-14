# /// script
# requires-python = ">=3.11"
# dependencies = ["requests", "pyyaml"]
# ///
"""Context: weather data from Open-Meteo API."""
import json
import sys
from datetime import datetime, date
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from days_common import load_config

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Foggy", 48: "Rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    56: "Light freezing drizzle", 57: "Dense freezing drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Light freezing rain", 67: "Heavy freezing rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
}

# Request timeout in seconds
API_TIMEOUT = 15


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Weather context for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    config = load_config()
    loc = config.get("location", {})
    lat = loc.get("lat", 49.2827)
    lon = loc.get("lon", -123.1207)
    timezone = loc.get("timezone", "America/Vancouver")

    target = date.fromisoformat(date_str)
    today = date.today()

    # Choose API endpoint: archive for past dates, forecast for today/future
    if target < today:
        api_url = ARCHIVE_URL
    else:
        api_url = FORECAST_URL

    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code,uv_index_max,sunrise,sunset",
        "timezone": timezone,
        "start_date": date_str,
        "end_date": date_str,
    }

    try:
        resp = requests.get(api_url, params=params, timeout=API_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[weather] API error: {e}", file=sys.stderr)
        sys.exit(1)

    data = resp.json()
    daily = data.get("daily", {})

    if not daily or not daily.get("time"):
        print(f"[weather] No data returned for {date_str}", file=sys.stderr)
        sys.exit(1)

    # Extract values (index 0 since we requested a single day)
    weather_code = daily.get("weather_code", [None])[0]
    weather_description = WMO_CODES.get(weather_code, f"Unknown ({weather_code})")

    sunrise = daily.get("sunrise", [None])[0]
    sunset = daily.get("sunset", [None])[0]

    # Compute day length from sunrise/sunset
    day_length_hours = None
    if sunrise and sunset:
        try:
            sr = datetime.fromisoformat(sunrise)
            ss = datetime.fromisoformat(sunset)
            day_length_hours = round((ss - sr).total_seconds() / 3600.0, 2)
        except ValueError:
            pass

    result = {
        "date": date_str,
        "temp_high_c": daily.get("temperature_2m_max", [None])[0],
        "temp_low_c": daily.get("temperature_2m_min", [None])[0],
        "precipitation_mm": daily.get("precipitation_sum", [None])[0],
        "weather_code": weather_code,
        "weather_description": weather_description,
        "uv_index_max": daily.get("uv_index_max", [None])[0],
        "sunrise": sunrise,
        "sunset": sunset,
        "day_length_hours": day_length_hours,
    }

    print(json.dumps(result))


if __name__ == "__main__":
    main()
