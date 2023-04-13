from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from shared_lock.entities import ResourceLock


class PostgresStore:
    def __init__(self, sessions: sessionmaker[Session], namespace: str):
        self.sessions = sessions
        self.namespace = namespace

    def ping(self) -> bool:
        with self.sessions() as session:
            session.execute(select(ResourceLock.resource).limit(0))
        return True

    def acquire(self, resource: str, token: str, ttl_seconds: int) -> datetime | None:
        duration = timedelta(seconds=ttl_seconds)
        statement = insert(ResourceLock).values(
            namespace=self.namespace,
            resource=resource,
            token=UUID(token),
            expires_at=func.clock_timestamp() + duration,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[ResourceLock.namespace, ResourceLock.resource],
            set_={
                "token": statement.excluded.token,
                "expires_at": func.clock_timestamp() + duration,
            },
            where=ResourceLock.expires_at <= func.clock_timestamp(),
        ).returning(ResourceLock.expires_at)
        with self.sessions.begin() as session:
            expires_at = session.execute(statement).scalar_one_or_none()
        return expires_at

    def lookup(self, resource: str) -> datetime | None:
        statement = select(ResourceLock.expires_at).where(
            ResourceLock.namespace == self.namespace,
            ResourceLock.resource == resource,
            ResourceLock.expires_at > func.clock_timestamp(),
        )
        with self.sessions() as session:
            return session.execute(statement).scalar_one_or_none()

    def delete(self, session: Session, resource: str, token: str) -> bool:
        statement = (
            delete(ResourceLock)
            .where(
                ResourceLock.namespace == self.namespace,
                ResourceLock.resource == resource,
                ResourceLock.token == UUID(token),
            )
            .returning(ResourceLock.resource)
        )
        return session.execute(statement).scalar_one_or_none() is not None
