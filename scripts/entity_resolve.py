# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Entity resolution for claude-days — maps mentions to canonical entities."""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

# Ensure scripts dir is importable
sys.path.insert(0, str(Path(__file__).parent))

from days_common import STATE_DIR

ALIASES_FILE = STATE_DIR / "entity-aliases.yml"
UNRESOLVED_FILE = STATE_DIR / "unresolved.jsonl"

# Module-level cache — loaded once per process
_lookup: dict[str, dict] | None = None


def _load_aliases() -> dict[str, dict]:
    """Build lookup: lowercase name/alias -> {canonical_name, type, tier}."""
    global _lookup
    if _lookup is not None:
        return _lookup

    _lookup = {}
    if not ALIASES_FILE.exists():
        return _lookup

    with open(ALIASES_FILE) as f:
        data = yaml.safe_load(f) or {}

    # Persons
    for entry in data.get("persons", []):
        canonical = entry["canonical"]
        tier = entry.get("tier")
        record = {"canonical_name": canonical, "type": "PERSON", "tier": tier}
        _lookup[canonical.lower()] = record
        for alias in entry.get("aliases", []):
            _lookup[alias.lower()] = record

    # Projects
    for entry in data.get("projects", []):
        canonical = entry["canonical"]
        record = {"canonical_name": canonical, "type": "PROJECT", "tier": None}
        _lookup[canonical.lower()] = record
        for alias in entry.get("aliases", []):
            _lookup[alias.lower()] = record

    # Suppressed — resolve to empty sentinel dict
    for name in data.get("suppressed", []):
        _lookup[name.lower()] = {"_suppressed": True}

    return _lookup


def resolve(name: str) -> dict | None:
    """Resolve a name to its canonical entity.

    Returns {canonical_name, type, tier} or None if unknown/suppressed.
    """
    lookup = _load_aliases()
    key = name.strip().lower()
    if key not in lookup:
        return None
    entry = lookup[key]
    if entry.get("_suppressed"):
        return None
    return entry


def is_suppressed(name: str) -> bool:
    """Check if a name is in the suppressed list."""
    lookup = _load_aliases()
    key = name.strip().lower()
    return key in lookup and lookup[key].get("_suppressed", False)


def resolve_and_link(conn: sqlite3.Connection, event_id: str, names: list[str], role: str = "mention") -> None:
    """For each name, resolve to entity, create entity row if new, link to event.

    Unresolvable names (not in alias file) are logged to unresolved.jsonl.
    Suppressed names are silently skipped.
    """
    for name in names:
        name = name.strip()
        if not name:
            continue

        if is_suppressed(name):
            continue

        resolved = resolve(name)

        if resolved is None:
            # Unknown entity — log it
            _log_unresolved(name, event_id)
            # Still create as UNKNOWN entity for tracking
            entity_id = _ensure_entity(conn, name, "UNKNOWN", tier=None)
        else:
            entity_id = _ensure_entity(
                conn,
                resolved["canonical_name"],
                resolved["type"],
                tier=resolved["tier"],
            )

        # Link entity to event
        conn.execute(
            "INSERT OR IGNORE INTO event_entities (event_id, entity_id, role) VALUES (?, ?, ?)",
            (event_id, entity_id, role),
        )

    conn.commit()


def _ensure_entity(conn: sqlite3.Connection, canonical_name: str, entity_type: str, tier: int | None) -> str:
    """Create entity if it doesn't exist, return its id."""
    row = conn.execute(
        "SELECT id FROM entities WHERE canonical_name = ?", (canonical_name,)
    ).fetchone()
    if row:
        return row[0]

    # Look up aliases from the alias file for storage
    lookup = _load_aliases()
    aliases = []
    for key, val in lookup.items():
        if not val.get("_suppressed") and val.get("canonical_name") == canonical_name and key != canonical_name.lower():
            aliases.append(key)

    from days_common import new_id
    entity_id = new_id()
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """INSERT INTO entities (id, type, canonical_name, aliases, relationship_tier, first_seen, last_seen)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (entity_id, entity_type, canonical_name, json.dumps(aliases), tier, now, now),
    )
    return entity_id


def _log_unresolved(name: str, event_id: str) -> None:
    """Append unresolved name to jsonl log."""
    UNRESOLVED_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "name": name,
        "event_id": event_id,
        "timestamp": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    with open(UNRESOLVED_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main():
    """CLI test: resolve names passed as arguments."""
    import sys
    if len(sys.argv) < 2:
        print("Usage: entity_resolve.py <name> [<name> ...]")
        print("Resolves names against entity-aliases.yml")
        return

    for name in sys.argv[1:]:
        if is_suppressed(name):
            print(f"  {name} -> [SUPPRESSED]")
        else:
            result = resolve(name)
            if result:
                print(f"  {name} -> {result['canonical_name']} ({result['type']}, tier {result['tier']})")
            else:
                print(f"  {name} -> [UNKNOWN]")


if __name__ == "__main__":
    main()
