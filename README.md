# claude-days

Daily knowledge system for [Claude Code](https://docs.anthropic.com/en/docs/claude-code). Collects, normalizes, and connects everything that happens each day into a queryable SQLite database with full-text search, entity resolution, and a prediction loop.

## What it does

- **Collects** events from 4 sources: journal entries, git commits, Claude Code sessions, and messages
- **Enriches** each day with weather data (Open-Meteo) and lunar phase/zodiac (PyEphem)
- **Resolves entities** across sources — the same person mentioned in a journal entry, a git commit, and a message thread gets linked together
- **Searches** across all events via FTS5 full-text search
- **Predicts** — makes heuristic predictions based on yesterday's activity and reconciles them against outcomes

## Installation

### From legion-plugins marketplace

```bash
claude plugin install claude-days@legion-plugins
```

### Standalone

```bash
git clone https://github.com/LinuxIsCool/claude-days.git
claude plugin install ./claude-days
```

## Setup

1. Create the data directory:
```bash
mkdir -p ~/.claude/local/days/{raw,state}
```

2. Create a config file at `~/.claude/local/days/config.yml`:
```yaml
location:
  lat: 49.2827        # your latitude
  lon: -123.1207      # your longitude
  timezone: America/Vancouver

sources:
  journal:
    enabled: true
    path: ~/.claude/local/journal
  git:
    enabled: true
    repos:
      - ~/my-project
      - ~/another-repo
  sessions:
    enabled: true
    path: ~/.claude/local/logging/sessions
  messages:
    enabled: true
    db_path: ~/.claude/local/messages/messages.db
```

3. Seed entity aliases at `~/.claude/local/days/state/entity-aliases.yml`:
```yaml
persons:
  - canonical: "Jane Smith"
    aliases: ["jane", "jsmith", "J. Smith"]
    tier: 1
projects:
  - canonical: "my-project"
    aliases: ["myproj"]
suppressed:
  - "bot"
  - "noreply"
```

## Usage

### Commands

- `/today` — show today's summary (runs ingestion if needed)
- `/day YYYY-MM-DD` — show any past day's summary

### Manual ingestion

```bash
# Ingest today
uv run scripts/ingest.py

# Ingest a specific date
uv run scripts/ingest.py --date 2026-03-13

# Make predictions based on yesterday
uv run scripts/predict.py --mode make

# Reconcile pending predictions
uv run scripts/predict.py --mode reconcile
```

### Direct queries

```bash
# Today's events
sqlite3 ~/.claude/local/days/days.db \
  "SELECT type, title FROM events WHERE day_date = date('now', 'localtime') ORDER BY t_occurred"

# Full-text search
sqlite3 ~/.claude/local/days/days.db \
  "SELECT e.day_date, e.title FROM events e JOIN events_fts f ON e.rowid = f.rowid WHERE events_fts MATCH 'search term'"

# Entity activity on a day
sqlite3 ~/.claude/local/days/days.db \
  "SELECT en.canonical_name, COUNT(*) FROM entities en JOIN event_entities ee ON en.id = ee.entity_id JOIN events e ON ee.event_id = e.id WHERE e.day_date = '2026-03-13' GROUP BY en.id ORDER BY 2 DESC"
```

## Architecture

```
scripts/
  days_common.py        # Shared utilities (DB, config, dedup)
  ingest.py             # Orchestrator — runs adapters, context, entity resolution
  predict.py            # Prediction loop (make + reconcile)
  entity_resolve.py     # Alias-based entity resolution
  adapter_journal.py    # Journal entries → events
  adapter_git.py        # Git commits → events
  adapter_sessions.py   # Claude Code sessions → events
  adapter_messages.py   # Message threads → events
  context_weather.py    # Open-Meteo weather enrichment
  context_moon.py       # Lunar phase + zodiac enrichment
data/
  schema.sql            # SQLite schema (6 tables, FTS5, triggers)
```

All scripts use [uv](https://docs.astral.sh/uv/) inline dependencies — no virtualenv or requirements.txt needed.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (for running scripts)
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (for plugin features)

## License

MIT
