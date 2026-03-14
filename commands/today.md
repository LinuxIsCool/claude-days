---
name: today
description: Show everything that happened today — events, weather, moon, entities, predictions
---

Show today's day summary. If no events exist for today, run ingestion first.

## Steps

1. Check if today has events:
   ```bash
   sqlite3 ~/.claude/local/days/days.db "SELECT event_count FROM days WHERE date = date('now', 'localtime')"
   ```

2. If no events or day doesn't exist, run ingestion:
   ```bash
   uv run ~/.claude/plugins/local/legion-plugins/plugins/claude-days/scripts/ingest.py
   ```

3. Query and display:
   - Day context (weather, moon, season)
   - Events grouped by source
   - Top 5 events by significance
   - Active entities
   - Predictions (made today + resolving today)

4. Format as a structured daily report.
