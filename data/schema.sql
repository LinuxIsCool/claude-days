-- claude-days Phase 1 schema
-- Tables: days, events, events_fts, entities, event_entities, predictions

CREATE TABLE IF NOT EXISTS days (
    date TEXT PRIMARY KEY,           -- YYYY-MM-DD
    day_of_week TEXT NOT NULL,       -- Monday, Tuesday, etc.
    day_of_year INTEGER NOT NULL,
    week_number INTEGER NOT NULL,
    season TEXT NOT NULL,            -- Spring, Summer, Autumn, Winter
    lunar_phase REAL,               -- 0.0 (new) to 1.0 (full)
    lunar_phase_name TEXT,          -- New Moon, Waxing Crescent, etc.
    sunrise TEXT,                   -- HH:MM local time
    sunset TEXT,                    -- HH:MM local time
    day_length_hours REAL,
    temp_high_c REAL,
    temp_low_c REAL,
    precipitation_mm REAL,
    weather_code INTEGER,
    uv_index_max REAL,
    sun_sign TEXT,
    moon_sign TEXT,
    event_count INTEGER DEFAULT 0,
    entity_count INTEGER DEFAULT 0,
    prediction_count INTEGER DEFAULT 0,
    prediction_accuracy REAL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,             -- UUID
    day_date TEXT NOT NULL REFERENCES days(date),
    title TEXT NOT NULL,
    type TEXT NOT NULL,              -- journal, git_commit, session, message, etc.
    source TEXT NOT NULL,            -- adapter name
    source_id TEXT NOT NULL,         -- dedup key within source
    t_occurred TEXT,                 -- ISO8601 timestamp of occurrence
    t_created TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    duration_seconds INTEGER,
    description TEXT,
    summary TEXT,
    content TEXT,
    tags TEXT DEFAULT '[]',          -- JSON array
    significance REAL DEFAULT 0.5,   -- 0.0 to 1.0
    author TEXT,
    adapter TEXT,
    UNIQUE(source, source_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
    title, description, summary, content,
    content='events',
    content_rowid='rowid'
);

-- FTS sync triggers
CREATE TRIGGER IF NOT EXISTS events_ai AFTER INSERT ON events BEGIN
    INSERT INTO events_fts(rowid, title, description, summary, content)
    VALUES (new.rowid, new.title, new.description, new.summary, new.content);
END;

CREATE TRIGGER IF NOT EXISTS events_au AFTER UPDATE ON events BEGIN
    INSERT INTO events_fts(events_fts, rowid, title, description, summary, content)
    VALUES ('delete', old.rowid, old.title, old.description, old.summary, old.content);
    INSERT INTO events_fts(rowid, title, description, summary, content)
    VALUES (new.rowid, new.title, new.description, new.summary, new.content);
END;

CREATE TRIGGER IF NOT EXISTS events_ad AFTER DELETE ON events BEGIN
    INSERT INTO events_fts(events_fts, rowid, title, description, summary, content)
    VALUES ('delete', old.rowid, old.title, old.description, old.summary, old.content);
END;

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,             -- UUID
    type TEXT NOT NULL,              -- PERSON, PROJECT, ORGANIZATION, UNKNOWN
    canonical_name TEXT NOT NULL UNIQUE,
    aliases TEXT DEFAULT '[]',       -- JSON array
    relationship_tier INTEGER,       -- 1 = primary, 2 = secondary, NULL = untiered
    first_seen TEXT,
    last_seen TEXT,
    day_count INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS event_entities (
    event_id TEXT NOT NULL REFERENCES events(id),
    entity_id TEXT NOT NULL REFERENCES entities(id),
    role TEXT,                       -- author, mention, participant, etc.
    PRIMARY KEY (event_id, entity_id)
);

CREATE TABLE IF NOT EXISTS predictions (
    id TEXT PRIMARY KEY,             -- UUID
    text TEXT NOT NULL,
    domain TEXT,                     -- tech, personal, world, project, etc.
    entities TEXT DEFAULT '[]',      -- JSON array of entity names
    made_on TEXT NOT NULL REFERENCES days(date),
    resolution_date TEXT,            -- expected resolution YYYY-MM-DD
    confidence REAL,                 -- 0.0 to 1.0
    status TEXT NOT NULL DEFAULT 'PENDING',  -- PENDING, CORRECT, PARTIALLY_CORRECT, INCORRECT
    outcome TEXT,                    -- what actually happened
    accuracy_score REAL,             -- 0.0 to 1.0 post-resolution
    prediction_error REAL,           -- |confidence - accuracy_score|
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_events_day ON events(day_date);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);
CREATE INDEX IF NOT EXISTS idx_events_source ON events(source);
CREATE INDEX IF NOT EXISTS idx_events_occurred ON events(t_occurred);
CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(type);
CREATE INDEX IF NOT EXISTS idx_entities_name ON entities(canonical_name);
CREATE INDEX IF NOT EXISTS idx_predictions_status ON predictions(status);
CREATE INDEX IF NOT EXISTS idx_predictions_resolution ON predictions(resolution_date);
