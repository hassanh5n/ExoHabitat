PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS worlds_cache (
    world_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    source_type TEXT NOT NULL,
    raw_nasa_json TEXT,
    compiled_config_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

-- Cache partial and empty searches without inserting dummy WorldConfigs.
CREATE TABLE IF NOT EXISTS tap_searches (
    query TEXT PRIMARY KEY,
    rows_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mission_sessions (
    session_id TEXT PRIMARY KEY,
    world_id TEXT NOT NULL,
    altitude_mode TEXT NOT NULL DEFAULT 'SURFACE',
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES mission_sessions(session_id),
    user_input TEXT NOT NULL,
    tool_calls_json TEXT NOT NULL,
    outcome_json TEXT NOT NULL,
    latency_ms INTEGER NOT NULL CHECK (latency_ms >= 0),
    llm_mode TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS logs_by_session ON action_logs(session_id, id);

-- Cache only validated tool arguments. Every replay runs the engines again.
CREATE TABLE IF NOT EXISTS agent_plans (
    cache_key TEXT PRIMARY KEY,
    plan_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
