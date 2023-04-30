import logging
from uuid import uuid4

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from shared_lock.models import Lease, LockStatus
from shared_lock.postgres_store import PostgresStore
from shared_lock.redis_store import RedisStore

logger = logging.getLogger(__name__)


class LockBusy(Exception):
    pass


class LockNotOwned(Exception):
    pass


class LockService:
    def __init__(self, redis: RedisStore, postgres: PostgresStore, default_ttl: int):
        self.redis = redis
        self.postgres = postgres
        self.default_ttl = default_ttl

    def readiness(self) -> dict[str, bool]:
        checks = {}
        for name, store in (("redis", self.redis), ("postgres", self.postgres)):
            try:
                checks[name] = store.ping()
            except (RedisError, SQLAlchemyError):
                logger.warning("Dependency unavailable: %s", name, exc_info=True)
                checks[name] = False
        return checks

    def acquire(self, resource: str, ttl_seconds: int | None = None) -> Lease:
        ttl = self.default_ttl if ttl_seconds is None else ttl_seconds
        token = str(uuid4())
        if not self.redis.reserve(resource, token, ttl):
            raise LockBusy

        try:
            expires_at = self.postgres.acquire(resource, token, ttl)
        except Exception:
            # Drop only our reservation after a failed/uncertain database write.
            # Any committed PostgreSQL lease still guards against duplicates.
            self._discard_reservation(resource, token)
            raise

        if expires_at is None:
            self._discard_reservation(resource, token)
            raise LockBusy

        return Lease(resource=resource, token=token, expires_at=expires_at)

    def lookup(self, resource: str) -> LockStatus:
        try:
            expires_at = self.redis.lookup(resource)
        except RedisError:
            logger.warning("Redis lookup failed; checking PostgreSQL", exc_info=True)
            expires_at = None

        if expires_at is not None:
            return LockStatus(
                resource=resource, locked=True, expires_at=expires_at, source="redis"
            )

        expires_at = self.postgres.lookup(resource)
        return LockStatus(
            resource=resource,
            locked=expires_at is not None,
            expires_at=expires_at,
            source="postgres" if expires_at is not None else None,
        )

    def release(self, resource: str, token: str) -> None:
        # Keep the row locked until Redis cleanup finishes. If Redis fails, the
        # database deletion rolls back and the caller can retry with its token.
        with self.postgres.sessions.begin() as session:
            if not self.postgres.delete(session, resource, token):
                raise LockNotOwned
            self.redis.release(resource, token)

    def _discard_reservation(self, resource: str, token: str) -> None:
        try:
            self.redis.release(resource, token)
        except RedisError:
            logger.warning(
                "Reservation cleanup failed; Redis TTL will clear it", exc_info=True
            )
