"""Header widgets used by the Bagel application."""

from datetime import datetime

from textual.app import ComposeResult
from textual.widgets import Static
from textual.widgets._header import Header, HeaderIcon, HeaderTitle


class BagelClock(Static):
    """A clock that replaces its value on each tick.

    Textual's built-in header clock renders a new value directly.  Keeping the
    clock as a ``Static`` and calling ``update`` makes the replacement
    semantics explicit and prevents successive values from being appended by
    terminal renderers.
    """

    DEFAULT_CSS = """
    BagelClock {
        dock: right;
        width: 10;
        padding: 0 1;
        background: $foreground-darken-1 5%;
        color: $foreground;
        text-opacity: 85%;
        content-align: center middle;
    }
    """

    def on_mount(self) -> None:
        self._refresh_clock()
        self.set_interval(1, self._refresh_clock, name="update Bagel clock")

    def _refresh_clock(self) -> None:
        self.update(datetime.now().strftime("%H:%M:%S"))


class BagelHeader(Header):
    """Application header with a replacement-based clock."""

    def __init__(self, *, name: str | None = None, id: str | None = None) -> None:
        super().__init__(show_clock=False, name=name, id=id)

    def compose(self) -> ComposeResult:
        yield HeaderIcon().data_bind(Header.icon)
        yield HeaderTitle()
        yield BagelClock(id="bagel-clock")
