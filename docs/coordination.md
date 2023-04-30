# Lease coordination

A resource is identified by `(namespace, resource)`. Applications choose stable
resource keys, and every replica uses the same namespace and backing stores.
The UUID token identifies one acquisition, including after an expired resource
has been acquired again.

## Acquisition

```mermaid
sequenceDiagram
    participant API
    participant Redis
    participant PostgreSQL
    API->>Redis: SET resource token NX EX ttl
    Redis-->>API: Reservation acquired
    API->>PostgreSQL: Insert or replace an expired lease
    PostgreSQL-->>API: Commit token and expires_at
    API-->>API: Return ownership token
```

The Redis reservation reduces contention. PostgreSQL's primary key and
conditional upsert decide whether ownership can be granted. There is no
read-then-write ownership check: the expiry predicate is part of the upsert.
SQLAlchemy emits the PostgreSQL statement and manages its transaction.

If a contender wins a Redis reservation while PostgreSQL still contains an
active lease, PostgreSQL rejects it. Cleanup removes only the contender's Redis
token. This also covers a Redis eviction or restart during an active hold.

The database computes `expires_at` from `clock_timestamp()`. Redis applies its
own relative TTL slightly earlier. A missing Redis key therefore does not prove
that the resource is available.

## Lookup

1. Redis reads the remaining TTL and server time in one Lua script.
2. A live key supplies the status immediately, without querying PostgreSQL.
3. A miss, expiry, or Redis error falls back to an unexpired PostgreSQL row.

Lookup responses never include ownership tokens. They describe a moment in time
and cannot reserve a resource. A pending Redis reservation can report a
temporary hold before the database write completes.

## Release

Release deletes the PostgreSQL row only when its namespace, resource, and token
match. The transaction stays open while Redis compares and deletes the same
token. A Redis error rolls back the PostgreSQL deletion; a missing Redis key
does not prevent release. Successful cleanup is followed by a database commit.

A late release cannot delete a new holder's row or Redis key because both
comparisons use the original token. A lost commit acknowledgement can leave
the caller uncertain about an operation's outcome; retry or expiry resolves
that uncertainty without granting concurrent database leases.

## Recovery and operations

| Situation | Behavior |
| --- | --- |
| Redis unavailable during acquisition | Return `503`; no new ownership is granted |
| Redis unavailable during lookup | Consult PostgreSQL |
| Redis unavailable during release | Roll back the database deletion and return `503` |
| PostgreSQL rejects acquisition | Drop the caller's Redis reservation and return `409` |
| PostgreSQL write fails or its outcome is uncertain | Attempt Redis cleanup; any committed database lease remains authoritative |
| Process exits after reserving Redis | Reservation disappears at its TTL |
| Process exits after database commit | PostgreSQL lease becomes reusable at `expires_at` |

The cleanup command locks one batch of expired rows with `SKIP LOCKED`, scopes
deletion to the configured namespace, and commits the batch together. It never
deletes live leases or Redis keys. Cleanup is housekeeping, independent of the
expiry checks used during acquisition and lookup.

Apply Alembic migrations in one deployment step before starting API replicas.
Keep sessions local to each operation; share only the SQLAlchemy session factory
and engine within a worker. Pool size applies per worker, so multiply it by the
worker and replica counts when sizing PostgreSQL connections.

An expired holder can still resume its own application work. Finalize bookings
with an appropriate database transaction or uniqueness constraint. A shared
lease coordinates callers but does not replace that booking constraint.
