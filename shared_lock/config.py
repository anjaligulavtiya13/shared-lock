import math
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql://locks:locks@localhost:5432/locks"
    namespace: str = "booking"
    lock_ttl_seconds: int = 30
    postgres_pool_size: int = 5
    redis_timeout_seconds: float = 2
    postgres_connect_timeout_seconds: int = 3
    postgres_pool_timeout_seconds: float = 3
    postgres_statement_timeout_ms: int = 3000

    def __post_init__(self) -> None:
        if not self.namespace.strip():
            raise ValueError("LOCK_NAMESPACE must not be empty")
        if not 1 <= self.lock_ttl_seconds <= 86400:
            raise ValueError("LOCK_TTL_SECONDS must be between 1 and 86400")
        positive_settings = {
            "POSTGRES_POOL_SIZE": self.postgres_pool_size,
            "REDIS_TIMEOUT_SECONDS": self.redis_timeout_seconds,
            "POSTGRES_CONNECT_TIMEOUT_SECONDS": self.postgres_connect_timeout_seconds,
            "POSTGRES_POOL_TIMEOUT_SECONDS": self.postgres_pool_timeout_seconds,
            "POSTGRES_STATEMENT_TIMEOUT_MS": self.postgres_statement_timeout_ms,
        }
        for name, value in positive_settings.items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            redis_url=os.getenv("REDIS_URL", cls.redis_url),
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            namespace=os.getenv("LOCK_NAMESPACE", cls.namespace),
            lock_ttl_seconds=int(os.getenv("LOCK_TTL_SECONDS", "30")),
            postgres_pool_size=int(os.getenv("POSTGRES_POOL_SIZE", "5")),
            redis_timeout_seconds=float(os.getenv("REDIS_TIMEOUT_SECONDS", "2")),
            postgres_connect_timeout_seconds=int(
                os.getenv("POSTGRES_CONNECT_TIMEOUT_SECONDS", "3")
            ),
            postgres_pool_timeout_seconds=float(
                os.getenv("POSTGRES_POOL_TIMEOUT_SECONDS", "3")
            ),
            postgres_statement_timeout_ms=int(
                os.getenv("POSTGRES_STATEMENT_TIMEOUT_MS", "3000")
            ),
        )
