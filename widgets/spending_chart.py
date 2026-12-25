"""Text visualisation helpers for dashboard spending charts."""

from collections.abc import Sequence

from models import CategorySpending
from services.money import format_paise


def format_share_bar(percent: int, *, width: int = 10) -> str:
    """Render an integer percentage as a fixed-width filled block bar."""
    if not isinstance(percent, int) or isinstance(percent, bool):
        raise ValueError("Percent must be an integer.")
    if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
        raise ValueError("Bar width must be a positive integer.")
    clamped = max(0, min(100, percent))
    filled = clamped * width // 100
    if clamped > 0 and filled == 0:
        filled = 1
    if clamped >= 100:
        filled = width
    return f"{'█' * filled}{'░' * (width - filled)}"


def format_category_breakdown(
    items: Sequence[CategorySpending],
    *,
    total_paise: int,
    bar_width: int = 10,
    label_width: int = 28,
) -> str:
    """Render category spending rows with amount, share and bar chart."""
    if (
        not isinstance(total_paise, int)
        or isinstance(total_paise, bool)
        or total_paise < 0
    ):
        raise ValueError("Total must be a non-negative integer in paise.")
    if (
        not isinstance(label_width, int)
        or isinstance(label_width, bool)
        or label_width < 4
    ):
        raise ValueError("Label width must be an integer of at least 4.")
    lines: list[str] = []
    for item in items:
        label = item.path
        if len(label) > label_width:
            label = f"{label[: label_width - 1]}…"
        share = item.share_percent_of(total_paise)
        bar = format_share_bar(share, width=bar_width)
        amount = format_paise(item.spent_paise)
        lines.append(f"{label:<{label_width}}  {amount:>12}  {share:>3}%  {bar}")
    return "\n".join(lines)
