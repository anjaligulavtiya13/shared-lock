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
