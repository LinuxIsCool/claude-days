---
name: days
description: >
  Daily knowledge system — query what happened on any day, ingest events from all sources,
  browse day context (weather, moon, entities), and track predictions.
  Use when asking about a specific day, reviewing daily activity, or wanting temporal context.
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
---

# Days

Everything that happens, organized by day. Events from journal entries, git commits, session transcripts, and messages — all collected, entity-resolved, and searchable.

## Quick Queries

**Today's events:**
```sql
sqlite3 ~/.claude/local/days/days.db "SELECT type, title, t_occurred FROM events WHERE day_date = date('now', 'localtime') ORDER BY t_occurred"
```

**Search across all days:**
```sql
sqlite3 ~/.claude/local/days/days.db "SELECT e.day_date, e.title FROM events e JOIN events_fts f ON e.rowid = f.rowid WHERE events_fts MATCH 'search term' ORDER BY e.day_date DESC"
```

**Day context:**
```sql
sqlite3 ~/.claude/local/days/days.db "SELECT date, day_of_week, season, lunar_phase_name, sun_sign, temp_high_c, weather_code, event_count FROM days WHERE date = '2026-03-13'"
```

**Entity activity:**
```sql
sqlite3 ~/.claude/local/days/days.db "SELECT en.canonical_name, en.type, COUNT(*) as appearances FROM entities en JOIN event_entities ee ON en.id = ee.entity_id JOIN events e ON ee.event_id = e.id WHERE e.day_date = '2026-03-13' GROUP BY en.id ORDER BY appearances DESC"
```

**Predictions:**
```sql
sqlite3 ~/.claude/local/days/days.db "SELECT text, confidence, status, resolution_date FROM predictions WHERE made_on = '2026-03-13' OR resolution_date = '2026-03-13'"
```

## Data Locations
- Database: `~/.claude/local/days/days.db`
- Raw events: `~/.claude/local/days/raw/{YYYY-MM-DD}/`
- Config: `~/.claude/local/days/config.yml`
- Entity aliases: `~/.claude/local/days/state/entity-aliases.yml`
- Unresolved entities: `~/.claude/local/days/state/unresolved.jsonl`

## Ingestion
Run: `uv run ~/.claude/plugins/local/legion-plugins/plugins/claude-days/scripts/ingest.py --date YYYY-MM-DD`

## Subskills

### @days-browse
Browse and query day data — events, entities, context, predictions.

### @days-ingest
Run the ingestion pipeline for a specific date or date range.
