import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config

from shared_lock.config import Settings
from shared_lock.database import create_database_engine, create_session_factory
from shared_lock.postgres_store import PostgresStore


def migrate(revision: str) -> None:
    root = Path(__file__).resolve().parent.parent
    command.upgrade(Config(str(root / "alembic.ini")), revision)


def cleanup(batch_size: int) -> int:
    settings = Settings.from_env()
    engine = create_database_engine(settings)
    try:
        store = PostgresStore(create_session_factory(engine), settings.namespace)
        return store.cleanup_expired(batch_size)
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Shared Lock management commands")
    commands = parser.add_subparsers(dest="command", required=True)
    migration = commands.add_parser("migrate", help="Apply database migrations")
    migration.add_argument("revision", nargs="?", default="head")
    housekeeping = commands.add_parser("cleanup", help="Remove one batch of expired leases")
    housekeeping.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    if args.command == "migrate":
        migrate(args.revision)
    elif args.command == "cleanup":
        if not 1 <= args.batch_size <= 10000:
            parser.error("--batch-size must be between 1 and 10000")
        count = cleanup(args.batch_size)
        print(f"Removed {count} expired leases")
