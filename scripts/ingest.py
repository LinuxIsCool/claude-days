# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Ingestion orchestrator for claude-days — collects events from all sources for a given date."""
import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

# Ensure scripts dir is importable
sys.path.insert(0, str(Path(__file__).parent))

from days_common import get_db, ensure_day, load_config, store_events, new_id
import entity_resolve


def run_context_script(script_name: str, date_str: str, scripts_dir: Path) -> dict | None:
    """Run a context script as subprocess, return parsed JSON or None on failure."""
    script_path = scripts_dir / script_name
    if not script_path.exists():
        print(f"[days] Warning: context script not found: {script_path}", file=sys.stderr)
        return None

    try:
        result = subprocess.run(
            ["uv", "run", str(script_path), "--date", date_str],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            print(f"[days] Warning: {script_name} failed (exit {result.returncode}): {result.stderr.strip()}", file=sys.stderr)
            return None
        output = result.stdout.strip()
        if not output:
            return None
        return json.loads(output)
    except subprocess.TimeoutExpired:
        print(f"[days] Warning: {script_name} timed out", file=sys.stderr)
        return None
    except json.JSONDecodeError as e:
        print(f"[days] Warning: {script_name} returned invalid JSON: {e}", file=sys.stderr)
        return None
    except FileNotFoundError:
        print(f"[days] Warning: uv not found in PATH", file=sys.stderr)
        return None


def run_adapter(adapter_name: str, date_str: str, scripts_dir: Path) -> list[dict]:
    """Run an adapter script as subprocess, return list of event dicts."""
    script_path = scripts_dir / f"adapter_{adapter_name}.py"
    if not script_path.exists():
        print(f"[days] Warning: adapter not found: {script_path}", file=sys.stderr)
        return []

    try:
        result = subprocess.run(
            ["uv", "run", str(script_path), "--date", date_str],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            print(f"[days] Warning: adapter_{adapter_name} failed (exit {result.returncode}): {result.stderr.strip()}", file=sys.stderr)
            return []
        output = result.stdout.strip()
        if not output:
            return []
        events = []
        for line in output.split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"[days] Warning: adapter_{adapter_name} bad line: {e}", file=sys.stderr)
        return events
    except subprocess.TimeoutExpired:
        print(f"[days] Warning: adapter_{adapter_name} timed out", file=sys.stderr)
        return []
    except FileNotFoundError:
        print(f"[days] Warning: uv not found in PATH", file=sys.stderr)
        return []


def apply_weather(conn, date_str: str, weather: dict) -> None:
    """Update day row with weather context data."""
    conn.execute(
        """UPDATE days SET
           temp_high_c = ?, temp_low_c = ?, precipitation_mm = ?,
           weather_code = ?, uv_index_max = ?,
           sunrise = ?, sunset = ?, day_length_hours = ?
           WHERE date = ?""",
        (
            weather.get("temp_high_c"),
            weather.get("temp_low_c"),
            weather.get("precipitation_mm"),
            weather.get("weather_code"),
            weather.get("uv_index_max"),
            weather.get("sunrise"),
            weather.get("sunset"),
            weather.get("day_length_hours"),
            date_str,
        ),
    )
    conn.commit()


def apply_moon(conn, date_str: str, moon: dict) -> None:
    """Update day row with lunar/astro context data."""
    conn.execute(
        """UPDATE days SET
           lunar_phase = ?, lunar_phase_name = ?,
           sun_sign = ?, moon_sign = ?
           WHERE date = ?""",
        (
            moon.get("lunar_phase"),
            moon.get("lunar_phase_name"),
            moon.get("sun_sign"),
            moon.get("moon_sign"),
            date_str,
        ),
    )
    conn.commit()


def update_day_aggregates(conn, date_str: str) -> None:
    """Update aggregate counts on the day row."""
    conn.execute(
        """UPDATE days SET
           event_count = (SELECT count(*) FROM events WHERE day_date = ?),
           entity_count = (SELECT count(DISTINCT entity_id) FROM event_entities ee JOIN events e ON ee.event_id = e.id WHERE e.day_date = ?),
           prediction_count = (SELECT count(*) FROM predictions WHERE made_on = ?)
           WHERE date = ?""",
        (date_str, date_str, date_str, date_str),
    )
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description="Ingest events for a date")
    parser.add_argument("--date", default=date.today().isoformat(), help="Date to ingest (YYYY-MM-DD)")
    args = parser.parse_args()
    date_str = args.date

    # Validate date format
    try:
        date.fromisoformat(date_str)
    except ValueError:
        print(f"[days] Error: invalid date format: {date_str}", file=sys.stderr)
        sys.exit(1)

    scripts_dir = Path(__file__).parent
    config = load_config()
    conn = get_db()
    ensure_day(conn, date_str)

    # --- Context scripts ---
    weather = run_context_script("context_weather.py", date_str, scripts_dir)
    if weather:
        apply_weather(conn, date_str, weather)

    moon = run_context_script("context_moon.py", date_str, scripts_dir)
    if moon:
        apply_moon(conn, date_str, moon)

    # --- Adapters ---
    sources = config.get("sources", {})
    adapter_names = [name for name, cfg in sources.items() if cfg.get("enabled", True)]

    all_events = []
    source_counts = Counter()

    for adapter_name in adapter_names:
        events = run_adapter(adapter_name, date_str, scripts_dir)
        for ev in events:
            # Ensure required fields
            if "id" not in ev:
                ev["id"] = new_id()
            ev.setdefault("day_date", date_str)
            ev.setdefault("adapter", adapter_name)
            ev.setdefault("source", adapter_name)
        all_events.extend(events)
        source_counts[adapter_name] = len(events)

    # --- Store events ---
    inserted = store_events(conn, all_events)

    # --- Entity resolution ---
    for ev in all_events:
        entities_mentioned = ev.get("entities_mentioned", [])
        if entities_mentioned:
            # Look up actual stored event ID (may differ if INSERT OR IGNORE skipped a dup)
            row = conn.execute(
                "SELECT id FROM events WHERE source = ? AND source_id = ?",
                (ev["source"], ev["source_id"]),
            ).fetchone()
            if row:
                entity_resolve.resolve_and_link(conn, row[0], entities_mentioned)

    # --- Update aggregates ---
    update_day_aggregates(conn, date_str)

    # --- Summary ---
    counts_detail = ", ".join(f"{name}: {count}" for name, count in sorted(source_counts.items()))
    if not counts_detail:
        counts_detail = "no adapters ran"
    print(f"[days] Ingested {inserted} events for {date_str} ({counts_detail})")

    conn.close()


if __name__ == "__main__":
    main()
