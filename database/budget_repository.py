"""SQLite repository helpers for monthly budget records."""

import sqlite3

from models import Budget


def _row_to_budget(row: sqlite3.Row) -> Budget:
    return Budget(
        id=row["id"],
        month=row["month"],
        amount_paise=row["amount_paise"],
        category_id=row["category_id"],
        kind=row["kind"],
        include_descendants=bool(row["include_descendants"]),
        percentage_bps=row["percentage_bps"],
    )


_BUDGET_COLUMNS = (
    "id, month, amount_paise, percentage_bps, category_id, kind, "
    "include_descendants"
)


def fetch_budget(
    connection: sqlite3.Connection,
    budget_id: int,
) -> Budget | None:
    """Return a single budget by identifier, or None when missing."""
    row = connection.execute(
        f"""
        SELECT {_BUDGET_COLUMNS}
        FROM budgets
        WHERE id = ?
        """,
        (budget_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_budget(row)


def fetch_budgets(
    connection: sqlite3.Connection,
    *,
    month: str | None = None,
    kind: str | None = None,
) -> list[Budget]:
    """Return budgets newest month first, with optional month and kind filters."""
    clauses: list[str] = []
    parameters: list[object] = []
    if month is not None:
        clauses.append("month = ?")
        parameters.append(month)
    if kind is not None:
        clauses.append("kind = ?")
        parameters.append(kind)
    where_clause = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = connection.execute(
        f"""
        SELECT {_BUDGET_COLUMNS}
        FROM budgets{where_clause}
        ORDER BY month DESC, kind, category_id, id
        """,
        parameters,
    ).fetchall()
    return [_row_to_budget(row) for row in rows]


def find_budget_for_category_month(
    connection: sqlite3.Connection,
    month: str,
    category_id: int,
) -> Budget | None:
    """Return the budget for a category in a month, or None when missing."""
    row = connection.execute(
        f"""
        SELECT {_BUDGET_COLUMNS}
        FROM budgets
        WHERE month = ?
          AND category_id = ?
        """,
        (month, category_id),
    ).fetchone()
    if row is None:
        return None
    return _row_to_budget(row)


def find_savings_budget_for_month(
    connection: sqlite3.Connection,
    month: str,
) -> Budget | None:
    """Return the savings target for a month, or None when missing."""
    row = connection.execute(
        f"""
        SELECT {_BUDGET_COLUMNS}
        FROM budgets
        WHERE month = ?
          AND kind = 'savings'
        """,
        (month,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_budget(row)


def insert_budget(
    connection: sqlite3.Connection,
    budget: Budget,
) -> int:
    """Insert a new budget and return its generated identifier."""
    cursor = connection.execute(
        """
        INSERT INTO budgets (
            month,
            category_id,
            amount_paise,
            percentage_bps,
            kind,
            include_descendants
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            budget.month,
            budget.category_id,
            budget.amount_paise,
            budget.percentage_bps,
            budget.kind,
            int(budget.include_descendants),
        ),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("Failed to insert budget.")
    return int(cursor.lastrowid)


def update_budget(
    connection: sqlite3.Connection,
    budget: Budget,
) -> bool:
    """Update an existing budget and report whether a row was changed."""
    if budget.id is None:
        raise ValueError("Cannot update a budget without an id.")
    cursor = connection.execute(
        """
        UPDATE budgets
        SET month = ?,
            category_id = ?,
            amount_paise = ?,
            percentage_bps = ?,
            kind = ?,
            include_descendants = ?
        WHERE id = ?
        """,
        (
            budget.month,
            budget.category_id,
            budget.amount_paise,
            budget.percentage_bps,
            budget.kind,
            int(budget.include_descendants),
            budget.id,
        ),
    )
    return cursor.rowcount > 0


def delete_budget(
    connection: sqlite3.Connection,
    budget_id: int,
) -> bool:
    """Delete a budget by identifier and report whether a row was removed."""
    cursor = connection.execute(
        "DELETE FROM budgets WHERE id = ?",
        (budget_id,),
    )
    return cursor.rowcount > 0


def sum_expenses_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
    category_id: int,
    include_descendants: bool = False,
) -> int:
    """Sum expense transactions for a category within [date_from, date_to)."""
    if include_descendants:
        row = connection.execute(
            """
            WITH RECURSIVE category_tree(id) AS (
                SELECT id
                FROM categories
                WHERE id = ?
                UNION ALL
                SELECT child.id
                FROM categories AS child
                JOIN category_tree AS parent ON child.parent_id = parent.id
            )
            SELECT COALESCE(SUM(amount_paise), 0) AS total
            FROM transactions
            WHERE type = 'expense'
              AND occurred_on >= ?
              AND occurred_on < ?
              AND category_id IN (SELECT id FROM category_tree)
            """,
            (category_id, date_from, date_to),
        ).fetchone()
    else:
        row = connection.execute(
            """
            SELECT COALESCE(SUM(amount_paise), 0) AS total
            FROM transactions
            WHERE type = 'expense'
              AND occurred_on >= ?
              AND occurred_on < ?
              AND category_id = ?
            """,
            (date_from, date_to, category_id),
        ).fetchone()
    return int(row["total"])


def sum_income_in_period(
    connection: sqlite3.Connection,
    *,
    date_from: str,
    date_to: str,
) -> int:
    """Sum income transactions across all accounts within [date_from, date_to)."""
    row = connection.execute(
        """
        SELECT COALESCE(SUM(amount_paise), 0) AS total
        FROM transactions
        WHERE type = 'income'
          AND occurred_on >= ?
          AND occurred_on < ?
        """,
        (date_from, date_to),
    ).fetchone()
    return int(row["total"])


def sum_percentage_allocations_for_month(
    connection: sqlite3.Connection,
    month: str,
    *,
    exclude_budget_id: int | None = None,
) -> int:
    """Sum percentage allocations in basis points for a month."""
    parameters: list[object] = [month]
    exclude_clause = ""
    if exclude_budget_id is not None:
        exclude_clause = " AND id <> ?"
        parameters.append(exclude_budget_id)
    row = connection.execute(
        f"""
        SELECT COALESCE(SUM(percentage_bps), 0) AS total
        FROM budgets
        WHERE month = ?
          AND percentage_bps IS NOT NULL{exclude_clause}
        """,
        parameters,
    ).fetchone()
    return int(row["total"])
