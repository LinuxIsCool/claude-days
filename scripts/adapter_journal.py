# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Adapter: journal entries → EventCards."""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from days_common import new_id, RAW_DIR, load_config

SESSION_TYPE_MAP = {
    "brief": "OBSERVATION",
    "design": "WRITING",
    "strategic": "PLAN",
    "debug": "ACTION",
    "reflect": "THOUGHT",
    "plan": "PLAN",
    "note": "OBSERVATION",
    "meeting": "MEETING",
    "research": "DISCOVERY",
}

HIGH_SIGNIFICANCE_TYPES = {"strategic", "design"}
HIGH_SIGNIFICANCE = 0.7
DEFAULT_SIGNIFICANCE = 0.5


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split markdown into YAML frontmatter dict and body text."""
    if not text.startswith("---"):
        return {}, text
    # Find the closing --- marker
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    fm_text = text[3:end].strip()
    body = text[end + 4:].strip()
    try:
        fm = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError as e:
        print(f"[journal] YAML parse error: {e}", file=sys.stderr)
        fm = {}
    return fm, body


def extract_mentions(body: str) -> list[str]:
    """Extract @mentions from body text."""
    return re.findall(r"@(\w[\w\s-]+?)(?:\s|$|[,.])", body)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Journal adapter for claude-days")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Target date YYYY-MM-DD")
    args = parser.parse_args()
    date_str = args.date

    config = load_config()
    journal_path = Path(config.get("sources", {}).get("journal", {}).get("path",
                        "~/.claude/local/journal")).expanduser()
    machine = config.get("sources", {}).get("journal", {}).get("machine", "legion")

    # Build glob path from date: YYYY/MM/DD
    d = datetime.strptime(date_str, "%Y-%m-%d")
    day_dir = journal_path / machine / d.strftime("%Y") / d.strftime("%m") / d.strftime("%d")

    if not day_dir.exists():
        print(f"[journal] No journal directory for {date_str}: {day_dir}", file=sys.stderr)
        return

    cards = []
    for md_file in sorted(day_dir.glob("*.md")):
        text = md_file.read_text()
        fm, body = parse_frontmatter(text)

        session_type = fm.get("session_type", "note")
        event_type = SESSION_TYPE_MAP.get(session_type, "OBSERVATION")

        # Extract entities from ventures + @mentions
        entities = []
        for v in fm.get("ventures", []):
            entities.append(v)
        entities.extend(extract_mentions(body))
        # Author
        author = fm.get("author", "legion")

        # Timestamp: use frontmatter 'created' or fall back to filename pattern
        t_occurred = None
        created = fm.get("created")
        if created:
            if isinstance(created, datetime):
                t_occurred = created.isoformat()
            elif isinstance(created, str):
                t_occurred = created
        if not t_occurred:
            t_occurred = f"{date_str}T00:00:00"

        significance = HIGH_SIGNIFICANCE if session_type in HIGH_SIGNIFICANCE_TYPES else DEFAULT_SIGNIFICANCE

        card = {
            "id": new_id(),
            "day_date": date_str,
            "title": fm.get("title", md_file.stem),
            "type": event_type,
            "source": "journal",
            "source_id": f"journal:{md_file.name}",
            "t_occurred": t_occurred,
            "description": fm.get("description", ""),
            "summary": fm.get("summary", ""),
            "content": body,
            "tags": fm.get("tags", []),
            "significance": significance,
            "author": author,
            "adapter": "adapter_journal",
            "entities_mentioned": entities,
        }
        cards.append(card)
        print(json.dumps(card))

    # Save raw
    if cards:
        raw_dir = RAW_DIR / date_str
        raw_dir.mkdir(parents=True, exist_ok=True)
        with open(raw_dir / "journal.jsonl", "a") as f:
            for card in cards:
                f.write(json.dumps(card) + "\n")

    print(f"[journal] Emitted {len(cards)} events for {date_str}", file=sys.stderr)


if __name__ == "__main__":
    main()
