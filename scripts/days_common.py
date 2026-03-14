"""Shared utilities for claude-days scripts."""
import json
import sqlite3
from datetime import date
from pathlib import Path
from uuid import uuid4

DAYS_DIR = Path.home() / ".claude" / "local" / "days"
CONFIG_FILE = DAYS_DIR / "config.yml"
DB_PATH = DAYS_DIR / "days.db"
SCHEMA_FILE = Path(__file__).parent.parent / "data" / "schema.sql"
RAW_DIR = DAYS_DIR / "raw"
STATE_DIR = DAYS_DIR / "state"



def load_config() -> dict:
    """Load config from YAML, falling back to defaults."""
    if CONFIG_FILE.exists():
        import yaml
        with open(CONFIG_FILE) as f:
            return yaml.safe_load(f) or {}
    return default_config()


def default_config() -> dict:
    """Default configuration for claude-days."""
    return {
        "location": {"lat": 0.0, "lon": 0.0, "timezone": "UTC"},
        "sources": {
            "journal": {"enabled": True, "path": "~/.claude/local/journal"},
            "git": {"enabled": True, "repos": []},
            "sessions": {"enabled": True, "path": "~/.claude/local/logging/sessions"},
            "messages": {"enabled": True, "db_path": "~/.claude/local/messages/messages.db"},
        },
    }


def get_db() -> sqlite3.Connection:
    """Open SQLite DB, run schema if tables missing."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    # Check if schema needs init
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    if "days" not in tables:
        with open(SCHEMA_FILE) as f:
            schema = f.read()
        conn.executescript(schema)
    return conn


def get_season(d: date) -> str:
    """Meteorological season for Northern Hemisphere."""
    month = d.month
    if month in (3, 4, 5):
        return "Spring"
    if month in (6, 7, 8):
        return "Summer"
    if month in (9, 10, 11):
        return "Autumn"
    return "Winter"


def ensure_day(conn: sqlite3.Connection, date_str: str) -> None:
    """Create day row if missing."""
    existing = conn.execute(
        "SELECT date FROM days WHERE date = ?", (date_str,)
    ).fetchone()
    if existing:
        return
    d = date.fromisoformat(date_str)
    conn.execute(
        "INSERT INTO days (date, day_of_week, day_of_year, week_number, season) VALUES (?, ?, ?, ?, ?)",
        (date_str, d.strftime("%A"), d.timetuple().tm_yday, d.isocalendar()[1], get_season(d)),
    )
    conn.commit()


def new_id() -> str:
    """Generate a new UUID string."""
    return str(uuid4())


def store_events(conn: sqlite3.Connection, events: list[dict]) -> int:
    """Bulk insert events, dedup by source+source_id. Returns count inserted."""
    inserted = 0
    for ev in events:
        try:
            changes_before = conn.total_changes
            conn.execute(
                """INSERT OR IGNORE INTO events
                   (id, day_date, title, type, source, source_id, t_occurred,
                    description, summary, content, tags, significance, author, adapter)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ev.get("id", new_id()),
                    ev["day_date"],
                    ev["title"],
                    ev["type"],
                    ev["source"],
                    ev["source_id"],
                    ev["t_occurred"],
                    ev.get("description"),
                    ev.get("summary"),
                    ev.get("content"),
                    json.dumps(ev.get("tags", [])),
                    ev.get("significance", 0.5),
                    ev.get("author"),
                    ev.get("adapter"),
                ),
            )
            if conn.total_changes > changes_before:
                inserted += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    return inserted


def search_fts(conn: sqlite3.Connection, query: str, date_str: str | None = None) -> list[dict]:
    """FTS5 search, optionally filtered by date."""
    if date_str:
        rows = conn.execute(
            """SELECT e.* FROM events e
               JOIN events_fts f ON e.rowid = f.rowid
               WHERE events_fts MATCH ? AND e.day_date = ?
               ORDER BY rank""",
            (query, date_str),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT e.* FROM events e
               JOIN events_fts f ON e.rowid = f.rowid
               WHERE events_fts MATCH ?
               ORDER BY rank""",
            (query,),
        ).fetchall()
    return [dict(r) for r in rows]
