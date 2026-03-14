---
name: days-ingest
description: Run the ingestion pipeline to collect events from all sources for a specific date
---

# Days Ingest

Run the full ingestion pipeline for one or more dates.

## Usage

Single date: `uv run ~/.claude/plugins/local/legion-plugins/plugins/claude-days/scripts/ingest.py --date 2026-03-13`

Date range (run for each date):
```bash
for d in 2026-03-{10..13}; do uv run ~/.claude/plugins/local/legion-plugins/plugins/claude-days/scripts/ingest.py --date $d; done
```

## What Ingestion Does
1. Creates the day row with calendar metadata (day of week, season, etc.)
2. Fetches weather data from Open-Meteo API
3. Computes lunar phase and zodiac positions
4. Runs all enabled source adapters (journal, git, sessions, messages)
5. Resolves entities against the alias file
6. Stores events with deduplication (safe to re-run)
7. Updates aggregate counts on the day row

## Adapters

Each adapter is a standalone Python script at `scripts/adapter_{name}.py` that:
- Accepts `--date YYYY-MM-DD`
- Outputs one JSON object per line to stdout (one per event)
- Errors go to stderr

Enabled adapters are configured in `~/.claude/local/days/config.yml` under `sources`.

## Re-running

Ingestion is idempotent — events are deduped by `(source, source_id)`. Re-running for the same date updates context (weather, moon) and picks up any new events without duplicating existing ones.
