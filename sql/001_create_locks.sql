CREATE TABLE IF NOT EXISTS shared_locks (
    namespace TEXT NOT NULL,
    resource TEXT NOT NULL,
    token UUID NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (namespace, resource)
);

CREATE INDEX IF NOT EXISTS shared_locks_expiry_idx ON shared_locks (expires_at);
