"""Text visualisation helpers for dashboard spending charts."""

from collections.abc import Sequence

from models import CategorySpending, DailySpending
from services.money import format_paise

SPARKLINE_LEVELS = "▁▂▃▄▅▆▇█"
ZERO_SPEND_GLYPH = "·"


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


def format_spending_sparkline(series: Sequence[DailySpending]) -> str:
    """Render daily spending as one glyph per day, marking zero days."""
    if not series:
        return ""
    maximum = max(entry.spent_paise for entry in series)
    if maximum == 0:
        return ZERO_SPEND_GLYPH * len(series)
    glyphs: list[str] = []
    for entry in series:
        if entry.spent_paise == 0:
            glyphs.append(ZERO_SPEND_GLYPH)
            continue
        level = entry.spent_paise * (len(SPARKLINE_LEVELS) - 1) // maximum
        glyphs.append(SPARKLINE_LEVELS[max(0, min(len(SPARKLINE_LEVELS) - 1, level))])
    return "".join(glyphs)


def _format_day_axis(day_count: int) -> str:
    positions = [0]
    for day in range(10, day_count + 1, 10):
        positions.append(day - 1)
    if positions[-1] != day_count - 1:
        positions.append(day_count - 1)
    characters = [" "] * (day_count + 2)
    for position in positions:
        label = str(position + 1)
        for offset, character in enumerate(label):
            characters[position + offset] = character
    return "".join(characters).rstrip()


def format_daily_spending_chart(
    series: Sequence[DailySpending],
) -> str:
    """Render a daily spending sparkline, day axis and peak summary."""
    if not series:
        return ""
    sparkline = format_spending_sparkline(series)
    axis = _format_day_axis(len(series))
    total_paise = sum(entry.spent_paise for entry in series)
    if total_paise == 0:
        summary = "No spending recorded in this month."
    else:
        peak = max(series, key=lambda entry: entry.spent_paise)
        zero_days = sum(1 for entry in series if entry.spent_paise == 0)
        summary = (
            f"Peak {peak.date[5:]}: {format_paise(peak.spent_paise)}"
            f" · Zero-spend days: {zero_days}"
            f" · Total: {format_paise(total_paise)}"
        )
    return f"{sparkline}\n{axis}\n{summary}"
