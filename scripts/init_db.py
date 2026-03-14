# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Initialize the claude-days SQLite database."""
import sys
from pathlib import Path

# Ensure scripts dir is importable
sys.path.insert(0, str(Path(__file__).parent))

from days_common import get_db


def main():
    conn = get_db()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    print(f"[days] Database initialized with {len(tables)} tables: {', '.join(r[0] for r in tables)}")
    conn.close()


if __name__ == "__main__":
    main()
