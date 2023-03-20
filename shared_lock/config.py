import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql://locks:locks@localhost:5432/locks"
    namespace: str = "booking"
    lock_ttl_seconds: int = 30
    postgres_pool_size: int = 5

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            redis_url=os.getenv("REDIS_URL", cls.redis_url),
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            namespace=os.getenv("LOCK_NAMESPACE", cls.namespace),
            lock_ttl_seconds=int(os.getenv("LOCK_TTL_SECONDS", "30")),
            postgres_pool_size=int(os.getenv("POSTGRES_POOL_SIZE", "5")),
        )
        if not settings.namespace.strip():
            raise ValueError("LOCK_NAMESPACE must not be empty")
        if settings.lock_ttl_seconds <= 0 or settings.postgres_pool_size <= 0:
            raise ValueError("Lock TTL and PostgreSQL pool size must be positive")
        return settings
