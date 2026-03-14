# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Adapter: messages DB (Telegram/Signal) → EventCards."""
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from days_common import new_id, RAW_DIR, load_config

CONVERSATION_THRESHOLD = 3
CONVERSATION_SIGNIFICANCE = 0.5
MESSAGE_SIGNIFICANCE = 0.3


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Messages adapter for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    config = load_config()
    db_path = Path(config.get("sources", {}).get("messages", {}).get("db_path",
                   "~/.claude/local/messages/messages.db")).expanduser()

    if not db_path.exists():
        print(f"[messages] Database not found: {db_path}", file=sys.stderr)
        return

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
    except sqlite3.Error as e:
        print(f"[messages] Database error: {e}", file=sys.stderr)
        return

    query = """
        SELECT m.thread_id, t.title, COUNT(*) as msg_count,
               MIN(m.platform_ts) as first_ts, MAX(m.platform_ts) as last_ts,
               GROUP_CONCAT(DISTINCT c.display_name) as participants
        FROM messages m
        LEFT JOIN threads t ON m.thread_id = t.id
        LEFT JOIN contacts c ON m.sender_id = c.id
        WHERE date(m.platform_ts) = ?
        GROUP BY m.thread_id
    """

    try:
        rows = conn.execute(query, (date_str,)).fetchall()
    except sqlite3.Error as e:
        print(f"[messages] Query error: {e}", file=sys.stderr)
        conn.close()
        return

    cards = []
    for row in rows:
        thread_id = row["thread_id"] or "unknown"
        thread_title = row["title"]
        msg_count = row["msg_count"]
        first_ts = row["first_ts"] or f"{date_str}T00:00:00"
        participants_raw = row["participants"] or ""

        # Parse participants
        participants = [p.strip() for p in participants_raw.split(",") if p.strip()]

        # Determine type and significance
        if msg_count > CONVERSATION_THRESHOLD:
            event_type = "CONVERSATION"
            significance = CONVERSATION_SIGNIFICANCE
        else:
            event_type = "MESSAGE"
            significance = MESSAGE_SIGNIFICANCE

        # Build title
        if thread_title:
            title = thread_title
        elif participants:
            title = f"Chat with {', '.join(participants[:3])}"
            if len(participants) > 3:
                title += f" +{len(participants) - 3} more"
        else:
            title = f"Thread {thread_id}"

        description = f"{msg_count} messages in {title}"

        card = {
            "id": new_id(),
            "day_date": date_str,
            "title": title,
            "type": event_type,
            "source": "messages",
            "source_id": f"messages:thread:{thread_id}:{date_str}",
            "t_occurred": first_ts,
            "description": description,
            "summary": description,
            "content": "",
            "tags": ["messages"],
            "significance": significance,
            "author": "external",
            "adapter": "adapter_messages",
            "entities_mentioned": participants,
        }
        cards.append(card)
        print(json.dumps(card))

    conn.close()

    # Save raw
    if cards:
        raw_dir = RAW_DIR / date_str
        raw_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_dir / "messages.jsonl", "a") as f:
            for card in cards:
                f.write(json.dumps(card) + "\n")

    print(f"[messages] Emitted {len(cards)} events for {date_str}", file=sys.stderr)


if __name__ == "__main__":
    main()
