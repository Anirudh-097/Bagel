"""Display helpers for budget progress bars and warning states."""

from models import BudgetProgress

STATUS_LABELS: dict[str, str] = {
    "under": "Under",
    "warning": "Near limit",
    "reached": "Limit reached",
    "exceeded": "Exceeded",
}

STATUS_SYMBOLS: dict[str, str] = {
    "under": "✓",
    "warning": "▲",
    "reached": "●",
    "exceeded": "!",
}


def format_progress_bar(used_percent: int, *, width: int = 10) -> str:
    """Render an integer percentage as a fixed-width text progress bar."""
    if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
        raise ValueError("Progress bar width must be a positive integer.")
    if not isinstance(used_percent, int) or isinstance(used_percent, bool):
        raise ValueError("Used percent must be an integer.")
    clamped = max(0, min(100, used_percent))
    filled = clamped * width // 100
    if used_percent > 100:
        filled = width
    return f"{'█' * filled}{'░' * (width - filled)}"


def progress_bar_label(progress: BudgetProgress, *, width: int = 10) -> str:
    """Return a bar and percentage label for a budget progress row."""
    bar = format_progress_bar(progress.used_percent, width=width)
    return f"{bar} {progress.used_percent}%"


def status_label(status: str) -> str:
    """Return a text and symbol status label, not relying on colour alone."""
    symbol = STATUS_SYMBOLS.get(status, "•")
    label = STATUS_LABELS.get(status, status.title())
    return f"{symbol} {label}"
