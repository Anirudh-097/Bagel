"""Display helpers for savings and wants progress indicators."""

from models import SavingsProgress, WantsProgress
from services.money import format_paise
from widgets.budget_progress import format_progress_bar, status_label

SAVINGS_STATUS_LABELS: dict[str, str] = {
    "reached": "✓ Target reached",
    "under": "● In progress",
}


def format_savings_progress(progress: SavingsProgress) -> str:
    """Render savings target progress as text, bar and status."""
    if not progress.has_target or progress.target_paise is None:
        return (
            f"No savings target set for {progress.month}. "
            "Press 3 to open Budgets and set one."
        )
    target = progress.target_paise
    remaining = progress.remaining_paise or 0
    percent = progress.percent
    if remaining >= 0:
        detail = (
            f"Saved: {format_paise(progress.saved_paise)} ({percent}%)"
            f" · {format_paise(remaining)} remaining"
        )
        if progress.net_balance_paise < 0:
            detail += (
                f" · net cash flow {format_paise(progress.net_balance_paise)}"
            )
    else:
        detail = (
            f"Saved: {format_paise(progress.saved_paise)} ({percent}%)"
            f" · {format_paise(-remaining)} beyond target"
        )
    status = SAVINGS_STATUS_LABELS.get(progress.status, progress.status.title())
    bar = format_progress_bar(percent)
    return "\n".join(
        (
            f"Savings target: {format_paise(target)}",
            detail,
            f"{bar} {percent}%  {status}",
        )
    )


def format_wants_progress(progress: WantsProgress) -> str:
    """Render wants budget progress as text, bar and status."""
    if not progress.has_target or progress.target_paise is None:
        return (
            f"No wants budgets set for {progress.month}. "
            f"Wants spending: {format_paise(progress.spent_paise)}."
        )
    target = progress.target_paise
    remaining = progress.remaining_paise or 0
    percent = progress.percent
    if remaining >= 0:
        detail = (
            f"Wants spent: {format_paise(progress.spent_paise)} ({percent}%)"
            f" · {format_paise(remaining)} remaining"
        )
    else:
        detail = (
            f"Wants spent: {format_paise(progress.spent_paise)} ({percent}%)"
            f" · {format_paise(-remaining)} over budget"
        )
    bar = format_progress_bar(percent)
    return "\n".join(
        (
            f"Wants budget: {format_paise(target)}",
            detail,
            f"{bar} {percent}%  {status_label(progress.status)}",
        )
    )
