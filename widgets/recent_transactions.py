"""Formatting helpers for the dashboard's recent transactions list."""

from collections.abc import Mapping, Sequence

from models import Transaction
from services.money import format_paise

TYPE_LABELS: dict[str, str] = {
    "income": "Income",
    "expense": "Expense",
    "transfer": "Transfer",
}


def _truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return f"{text[: width - 1]}…"


def format_recent_transactions(
    transactions: Sequence[Transaction],
    category_paths: Mapping[int, str],
    *,
    limit: int = 5,
    category_width: int = 24,
    note_width: int = 20,
) -> str:
    """Render a compact recent-transactions list, newest first as supplied."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise ValueError("Recent transaction limit must be a positive integer.")
    if (
        not isinstance(category_width, int)
        or isinstance(category_width, bool)
        or category_width < 4
    ):
        raise ValueError("Category width must be an integer of at least 4.")
    if (
        not isinstance(note_width, int)
        or isinstance(note_width, bool)
        or note_width < 4
    ):
        raise ValueError("Note width must be an integer of at least 4.")
    lines: list[str] = []
    for transaction in transactions[:limit]:
        type_label = TYPE_LABELS.get(
            transaction.type,
            transaction.type.title(),
        )
        if transaction.type == "transfer":
            category_label = "Transfer"
        elif transaction.category_id is None:
            category_label = "—"
        else:
            category_label = category_paths.get(
                transaction.category_id,
                "Unknown",
            )
        category_label = _truncate(category_label, category_width)
        amount = format_paise(transaction.amount_paise)
        if transaction.type == "income":
            amount = f"+{amount}"
        elif transaction.type == "expense":
            amount = f"-{amount}"
        line = (
            f"{transaction.occurred_on}  {type_label:<8}  "
            f"{category_label:<{category_width}}  {amount:>12}"
        )
        note = " ".join(transaction.note.split())
        if note:
            line += f"  {_truncate(note, note_width)}"
        lines.append(line)
    return "\n".join(lines)
