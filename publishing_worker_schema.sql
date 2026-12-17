CREATE TABLE IF NOT EXISTS github_connections (
    firebase_uid TEXT PRIMARY KEY,
    github_login TEXT NOT NULL,
    encrypted_access_token TEXT NOT NULL,
    access_token_iv TEXT NOT NULL,
    encrypted_refresh_token TEXT,
    refresh_token_iv TEXT,
    access_token_expires_at INTEGER,
    refresh_token_expires_at INTEGER,
    granted_scope TEXT,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS github_oauth_states (
    state_hash TEXT PRIMARY KEY,
    firebase_uid TEXT NOT NULL,
    code_verifier TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_github_oauth_states_expiry
ON github_oauth_states(expires_at);

CREATE TABLE IF NOT EXISTS github_published_sites (
    firebase_uid TEXT NOT NULL,
    repository_id INTEGER NOT NULL,
    repository_name TEXT NOT NULL,
    repository_url TEXT NOT NULL,
    live_url TEXT,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (firebase_uid, repository_name)
);
