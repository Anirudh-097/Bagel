"""SQLite repository helpers for analytics aggregations."""

import sqlite3


def sum_income_and_expenses_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
) -> tuple[int, int]:
    """Return income and expense totals within [date_from, date_to)."""
    row = connection.execute(
        """
        SELECT
            COALESCE(
                SUM(CASE WHEN type = 'income' THEN amount_paise ELSE 0 END),
                0
            ) AS income_paise,
            COALESCE(
                SUM(CASE WHEN type = 'expense' THEN amount_paise ELSE 0 END),
                0
            ) AS expense_paise
        FROM transactions
        WHERE occurred_on >= ?
          AND occurred_on < ?
          AND type IN ('income', 'expense')
        """,
        (date_from, date_to),
    ).fetchone()
    return int(row["income_paise"]), int(row["expense_paise"])


def sum_expenses_by_category_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
) -> list[tuple[int, int]]:
    """Return (category_id, spent_paise) pairs for expenses in a period."""
    rows = connection.execute(
        """
        SELECT category_id, COALESCE(SUM(amount_paise), 0) AS spent_paise
        FROM transactions
        WHERE type = 'expense'
          AND occurred_on >= ?
          AND occurred_on < ?
        GROUP BY category_id
        HAVING SUM(amount_paise) > 0
        """,
        (date_from, date_to),
    ).fetchall()
    return [
        (int(row["category_id"]), int(row["spent_paise"]))
        for row in rows
    ]


def sum_expenses_by_day_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
) -> dict[str, int]:
    """Return expense totals keyed by ISO date within [date_from, date_to)."""
    rows = connection.execute(
        """
        SELECT occurred_on, COALESCE(SUM(amount_paise), 0) AS spent_paise
        FROM transactions
        WHERE type = 'expense'
          AND occurred_on >= ?
          AND occurred_on < ?
        GROUP BY occurred_on
        HAVING SUM(amount_paise) > 0
        """,
        (date_from, date_to),
    ).fetchall()
    return {
        str(row["occurred_on"]): int(row["spent_paise"])
        for row in rows
    }


def sum_expenses_by_effective_nature_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
    nature: str,
) -> int:
    """Sum expenses in a period using override or category default nature."""
    row = connection.execute(
        """
        SELECT COALESCE(SUM(t.amount_paise), 0) AS total
        FROM transactions AS t
        JOIN categories AS c ON c.id = t.category_id
        WHERE t.type = 'expense'
          AND t.occurred_on >= ?
          AND t.occurred_on < ?
          AND COALESCE(t.nature_override, c.nature) = ?
        """,
        (date_from, date_to, nature),
    ).fetchone()
    return int(row["total"])
