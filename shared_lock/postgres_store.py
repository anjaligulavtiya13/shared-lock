from datetime import datetime

from psycopg import Connection
from psycopg_pool import ConnectionPool


class PostgresStore:
    def __init__(self, pool: ConnectionPool, namespace: str):
        self.pool = pool
        self.namespace = namespace

    def acquire(self, resource: str, token: str, ttl_seconds: int) -> datetime | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO shared_locks (namespace, resource, token, expires_at)
                VALUES (%s, %s, %s, clock_timestamp() + %s * INTERVAL '1 second')
                ON CONFLICT (namespace, resource) DO UPDATE
                SET token = EXCLUDED.token,
                    expires_at = clock_timestamp() + %s * INTERVAL '1 second'
                WHERE shared_locks.expires_at <= clock_timestamp()
                RETURNING expires_at
                """,
                (self.namespace, resource, token, ttl_seconds, ttl_seconds),
            ).fetchone()
        return row[0] if row else None

    def lookup(self, resource: str) -> datetime | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                """
                SELECT expires_at FROM shared_locks
                WHERE namespace = %s AND resource = %s
                    AND expires_at > clock_timestamp()
                """,
                (self.namespace, resource),
            ).fetchone()
        return row[0] if row else None

    def delete(self, connection: Connection, resource: str, token: str) -> bool:
        row = connection.execute(
            """
            DELETE FROM shared_locks
            WHERE namespace = %s AND resource = %s AND token = %s
            RETURNING resource
            """,
            (self.namespace, resource, token),
        ).fetchone()
        return row is not None
