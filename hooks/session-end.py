# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Session-end hook for claude-days — captures raw session data for later ingestion."""
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

RAW_DIR = Path.home() / ".claude" / "local" / "days" / "raw"


def main():
    # Read hook input from stdin
    try:
        raw_input = sys.stdin.read()
        hook_data = json.loads(raw_input) if raw_input.strip() else {}
    except (json.JSONDecodeError, OSError):
        hook_data = {}

    today_str = date.today().isoformat()
    day_raw_dir = RAW_DIR / today_str
    day_raw_dir.mkdir(parents=True, exist_ok=True)

    # Build the session record
    record = {
        "type": "SessionEnd",
        "timestamp": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "session_id": hook_data.get("session_id"),
    }

    # Append to sessions hook log
    sessions_file = day_raw_dir / "sessions-hook.jsonl"
    with open(sessions_file, "a") as f:
        f.write(json.dumps(record) + "\n")

    # Hook output
    print(json.dumps({"result": "[days] session logged"}))


if __name__ == "__main__":
    main()
