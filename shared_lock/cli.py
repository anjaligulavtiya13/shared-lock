import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config


def migrate(revision: str) -> None:
    root = Path(__file__).resolve().parent.parent
    command.upgrade(Config(str(root / "alembic.ini")), revision)


def main() -> None:
    parser = argparse.ArgumentParser(description="Shared Lock management commands")
    commands = parser.add_subparsers(dest="command", required=True)
    migration = commands.add_parser("migrate", help="Apply database migrations")
    migration.add_argument("revision", nargs="?", default="head")
    args = parser.parse_args()
    if args.command == "migrate":
        migrate(args.revision)
