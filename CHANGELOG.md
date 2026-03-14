# Changelog

## 0.1.0 — 2026-03-14

Phase 1: "The Day Exists"

### Added
- SQLite database with 6 tables: days, events, events_fts (FTS5), entities, event_entities, predictions
- 4 source adapters: journal entries, git commits, Claude Code sessions, messages
- Weather context from Open-Meteo API (archive + forecast endpoints)
- Lunar phase and zodiac context from PyEphem
- Entity resolution with configurable alias file (YAML)
- Full-text search via FTS5 with auto-sync triggers
- Heuristic prediction loop (make + reconcile)
- Event deduplication via UNIQUE(source, source_id)
- `/today` and `/day` slash commands
- Collector agent for batch ingestion
- Session-end hook for raw data capture
- Ingestion idempotency (re-runs produce 0 new events)
- Prediction idempotency (skip if predictions already exist for target date)

### Fixed (code review)
- `store_events` insertion counter using cumulative `total_changes` delta
- Event type mismatch between adapters and prediction scoring
- Short git hash collision risk (now uses full SHA)
- Tool names polluting entity graph from session adapter
- Missing `day_length_hours` computation in weather context
- Missing `ensure_day` for prediction `made_on` date
- `sqlite3.Row` `.get()` crash in prediction script
- Repo name extraction from `source_id` format
