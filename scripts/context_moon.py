# /// script
# requires-python = ">=3.11"
# dependencies = ["ephem"]
# ///
"""Context: lunar phase and zodiac positions via PyEphem."""
import json
import math
from datetime import datetime, timedelta

import ephem

# Zodiac signs by ecliptic longitude (degrees)
ZODIAC_SIGNS = [
    (0, "Aries"), (30, "Taurus"), (60, "Gemini"), (90, "Cancer"),
    (120, "Leo"), (150, "Virgo"), (180, "Libra"), (210, "Scorpio"),
    (240, "Sagittarius"), (270, "Capricorn"), (300, "Aquarius"), (330, "Pisces"),
]

DEGREES_PER_RADIAN = 180.0 / math.pi


def ecliptic_to_zodiac(ecliptic_lon_rad: float) -> str:
    """Convert ecliptic longitude in radians to zodiac sign name."""
    degrees = (ecliptic_lon_rad * DEGREES_PER_RADIAN) % 360.0
    sign = "Pisces"  # default for 330-360
    for threshold, name in ZODIAC_SIGNS:
        if degrees >= threshold:
            sign = name
    return sign


def get_phase_name(illumination_today: float, illumination_tomorrow: float) -> str:
    """Determine lunar phase name from illumination percentage and trend.

    illumination: 0-100 percentage from ephem
    Compares today vs tomorrow to determine waxing vs waning.
    """
    is_waxing = illumination_tomorrow > illumination_today

    if illumination_today < 1:
        return "New Moon"
    elif illumination_today > 99:
        return "Full Moon"
    elif 49 <= illumination_today <= 51:
        return "First Quarter" if is_waxing else "Last Quarter"
    elif illumination_today < 49:
        return "Waxing Crescent" if is_waxing else "Waning Crescent"
    else:  # 51-99
        return "Waxing Gibbous" if is_waxing else "Waning Gibbous"


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Moon context for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    d = datetime.strptime(date_str, "%Y-%m-%d")
    d_next = d + timedelta(days=1)

    # Compute for target date (noon for stable reading)
    obs_date = ephem.Date(d.strftime("%Y/%m/%d") + " 12:00:00")
    obs_date_next = ephem.Date(d_next.strftime("%Y/%m/%d") + " 12:00:00")

    # Moon today
    moon = ephem.Moon(obs_date)
    illumination_today = moon.phase  # 0-100

    # Moon tomorrow (for waxing/waning determination)
    moon_next = ephem.Moon(obs_date_next)
    illumination_tomorrow = moon_next.phase

    # Phase name
    phase_name = get_phase_name(illumination_today, illumination_tomorrow)

    # Ecliptic longitudes for zodiac signs
    # ephem gives ra/dec, we need ecliptic longitude
    # For Moon: use the ecliptic longitude from the Ecliptic class
    eq_moon = ephem.Equatorial(moon.g_ra, moon.g_dec, epoch=obs_date)
    ecl_moon = ephem.Ecliptic(eq_moon)
    moon_sign = ecliptic_to_zodiac(float(ecl_moon.lon))

    # Sun
    sun = ephem.Sun(obs_date)
    eq_sun = ephem.Equatorial(sun.g_ra, sun.g_dec, epoch=obs_date)
    ecl_sun = ephem.Ecliptic(eq_sun)
    sun_sign = ecliptic_to_zodiac(float(ecl_sun.lon))

    result = {
        "date": date_str,
        "lunar_phase": round(illumination_today / 100.0, 4),
        "lunar_phase_name": phase_name,
        "lunar_illumination_pct": round(illumination_today, 2),
        "sun_sign": sun_sign,
        "moon_sign": moon_sign,
    }

    print(json.dumps(result))


if __name__ == "__main__":
    main()
