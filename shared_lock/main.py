import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from shared_lock.config import Settings
from shared_lock.database import create_database_engine, create_session_factory
from shared_lock.entities import ResourceLock
from shared_lock.middleware import NoStoreMiddleware, RequestIdMiddleware
from shared_lock.models import (
    AcquireRequest,
    ErrorResponse,
    Lease,
    LockStatus,
    ReadinessStatus,
    ReleaseRequest,
)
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
        socket_connect_timeout=settings.redis_timeout_seconds,
        socket_timeout=settings.redis_timeout_seconds,
    )
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    try:
        redis.ping()
        with engine.connect() as connection:
            connection.execute(select(ResourceLock.resource).limit(0))
        app.state.locks = LockService(
            RedisStore(redis, settings.namespace),
            PostgresStore(sessions, settings.namespace),
            settings.lock_ttl_seconds,
        )
        yield
    finally:
        engine.dispose()
        redis.close()


app = FastAPI(title="Shared Lock", version="0.1.0", lifespan=lifespan)
app.add_middleware(NoStoreMiddleware)
app.add_middleware(RequestIdMiddleware)


async def storage_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Lock storage unavailable (request_id=%s)",
        getattr(request.state, "request_id", "unknown"),
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(status_code=503, content={"detail": "Lock storage unavailable"})


app.add_exception_handler(RedisError, storage_unavailable)
app.add_exception_handler(SQLAlchemyError, storage_unavailable)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get(
    "/ready", response_model=ReadinessStatus, responses={503: {"model": ReadinessStatus}}
)
def readiness(request: Request) -> JSONResponse:
    checks = request.app.state.locks.readiness()
    ready = all(checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"ready": ready, "dependencies": checks},
    )


@app.post(
    "/locks",
    response_model=Lease,
    status_code=201,
    responses={
        409: {"model": ErrorResponse, "description": "Resource is already locked"},
        503: {"model": ErrorResponse, "description": "Lock storage is unavailable"},
    },
)
def acquire_lock(body: AcquireRequest, request: Request) -> Lease:
    """Acquire an expiring lease and return its private ownership token."""
    try:
        return request.app.state.locks.acquire(body.resource, body.ttl_seconds)
    except LockBusy:
        raise HTTPException(status_code=409, detail="Resource is already locked") from None


@app.get(
    "/locks/{resource:path}",
    response_model=LockStatus,
    responses={503: {"model": ErrorResponse}},
)
def lookup_lock(
    request: Request, resource: str = Path(..., min_length=1, max_length=512)
) -> LockStatus:
    """Read Redis first, falling back to PostgreSQL without exposing ownership."""
    return request.app.state.locks.lookup(resource)


@app.delete(
    "/locks/{resource:path}",
    status_code=204,
    responses={
        409: {"model": ErrorResponse, "description": "Lease is absent or token does not match"},
        503: {"model": ErrorResponse, "description": "Lock storage is unavailable"},
    },
)
def release_lock(
    body: ReleaseRequest,
    request: Request,
    resource: str = Path(..., min_length=1, max_length=512),
) -> Response:
    """Release only the lease owned by the supplied token."""
    try:
        request.app.state.locks.release(resource, str(body.token))
    except LockNotOwned:
        raise HTTPException(status_code=409, detail="No lock owned by this token") from None
    return Response(status_code=204)
