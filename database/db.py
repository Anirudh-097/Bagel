"""SQLite connection helpers for Bagel."""

from pathlib import Path
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "bagel.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
IN_MEMORY_DB = ":memory:"

_BUDGETS_PERCENTAGE_MIGRATION = """
PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;
ALTER TABLE budgets RENAME TO budgets_legacy;
CREATE TABLE budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL CHECK (
        month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
        AND substr(month, 6, 2) BETWEEN '01' AND '12'
    ),
    category_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
    amount_paise INTEGER CHECK (amount_paise IS NULL OR amount_paise > 0),
    percentage_bps INTEGER CHECK (
        percentage_bps IS NULL
        OR (percentage_bps BETWEEN 1 AND 10000)
    ),
    kind TEXT NOT NULL DEFAULT 'spending'
        CHECK (kind IN ('spending', 'savings')),
    include_descendants INTEGER NOT NULL DEFAULT 0
        CHECK (include_descendants IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (kind <> 'spending' OR category_id IS NOT NULL),
    CHECK (
        kind <> 'savings'
        OR (category_id IS NULL AND include_descendants = 0)
    ),
    CHECK (
        (amount_paise IS NOT NULL AND percentage_bps IS NULL)
        OR (amount_paise IS NULL AND percentage_bps IS NOT NULL)
    )
);
INSERT INTO budgets (
    id,
    month,
    category_id,
    amount_paise,
    percentage_bps,
    kind,
    include_descendants,
    created_at
)
SELECT
    id,
    month,
    category_id,
    amount_paise,
    NULL,
    kind,
    include_descendants,
    created_at
FROM budgets_legacy;
DROP TABLE budgets_legacy;
COMMIT;
PRAGMA foreign_keys = ON;
"""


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


def _migrate_budgets_percentage_support(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(budgets)").fetchall()
    }
    if not columns or "percentage_bps" in columns:
        return
    connection.executescript(_BUDGETS_PERCENTAGE_MIGRATION)


def initialize_database(connection: sqlite3.Connection) -> None:
    """Create the Bagel schema and safely migrate older budget tables."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    connection.executescript(schema)
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(budgets)").fetchall()
    }
    if columns and "percentage_bps" not in columns:
        _migrate_budgets_percentage_support(connection)
        connection.executescript(schema)
