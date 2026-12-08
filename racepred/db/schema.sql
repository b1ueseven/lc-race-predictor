-- Results database schema.
--
-- Written for SQLite (used locally and in tests). It keeps to types and
-- constraints that map directly onto Postgres/Supabase, so the same tables
-- can move there when the web app is built.
--
-- Every row carries source_id so data from one provider can be audited or
-- deleted on its own if a licence changes.

CREATE TABLE IF NOT EXISTS data_source (
    source_id      TEXT PRIMARY KEY,           -- e.g. 'nrcd', 'team_upload'
    name           TEXT NOT NULL,
    licence        TEXT NOT NULL,              -- e.g. 'CC BY 4.0'
    commercial_use TEXT NOT NULL
        CHECK (commercial_use IN ('allowed', 'not_allowed', 'unconfirmed')),
    url            TEXT,
    notes          TEXT,
    loaded_at      TEXT                        -- ISO timestamp of last load
);

CREATE TABLE IF NOT EXISTS team (
    team_id        INTEGER PRIMARY KEY,
    source_id      TEXT NOT NULL REFERENCES data_source(source_id),
    source_team_id TEXT NOT NULL,
    name           TEXT NOT NULL,
    level          TEXT CHECK (level IN ('high_school', 'college', 'club', 'open')),
    city           TEXT,
    state          TEXT,
    UNIQUE (source_id, source_team_id)
);

-- No names or other direct identifiers are stored for public-data athletes.
CREATE TABLE IF NOT EXISTS athlete (
    athlete_id        INTEGER PRIMARY KEY,
    source_id         TEXT NOT NULL REFERENCES data_source(source_id),
    source_athlete_id TEXT NOT NULL,
    sex               TEXT CHECK (sex IN ('M', 'F', 'X')),
    birth_year        INTEGER,
    UNIQUE (source_id, source_athlete_id)
);

CREATE TABLE IF NOT EXISTS meet (
    meet_id        INTEGER PRIMARY KEY,
    source_id      TEXT NOT NULL REFERENCES data_source(source_id),
    source_meet_id TEXT NOT NULL,
    name           TEXT,
    start_date     TEXT NOT NULL,              -- ISO date
    end_date       TEXT,
    venue_type     TEXT NOT NULL
        CHECK (venue_type IN ('outdoor', 'indoor', 'xc', 'road')),
    city           TEXT,
    state          TEXT,
    altitude_m     REAL,
    UNIQUE (source_id, source_meet_id)
);

CREATE TABLE IF NOT EXISTS event (
    event_code  TEXT PRIMARY KEY,              -- e.g. '400m', 'mile', 'xc:8000m'
    name        TEXT NOT NULL,
    discipline  TEXT NOT NULL
        CHECK (discipline IN ('sprint', 'hurdles', 'middle', 'distance',
                              'steeple', 'relay', 'jump', 'throw', 'xc', 'road')),
    distance_m  REAL,                          -- NULL for field events
    unit        TEXT NOT NULL CHECK (unit IN ('s', 'm'))
);

CREATE TABLE IF NOT EXISTS result (
    result_id        INTEGER PRIMARY KEY,
    source_id        TEXT NOT NULL REFERENCES data_source(source_id),
    source_result_id TEXT NOT NULL,
    athlete_id       INTEGER REFERENCES athlete(athlete_id),  -- NULL for a relay team row
    team_id          INTEGER REFERENCES team(team_id),
    meet_id          INTEGER NOT NULL REFERENCES meet(meet_id),
    event_code       TEXT NOT NULL REFERENCES event(event_code),
    event_date       TEXT NOT NULL,            -- ISO date the race was run
    round            TEXT,                     -- prelims, finals, section name
    mark             REAL,                     -- seconds or metres; NULL if no valid mark
    raw_mark         TEXT,                     -- as published
    status           TEXT NOT NULL DEFAULT 'ok'
        CHECK (status IN ('ok', 'dnf', 'dns', 'dq', 'nm', 'invalid')),
    wind_mps         REAL,
    timing           TEXT NOT NULL DEFAULT 'unknown'
        CHECK (timing IN ('fat', 'hand', 'unknown')),
    relay_leg        INTEGER CHECK (relay_leg BETWEEN 1 AND 4), -- set on a relay split row
    relay_result_id  INTEGER REFERENCES result(result_id),     -- the team row a split belongs to
    grade            TEXT,
    UNIQUE (source_id, source_result_id)
);

CREATE INDEX IF NOT EXISTS result_athlete_event_date
    ON result (athlete_id, event_code, event_date);
CREATE INDEX IF NOT EXISTS result_event_date ON result (event_code, event_date);
CREATE INDEX IF NOT EXISTS result_meet ON result (meet_id);
CREATE INDEX IF NOT EXISTS result_relay ON result (relay_result_id);
