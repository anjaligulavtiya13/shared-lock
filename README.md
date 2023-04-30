# Shared Lock

A FastAPI service for coordinating temporary holds on booking resources across
multiple API instances. Resources use application-defined keys such as
`show:42:seat:A1` or `room:12:2023-04-21`.

SQLAlchemy 2 models the PostgreSQL leases and manages per-operation sessions.
Alembic owns schema changes, and Redis supplies expiring reservations and fast
status lookups.

## Development

Run the service and its databases together:

```sh
docker compose up --build
```

The API is available at <http://localhost:8000>, with interactive documentation
at <http://localhost:8000/docs>. The migration job applies the database schema
before the API starts.

To run Python locally with the databases in containers:

```sh
docker compose up -d redis postgres
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn shared_lock.main:app --reload
```

For an existing PostgreSQL installation, set `DATABASE_URL` and apply migrations:

```sh
alembic upgrade head
```

## Configuration

Set environment variables before starting Python. `.env.example` lists the local
defaults; Docker Compose also reads a root `.env` file for its substitutions.

| Variable | Default | Purpose |
| --- | --- | --- |
| `REDIS_URL` | `redis://localhost:6379/0` | Shared Redis server |
| `DATABASE_URL` | `postgresql://locks:locks@localhost:5432/locks` | Shared PostgreSQL database |
| `LOCK_NAMESPACE` | `booking` | Isolate resources belonging to different applications |
| `LOCK_TTL_SECONDS` | `30` | Default lease duration |
| `POSTGRES_POOL_SIZE` | `5` | Maximum database connections per API worker |
| `REDIS_TIMEOUT_SECONDS` | `2` | Redis connect and command timeout |
| `POSTGRES_CONNECT_TIMEOUT_SECONDS` | `3` | PostgreSQL connection timeout |
| `POSTGRES_POOL_TIMEOUT_SECONDS` | `3` | Wait limit for a pooled connection |
| `POSTGRES_STATEMENT_TIMEOUT_MS` | `3000` | Database statement timeout |

For example, `export LOCK_TTL_SECONDS=120` changes the default hold to two minutes.

## Migrations

`python -m shared_lock migrate` is equivalent to `alembic upgrade head`.
Generate a new revision after changing the SQLAlchemy entities:

```sh
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Review generated migrations before applying them. For an existing database created
with the earlier SQL initializer, confirm it matches revision `0001`, then run
`alembic stamp 0001` once to adopt it without recreating the table.
For a database in Compose, use `docker compose run --rm migrate alembic stamp 0001`
for that adoption step. The initial migration's downgrade removes the lease table.

To remove one batch of expired rows from the configured namespace:

```sh
python -m shared_lock cleanup --batch-size 1000
```

Cleanup skips rows involved in another transaction and never deletes Redis keys.
It is optional: acquisition can reuse expired rows without running cleanup.

## Booking example

With the API running, try a hold that is released when its context exits:

```sh
python -m examples.booking show:42:seat:A1 --ttl 30 --work-seconds 2
```

The example client uses the standard library and exposes `acquire`, `lookup`,
`release`, and `hold`. Replace the example's pause with your booking transaction.
If the operation raises an exception, cleanup is attempted without masking that
exception. The context never renews a lease automatically.

## Redis leases

Redis reserves each resource with `SET NX EX`, so acquisition and TTL assignment
happen together. Each lease has a unique token. A Lua script compares that token
before deleting a key, preventing an old holder from releasing a newer lease.

## PostgreSQL leases

Run `alembic upgrade head` before starting the service. The primary key
allows one lease per resource within a namespace. Acquisition uses a conditional
upsert, replacing an existing holder only when its `expires_at` is past the
database's current time. Expired rows can be reused without a cleanup worker.

## HTTP API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/locks` | Acquire a lease; returns resource, token, and expiry |
| GET | `/locks/{resource}` | Check Redis first, then PostgreSQL on a miss or Redis error |
| DELETE | `/locks/{resource}` | Release a lease using its ownership token |
| GET | `/health` | Process liveness |
| GET | `/ready` | Redis and PostgreSQL readiness; returns `503` if either is unavailable |

Acquire a seat for 60 seconds:

```sh
curl -X POST http://localhost:8000/locks \
  -H 'Content-Type: application/json' \
  -d '{"resource":"show:42:seat:A1","ttl_seconds":60}'
```

Omit `ttl_seconds` to use the application's default. Per-request durations range
from 1 to 86400 seconds. Keep the returned token to release the hold early:

```sh
curl http://localhost:8000/locks/show:42:seat:A1

curl -X DELETE http://localhost:8000/locks/show:42:seat:A1 \
  -H 'Content-Type: application/json' \
  -d '{"token":"<token from acquisition>"}'
```

Acquisition returns `201`, contention returns `409`, and release returns `204`.
A missing lease or mismatched release token returns `409`. Storage failures return
`503`; a lookup can still succeed through PostgreSQL when Redis is unavailable.
Lookups return `locked`, `expires_at`, and `source`, without exposing the token.
Responses use `Cache-Control: no-store`. Each response includes `X-Request-ID`;
supply a UUID in that request header to correlate a request with storage error
logs. SQL statement parameters are hidden from database error messages.

## Coordination

Every acquisition first reserves a Redis key, then attempts the PostgreSQL
conditional upsert. Both must succeed before returning a token. If PostgreSQL
rejects the lease or fails, the service tries to remove its Redis reservation.
PostgreSQL arbitrates ownership even when Redis loses a key or restarts.

Lookups return immediately on a Redis hit. A miss, expired key, or Redis error
falls back to PostgreSQL's `expires_at` check. Redis TTL starts slightly before
the PostgreSQL lease, so a lookup can fall back during that small expiry gap.

Release deletes only the matching PostgreSQL token, removes only the matching
Redis token, and commits the database transaction. Redis errors roll back the
database deletion, allowing a retry. Expired rows are available for acquisition;
the cleanup command can remove rows for resources that are never reused.

API workers keep no local ownership state. All instances coordinating the same
resources must share the Redis server, database, and namespace. For example:

```sh
uvicorn shared_lock.main:app --host 0.0.0.0 --workers 4
```

Lock status is advisory: another caller can acquire a resource immediately after
an unlocked lookup. A crash or uncertain storage write can leave a temporary
reservation until expiry. Acquisition and release require both stores to be
reachable. Keep ownership tokens private, and use a transaction or uniqueness
constraint when finalizing an actual booking: expiry does not stop a paused
holder from resuming work.

Use `/ready` for traffic routing and `/health` for process liveness. Each API
worker has its own bounded connection pool, so budget database connections across
all workers and replicas. Apply migrations once per deployment before starting
those replicas, as the Compose migration job does.

See [coordination details](docs/coordination.md) for acquisition, release, and
failure behavior.

The lease primitives follow Redis's [token-based locking pattern](https://redis.io/docs/latest/develop/use/patterns/distributed-locks/)
and PostgreSQL's [conditional upsert semantics](https://www.postgresql.org/docs/15/sql-insert.html).
