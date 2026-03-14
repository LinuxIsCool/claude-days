---
name: days-browse
description: Browse and query day data — events by type, entity activity, weather, moon phase, predictions
---

# Days Browse

Query the days database for structured information about any date.

## How to Browse

1. Determine the target date (parse natural language: "today", "yesterday", "last tuesday", "March 10")
2. Run SQL queries against `~/.claude/local/days/days.db`
3. Format results in a readable way

## Query Patterns

**Day overview:**
```sql
SELECT date, day_of_week, season, lunar_phase_name, sun_sign, moon_sign,
       temp_high_c, temp_low_c, precipitation_mm, weather_code,
       sunrise, sunset, day_length_hours,
       event_count, entity_count, prediction_count
FROM days WHERE date = ?
```

**Events by source:**
```sql
SELECT source, type, count(*) as count FROM events WHERE day_date = ? GROUP BY source, type ORDER BY count DESC
```

**All events for a day:**
```sql
SELECT type, title, t_occurred, significance, author, description FROM events WHERE day_date = ? ORDER BY t_occurred
```

**Top events by significance:**
```sql
SELECT type, title, significance, description FROM events WHERE day_date = ? ORDER BY significance DESC LIMIT 10
```

**Entity activity for a day:**
```sql
SELECT en.canonical_name, en.type, en.relationship_tier, COUNT(*) as appearances
FROM entities en
JOIN event_entities ee ON en.id = ee.entity_id
JOIN events e ON ee.event_id = e.id
WHERE e.day_date = ?
GROUP BY en.id ORDER BY appearances DESC
```

**Entity timeline (across days):**
```sql
SELECT e.day_date, e.title, e.type FROM events e
JOIN event_entities ee ON e.id = ee.event_id
JOIN entities en ON ee.entity_id = en.id
WHERE en.canonical_name = ?
ORDER BY e.day_date DESC, e.t_occurred DESC
```

**Predictions for a day (made on or resolving on):**
```sql
SELECT text, domain, confidence, status, accuracy_score, made_on, resolution_date
FROM predictions WHERE made_on = ? OR resolution_date = ?
ORDER BY made_on
```

**Prediction accuracy over time:**
```sql
SELECT made_on, count(*) as total,
       sum(CASE WHEN status = 'CORRECT' THEN 1 ELSE 0 END) as correct,
       avg(accuracy_score) as avg_accuracy
FROM predictions WHERE status != 'PENDING'
GROUP BY made_on ORDER BY made_on DESC
```

**Date range event summary:**
```sql
SELECT day_date, event_count, entity_count, prediction_count
FROM days WHERE date BETWEEN ? AND ?
ORDER BY date
```

**FTS search across all days:**
```sql
SELECT e.day_date, e.type, e.title, snippet(events_fts, 0, '>>>', '<<<', '...', 32) as match
FROM events e
JOIN events_fts f ON e.rowid = f.rowid
WHERE events_fts MATCH ?
ORDER BY e.day_date DESC
```

## Output Format

Present results as:
- **Day header**: Date, day of week, season, weather summary, moon phase
- **Events by source**: Grouped by source (journal, git, sessions, messages) with counts
- **Top events**: Highest significance events
- **Active entities**: People and projects mentioned
- **Predictions**: Any predictions made for or resolved on this day
