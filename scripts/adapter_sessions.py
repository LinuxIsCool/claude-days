# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Adapter: Claude Code session logs → EventCards."""
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from days_common import new_id, RAW_DIR, load_config

SESSION_SIGNIFICANCE = 0.4
# How many days of mtime slack to allow when filtering session files
MTIME_SLACK_DAYS = 2


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Sessions adapter for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    config = load_config()
    default_sessions_path = str(Path.home() / ".claude" / "local" / "logging" / "sessions")
    sessions_path = Path(config.get("sources", {}).get("sessions", {}).get("path",
                         default_sessions_path)).expanduser()

    if not sessions_path.exists():
        print(f"[sessions] Sessions directory not found: {sessions_path}", file=sys.stderr)
        return

    target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    # mtime window for quick filtering
    mtime_earliest = datetime.combine(target_date - timedelta(days=MTIME_SLACK_DAYS),
                                      datetime.min.time()).timestamp()
    mtime_latest = datetime.combine(target_date + timedelta(days=MTIME_SLACK_DAYS + 1),
                                    datetime.min.time()).timestamp()

    cards = []

    for entry in sessions_path.iterdir():
        if not entry.name.endswith(".jsonl"):
            continue

        # Quick mtime check to skip obviously old files
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime < mtime_earliest or mtime > mtime_latest:
            continue

        # Read first line to check if session is near target date
        session_id = entry.stem
        events_on_date = []

        try:
            with open(entry) as f:
                first_line = f.readline()
                if not first_line.strip():
                    continue
                try:
                    first_evt = json.loads(first_line)
                except json.JSONDecodeError:
                    continue

                first_ts = first_evt.get("ts", "")
                if not first_ts:
                    continue

                # Parse date from timestamp — check if within 1 day
                try:
                    first_date = datetime.fromisoformat(first_ts).date()
                except ValueError:
                    continue

                diff = abs((first_date - target_date).days)
                if diff > 1:
                    continue

                # This session might have events on target date. Process it.
                # Re-check first event
                if first_date == target_date:
                    events_on_date.append(first_evt)

                # Read remaining lines
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        evt = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    ts = evt.get("ts", "")
                    if not ts:
                        continue
                    try:
                        evt_date = datetime.fromisoformat(ts).date()
                    except ValueError:
                        continue
                    if evt_date == target_date:
                        events_on_date.append(evt)
        except (OSError, PermissionError) as e:
            print(f"[sessions] Error reading {entry}: {e}", file=sys.stderr)
            continue

        if not events_on_date:
            continue

        # Summarize the session's activity on this date
        event_types = defaultdict(int)
        tool_names = set()
        first_user_msg = None
        first_ts_str = events_on_date[0].get("ts", f"{date_str}T00:00:00")

        for evt in events_on_date:
            etype = evt.get("type", "unknown")
            event_types[etype] += 1

            # Capture first user message for title
            if etype == "UserMessage" and first_user_msg is None:
                content = evt.get("content", "")
                if isinstance(content, str) and content.strip():
                    first_user_msg = content.strip()

            # Track tool names
            if etype in ("PreToolUse", "PostToolUse"):
                data = evt.get("data", {})
                tool = data.get("tool_name") or data.get("name", "")
                if tool:
                    tool_names.add(tool)

        # Build title
        if first_user_msg:
            title = first_user_msg[:100]
            if len(first_user_msg) > 100:
                title = title.rsplit(" ", 1)[0] + "..."
        else:
            title = f"Session {session_id[:8]}"

        # Build description
        user_msgs = event_types.get("UserMessage", 0)
        tool_uses = event_types.get("PreToolUse", 0)
        desc_parts = []
        if user_msgs:
            desc_parts.append(f"{user_msgs} user messages")
        if tool_uses:
            desc_parts.append(f"{tool_uses} tool uses")
        total = len(events_on_date)
        description = f"Session with {', '.join(desc_parts)}" if desc_parts else f"Session with {total} events"

        card = {
            "id": new_id(),
            "day_date": date_str,
            "title": title,
            "type": "ACTION",
            "source": "sessions",
            "source_id": f"session:{session_id}",
            "t_occurred": first_ts_str,
            "description": description,
            "summary": description,
            "content": "",
            "tags": ["claude-code", "session"],
            "significance": SESSION_SIGNIFICANCE,
            "author": "legion",
            "adapter": "adapter_sessions",
            "entities_mentioned": [],
        }
        cards.append(card)
        print(json.dumps(card))

    # Save raw
    if cards:
        raw_dir = RAW_DIR / date_str
        raw_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_dir / "sessions.jsonl", "a") as f:
            for card in cards:
                f.write(json.dumps(card) + "\n")

    print(f"[sessions] Emitted {len(cards)} events for {date_str}", file=sys.stderr)


if __name__ == "__main__":
    main()
