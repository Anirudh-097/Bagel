"""SQLite connection helpers for Bagel."""

from pathlib import Path
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "bagel.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
IN_MEMORY_DB = ":memory:"


def get_connection(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Create a configured SQLite connection.

    Parent directories for file-backed databases are created automatically.
    """
    if str(db_path) == IN_MEMORY_DB:
        connection = sqlite3.connect(IN_MEMORY_DB)
    else:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(connection: sqlite3.Connection) -> None:
    """Create the Bagel schema on a fresh or existing database connection."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    connection.executescript(schema)
