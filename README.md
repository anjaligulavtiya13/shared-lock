# Shared Lock

A FastAPI service for coordinating temporary holds on booking resources across
multiple API instances. Resources use application-defined keys such as
`show:42:seat:A1` or `room:12:2023-04-21`.

## Development

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
uvicorn shared_lock.main:app --reload
```

Interactive API documentation is available at <http://localhost:8000/docs>.

## Redis leases

Redis reserves each resource with `SET NX EX`, so acquisition and TTL assignment
happen together. Each lease has a unique token. A Lua script compares that token
before deleting a key, preventing an old holder from releasing a newer lease.

## PostgreSQL leases

Apply `sql/001_create_locks.sql` once before starting the service. The primary key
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
