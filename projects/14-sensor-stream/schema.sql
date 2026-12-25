CREATE TABLE IF NOT EXISTS checkpoint (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    last_offset INTEGER NOT NULL,
    max_event_second INTEGER NOT NULL
);
INSERT OR IGNORE INTO checkpoint VALUES (1, -1, -1);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    pump_id TEXT NOT NULL,
    event_second INTEGER NOT NULL,
    vibration_milli INTEGER NOT NULL,
    temperature_milli INTEGER NOT NULL,
    pressure_milli INTEGER NOT NULL,
    visible_second INTEGER NOT NULL,
    corrected_closed_hour INTEGER NOT NULL CHECK (corrected_closed_hour IN (0, 1)),
    UNIQUE(pump_id, event_second)
);

CREATE TABLE IF NOT EXISTS exceptions (
    source_offset INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES events(event_id),
    reason TEXT NOT NULL CHECK (reason IN ('redelivery', 'id_conflict')),
    rejected_vibration_milli INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hourly (
    pump_id TEXT NOT NULL,
    hour_index INTEGER NOT NULL,
    n INTEGER NOT NULL,
    n_corrected INTEGER NOT NULL,
    vibration_sum INTEGER NOT NULL,
    temperature_sum INTEGER NOT NULL,
    pressure_sum INTEGER NOT NULL,
    PRIMARY KEY(pump_id, hour_index)
);
