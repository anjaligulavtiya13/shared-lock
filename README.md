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
