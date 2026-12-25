"""Dashboard screen with monthly navigation and analytics."""

from datetime import date, timedelta
import sqlite3

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Static

from models import month_date_bounds, shift_month_key
from screens.base import BaseScreen
from services.analytics_service import AnalyticsService
from services.transaction_service import TransactionService
from services.money import format_paise
from widgets.progress_indicators import (
    format_savings_progress,
    format_wants_progress,
)
from widgets.recent_transactions import format_recent_transactions
from widgets.spending_chart import (
    format_category_breakdown,
    format_daily_spending_chart,
)
from widgets.summary_card import SummaryCard


class DashboardScreen(BaseScreen):
    """Display monthly summaries, charts and recent activity."""

    SCREEN_ID = "dashboard"
    SCREEN_TITLE = "Dashboard"

    BINDINGS = [
        Binding("p", "previous_month", "Prev month"),
        Binding("n", "next_month", "Next month"),
    ]

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._month = date.today().strftime("%Y-%m")

    def compose_content(self) -> ComposeResult:
        with Vertical(classes="panel dashboard-panel"):
            with Horizontal(id="dashboard-toolbar"):
                yield Static(
                    f"Dashboard — {self._month}",
                    id="dashboard-month-label",
                    classes="screen-heading",
                )
                yield Button("‹ Prev (P)", id="dashboard-prev-month", compact=True)
                yield Button("Next (N) ›", id="dashboard-next-month", compact=True)
            with Horizontal(id="dashboard-summary-cards"):
                yield SummaryCard("Income", id="summary-income")
                yield SummaryCard("Spending", id="summary-spending")
                yield SummaryCard("Balance", id="summary-balance")
            with VerticalScroll(id="dashboard-body"):
                yield Static(
                    "Spending by category",
                    classes="section-title",
                )
                yield Static(
                    "No spending recorded for this month.",
                    id="category-breakdown-empty",
                    classes="empty-state",
                )
                yield Static("", id="category-breakdown", classes="chart-block")
                yield Static(
                    "Daily spending trajectory",
                    classes="section-title",
                )
                yield Static("", id="daily-spending-chart", classes="chart-block")
                yield Static(
                    "Savings and wants progress",
                    classes="section-title",
                )
                yield Static("", id="savings-progress", classes="progress-block")
                yield Static("", id="wants-progress", classes="progress-block")
                yield Static("Recent transactions", classes="section-title")
                yield Static(
                    "No transactions recorded for this month.",
                    id="dashboard-recent-empty",
                    classes="empty-state",
                )
                yield Static(
                    "",
                    id="dashboard-recent-transactions",
                    classes="chart-block",
                )

    def on_mount(self) -> None:
        self._update_month_label()
        self._refresh_dashboard()

    def on_screen_resume(self, event: events.ScreenResume) -> None:
        self._update_month_label()
        self._refresh_dashboard()

    @property
    def month(self) -> str:
        """Return the calendar month currently displayed."""
        return self._month

    @property
    def _service(self) -> AnalyticsService:
        return getattr(self.app, "analytics_service")

    @property
    def _transaction_service(self) -> TransactionService:
        return getattr(self.app, "transaction_service")

    def _update_month_label(self) -> None:
        self.query_one("#dashboard-month-label", Static).update(
            f"Dashboard — {self._month}"
        )

    def _refresh_dashboard(self) -> bool:
        try:
            summary = self._service.calculate_monthly_summary(self._month)
            breakdown = self._service.aggregate_spending_by_category(self._month)
            daily_series = self._service.build_daily_spending_series(self._month)
            savings_progress = self._service.calculate_savings_progress(self._month)
            wants_progress = self._service.calculate_wants_progress(self._month)
            date_from, date_to_exclusive = month_date_bounds(self._month)
            date_to = (
                date.fromisoformat(date_to_exclusive) - timedelta(days=1)
            ).isoformat()
            recent_transactions = self._transaction_service.list_transactions(
                date_from=date_from,
                date_to=date_to,
            )[:5]
            category_paths = self._service.category_paths()
        except (ValueError, sqlite3.Error) as exc:
            self.notify(str(exc), severity="error")
            return False

        self.query_one("#summary-income", SummaryCard).set_summary(
            format_paise(summary.income_paise),
            tone="positive",
        )
        self.query_one("#summary-spending", SummaryCard).set_summary(
            format_paise(summary.expense_paise),
            tone="neutral",
        )
        balance_card = self.query_one("#summary-balance", SummaryCard)
        if summary.balance_paise > 0:
            balance_label = "Balance ✓ Surplus"
            balance_tone = "positive"
        elif summary.balance_paise < 0:
            balance_label = "Balance ! Deficit"
            balance_tone = "negative"
        else:
            balance_label = "Balance • Break even"
            balance_tone = "neutral"
        balance_card.set_summary(
            format_paise(summary.balance_paise),
            tone=balance_tone,
            label=balance_label,
        )

        breakdown_display = self.query_one("#category-breakdown", Static)
        breakdown_empty = self.query_one("#category-breakdown-empty", Static)
        if breakdown:
            breakdown_display.update(
                format_category_breakdown(
                    breakdown,
                    total_paise=summary.expense_paise,
                )
            )
            breakdown_display.set_class(False, "hidden")
            breakdown_empty.set_class(True, "hidden")
        else:
            breakdown_display.update("")
            breakdown_display.set_class(True, "hidden")
            breakdown_empty.set_class(False, "hidden")
        self.query_one("#daily-spending-chart", Static).update(
            format_daily_spending_chart(daily_series)
        )
        self.query_one("#savings-progress", Static).update(
            format_savings_progress(savings_progress)
        )
        self.query_one("#wants-progress", Static).update(
            format_wants_progress(wants_progress)
        )
        recent_display = self.query_one(
            "#dashboard-recent-transactions",
            Static,
        )
        recent_empty = self.query_one("#dashboard-recent-empty", Static)
        if recent_transactions:
            recent_display.update(
                format_recent_transactions(
                    recent_transactions,
                    category_paths,
                )
            )
            recent_display.set_class(False, "hidden")
            recent_empty.set_class(True, "hidden")
        else:
            recent_display.update("")
            recent_display.set_class(True, "hidden")
            recent_empty.set_class(False, "hidden")
        return True

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "dashboard-prev-month":
            event.stop()
            self.action_previous_month()
        elif button_id == "dashboard-next-month":
            event.stop()
            self.action_next_month()
        else:
            super().on_button_pressed(event)

    def action_previous_month(self) -> None:
        """Show the previous calendar month on the dashboard."""
        self._month = shift_month_key(self._month, -1)
        self._update_month_label()
        self._refresh_dashboard()

    def action_next_month(self) -> None:
        """Show the next calendar month on the dashboard."""
        self._month = shift_month_key(self._month, 1)
        self._update_month_label()
        self._refresh_dashboard()
