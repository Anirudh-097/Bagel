# Bagel

Bagel is a beginner-friendly, keyboard-driven personal finance manager for the
terminal. It is built with Python, Textual and SQLite, and keeps all data
local.

## Project purpose

Bagel helps one person manage their money from the terminal:

- Record income, expenses and transfers.
- Organise transactions with hierarchical categories classified as `must`,
  `need` or `want`.
- Set monthly budgets and savings targets.
- Review balances, spending trends and category breakdowns.
- Export and back up local data.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) for dependency management (recommended)

## Installation

From the project root, install the locked dependencies:

```bash
uv sync
```

`uv sync` creates a `.venv` virtual environment and installs the runtime and
development dependencies listed in `pyproject.toml`.

### Using Python's built-in venv

If you prefer to create the environment yourself:

```bash
python -m venv .venv
```

Activate it:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Then install the dependencies into the active environment:

```bash
uv pip install --group dev -r pyproject.toml
```

## Running Bagel

```bash
uv run python main.py
```

Or, with the virtual environment activated:

```bash
python main.py
```

This launches the Bagel terminal interface.

Bagel creates and seeds its local database automatically on first launch.

## Using the dashboard

1. Press `1` or select **Dashboard** in the navigation bar to open the
   current month's overview.
2. Use **Prev (P)** / **Next (N)** (or press `P` / `N`) to move between
   calendar months, including across year boundaries.
3. The summary cards show monthly income, spending and net cash flow
   (income minus expenses, not an account balance). Transfers are excluded
   from both income and spending. The balance card includes a text status
   such as Surplus, Deficit or Break even.
4. **Spending by category** shows each category's amount, share of monthly
   spending and a text bar, ordered from highest to lowest spending.
   Categories with no spending show an empty-state message.
5. **Daily spending trajectory** shows one mark per calendar day, including
   days with no spending, plus the peak day, zero-spend day count and total.
6. **Savings and wants progress** shows bars and status labels for the
   selected month. Savings progress uses monthly net cash flow and a savings
   target set on the Budgets screen; savings targets are never subtracted as
   expenses. Wants progress tracks expenses classified as `want` (using a
   transaction's override when present) against budgets for `want`
   categories, without double-counting a child budget already covered by a
   parent budget with subcategories included.
7. **Recent transactions** lists up to five transactions from the selected
   month, newest first, including transfers (shown without a plus or minus
   sign).

## Using transactions

1. Press `2` or select **Transactions** in the navigation bar.
2. Press `A` (or choose **+ Add**) to record an expense or income. Amounts
   are entered in rupees, such as `150.50`, and stored as integer paise.
3. Select a row and press `E` to edit it, or press `D` to delete it after
   confirming the prompt.
4. Use the filter bar to narrow the history by date range, type or
   category. Press **Apply** (or Enter in a date field) to filter and
   **Clear** to show every transaction again.

## Using budgets

1. Press `3` or select **Budgets** in the navigation bar to see the
   selected month's budgets.
2. Use **‹ Prev (P)** / **Next (N) ›** (or press `P` / `N`) to move
   between calendar months.
3. Press `A` (or choose **+ Add**) to create a spending budget for a
   month and category. Choose **Fixed amount** or **% of monthly income**.
   Percentage limits use total income transactions recorded in that month
   across all accounts as the income basis (expenses and transfers are
   excluded), rounded down to whole paise. Percentage allocations for a
   month — including the savings target — must total 100% or less.
   Choose **Only this category** or **Include subcategories** to control
   whether child categories count toward the budget. A category can have
   one spending budget per month.
4. Each row shows the limit, actual spending, remaining amount, a text
   progress bar and a status label. Under-budget rows show `✓ Under`,
   budgets at 80% or more show `▲ Near limit`, exact limits show
   `● Limit reached` and overspending shows `! Exceeded` with a negative
   remaining amount.
5. Select a budget and press `E` to edit it, or press `D` to delete it
   after confirming. Deleting a budget does not change transactions.
6. Press `S` (or choose **Savings (S)**) to set or edit a savings target
   for the selected month, either as a fixed amount or a percentage of
   monthly income, and `X` (or **Clear target (X)**) to remove it after
   confirming. Savings targets are tracked separately and are never
   treated as spending or subtracted from account balances again.

## Using categories

1. Press `4` or select **Categories** in the navigation bar. The screen
   lists active categories in tree order and shows each category's
   `must`, `need` or `want` nature.
2. Press `A` (or choose **+ Add**) to create a category. Enter a name,
   choose a nature and optionally pick a parent category to nest it.
   Names are unique among categories that share the same parent.
3. Select a category and press `E` to edit its name, nature or parent.
   A category cannot be moved under itself or one of its descendants.
4. Select a category and press `D` to delete it after confirming. A
   category cannot be deleted while it has child categories or is
   referenced by transactions or budgets.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `1` | Open Dashboard |
| `2` | Open Transactions |
| `3` | Open Budgets |
| `4` | Open Categories |
| `A` | Add a transaction (Transactions), category (Categories) or budget (Budgets) |
| `E` | Edit the selected transaction, category or budget |
| `D` | Delete the selected transaction, category or budget after confirmation |
| `S` / `X` | Set or edit / clear the savings target on the Budgets screen |
| `P` / `N` | Move to the previous / next month on the Dashboard and Budgets screens |
| `?` | Open or close the help view |
| `Esc` | Close the help view or cancel a dialog |
| `q` | Quit Bagel |

## Running tests

```bash
uv run pytest
```

## Database

Bagel creates and seeds `data/bagel.db` automatically when the application
starts. This includes the starter Cash account and a default category tree
grouped into Housing (`must`), Daily Living (`need`) and Lifestyle (`want`),
with common categories such as Rent, Groceries, Public Transport and
Entertainment. Categories seeded as flat defaults by earlier versions are
attached under their new parent groups without losing their identifiers or
user edits. Existing databases with an older `budgets` table are migrated
safely at startup to add optional percentage allocations while preserving
all fixed budgets and savings targets. Database files live in `data/` and
are ignored by Git.

To create and seed the default database without launching the interface, run:

```bash
uv run python -m database.seed
```

## Project structure

```text
main.py          application entry point
database/        SQLite connection, schema and seed data
models/          domain models
services/        business logic
screens/         Textual screens
widgets/         reusable Textual widgets
tests/           automated tests
data/            local database files (not committed)
```
