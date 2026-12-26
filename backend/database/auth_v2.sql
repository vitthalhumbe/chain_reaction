BEGIN IMMEDIATE;
ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0 CHECK(email_verified IN (0,1));
CREATE TABLE auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK(purpose IN ('verify','reset')),
    expires_at INTEGER NOT NULL,
    UNIQUE(user_id, purpose)
) STRICT;
CREATE INDEX auth_expiry ON auth_tokens(expires_at);
CREATE INDEX session_user ON sessions(user_id);
PRAGMA user_version=2;
COMMIT;
