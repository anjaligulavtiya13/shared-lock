import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from redis import Redis
from redis.exceptions import RedisError

from shared_lock.config import Settings
from shared_lock.models import AcquireRequest, Lease, LockStatus, ReleaseRequest
from shared_lock.postgres_store import PostgresStore
from shared_lock.redis_store import RedisStore
from shared_lock.service import LockBusy, LockNotOwned, LockService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    redis = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    pool = ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=settings.postgres_pool_size,
        timeout=3,
        open=False,
        kwargs={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
    )
    try:
        pool.open(wait=True, timeout=5)
        redis.ping()
        with pool.connection() as connection:
            connection.execute("SELECT resource FROM shared_locks LIMIT 0")
        app.state.locks = LockService(
            RedisStore(redis, settings.namespace),
            PostgresStore(pool, settings.namespace),
            settings.lock_ttl_seconds,
        )
        yield
    finally:
        pool.close()
        redis.close()


app = FastAPI(title="Shared Lock", version="0.1.0", lifespan=lifespan)


async def storage_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Lock storage unavailable", exc_info=(type(exc), exc, exc.__traceback__))
    return JSONResponse(status_code=503, content={"detail": "Lock storage unavailable"})


app.add_exception_handler(RedisError, storage_unavailable)
app.add_exception_handler(psycopg.Error, storage_unavailable)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/locks", response_model=Lease, status_code=201)
def acquire_lock(body: AcquireRequest, request: Request) -> Lease:
    try:
        return request.app.state.locks.acquire(body.resource, body.ttl_seconds)
    except LockBusy:
        raise HTTPException(status_code=409, detail="Resource is already locked") from None


@app.get("/locks/{resource:path}", response_model=LockStatus)
def lookup_lock(
    request: Request, resource: str = Path(..., min_length=1, max_length=512)
) -> LockStatus:
    return request.app.state.locks.lookup(resource)


@app.delete("/locks/{resource:path}", status_code=204)
def release_lock(
    body: ReleaseRequest,
    request: Request,
    resource: str = Path(..., min_length=1, max_length=512),
) -> Response:
    try:
        request.app.state.locks.release(resource, str(body.token))
    except LockNotOwned:
        raise HTTPException(status_code=409, detail="No lock owned by this token") from None
    return Response(status_code=204)
