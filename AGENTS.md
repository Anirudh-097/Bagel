# AGENTS.md

## Project: Bagel --- CLI Expense Tracker

A beginner-friendly, keyboard-driven personal finance manager built with
Python, Textual and SQLite. The interface is inspired by the supplied
Bagels reference: a terminal dashboard with spending trends, budget
progress, category hierarchy and people/shared-expense views.

This file is the working guide for contributors and coding agents.
Follow the phases in order, keep changes small, and do not implement
later-phase features before their foundations are in place.

------------------------------------------------------------------------

## 1. Product goals

Build a local-first terminal application that lets one person:

-   Record income, expenses and transfers.
-   Organise transactions into custom, hierarchical categories.
-   Classify spending as `must`, `need` or `want`.
-   Set monthly budgets and savings targets.
-   Review balances, spending trends and category breakdowns.
-   Navigate the application primarily with the keyboard.
-   Export and back up their data.

### Non-goals for the first release

Do not add cloud synchronisation, AI financial advice, multi-user
authentication, bank integrations or a web interface in the initial
release.

------------------------------------------------------------------------

## 2. Technology choices

  -----------------------------------------------------------------------
  Area                    Choice                  Guidance
  ----------------------- ----------------------- -----------------------
  Language                Python 3.12+            Use type hints for
                                                  public functions.

  Terminal UI             Textual                 Use Textual widgets,
                                                  screens, actions and
                                                  CSS.

  Terminal formatting     Rich                    Use where it
                                                  complements Textual;
                                                  avoid duplicating its
                                                  widgets.

  Database                SQLite (`sqlite3`)      Keep data local and use
                                                  parameterised queries.

  Testing                 pytest                  Test business rules and
                                                  database behaviour.

  Money                   Integer paise           Never use binary
                                                  floating-point for
                                                  stored or calculated
                                                  money.

  Dates                   ISO `YYYY-MM-DD`        Store dates
                                                  consistently and
                                                  validate input.
  -----------------------------------------------------------------------

Keep dependencies minimal. Add a dependency only when a concrete feature
needs it.

------------------------------------------------------------------------

## 3. Core business rules

These rules are authoritative unless deliberately changed in a
documented design decision.

### Transaction types

-   `income`: money received.
-   `expense`: money spent.
-   `transfer`: money moved between accounts.

Transfers must not be counted as income or expenses. Model transfers as
a linked pair of account movements or as a dedicated transfer record.
Ensure the two sides cannot be created or edited inconsistently.

### Categories and nature

-   Categories can have a parent category, allowing nested categories.
-   Each category has a nature: `must`, `need` or `want`.
-   Suggested meanings:
    -   `must`: obligatory commitments such as rent or loan repayments.
    -   `need`: necessary day-to-day spending such as groceries or
        public transport.
    -   `want`: discretionary spending such as entertainment or optional
        shopping.
-   A transaction may override its category's default nature if the data
    model supports it. Do not silently change a category's default when
    editing one transaction.

### Money and balances

-   Store amounts as positive integer paise; the transaction type
    determines the direction.
-   Example: ₹150.50 is stored as `15050`.
-   Use integer arithmetic throughout calculations.
-   Account balance = opening balance + income − expenses, adjusted for
    transfers into and out of that account.
-   Savings allocation is a budget target, not an expense. Do not
    subtract it again from the actual account balance.
-   Remaining category budget = budget limit − eligible actual spending.
-   A negative remaining budget means the budget has been exceeded.

### Budgets

-   Budgets belong to a calendar month and use a consistent month key
    such as `YYYY-MM`.
-   Support fixed-amount budgets first.
-   Percentage allocations may be added after income handling is
    reliable.
-   If percentage allocations are used, validate that the allocation
    rules are internally consistent and explain the income basis used.
-   Avoid double-counting parent and child category budgets. Define
    whether a budget applies to a category including descendants or only
    to that category before implementing roll-ups.

### Validation and history

-   Amounts must be greater than zero.
-   Every expense must have a valid category unless an explicitly
    documented uncategorised option is provided.
-   Dates must be valid ISO dates.
-   Editing a historical transaction must update the reports for its
    original month and its new month.
-   Deleting a transaction must update all derived summaries.
-   Use database transactions for operations that modify multiple
    related rows.
-   Do not store derived totals if they can be calculated reliably from
    source transactions.

------------------------------------------------------------------------

## 4. Suggested repository structure

Start small and expand only when a module has a clear responsibility.

``` text
bagel/
├── AGENTS.md
├── README.md
├── requirements.txt
├── pyproject.toml
├── main.py
├── database/
│   ├── __init__.py
│   ├── db.py
│   ├── schema.sql
│   └── seed.py
├── models/
│   ├── __init__.py
│   ├── transaction.py
│   ├── category.py
│   ├── account.py
│   └── budget.py
├── services/
│   ├── __init__.py
│   ├── transaction_service.py
│   ├── category_service.py
│   ├── budget_service.py
│   └── analytics_service.py
├── screens/
│   ├── __init__.py
│   ├── dashboard.py
│   ├── transactions.py
│   ├── budgets.py
│   └── categories.py
├── widgets/
│   ├── __init__.py
│   ├── spending_chart.py
│   ├── budget_progress.py
│   └── summary_card.py
├── tests/
│   ├── conftest.py
│   ├── test_database.py
│   ├── test_transactions.py
│   ├── test_budgets.py
│   └── test_analytics.py
└── data/
    └── .gitkeep
```

Keep generated database files, backups and personal financial data out
of version control. Add appropriate entries to `.gitignore`.

------------------------------------------------------------------------

## 5. Branch and commit workflow

Use one branch per phase or independently shippable feature. The branch
names below are suggestions; keep them consistent.

### Branch naming

-   `main`: stable, working application.
-   `phase/01-project-foundation`
-   `phase/02-database-and-domain`
-   `phase/03-terminal-interface`
-   `phase/04-transactions`
-   `phase/05-categories`
-   `phase/06-budget-management`
-   `phase/07-analytics-dashboard`
-   `phase/08-data-tools`
-   `phase/09-polish-and-release`

For a small task within a phase, optional feature branches can use
`feat/short-description`, `fix/short-description` or
`test/short-description`.

### Commit convention

Use Conventional Commits:

``` text
type(scope): short imperative description
```

Common types:

-   `feat`: new user-facing capability.
-   `fix`: bug fix.
-   `test`: add or improve tests.
-   `refactor`: restructure code without changing behaviour.
-   `docs`: documentation changes.
-   `chore`: tooling, dependencies or repository maintenance.
-   `style`: formatting-only changes.

Examples:

``` text
chore(setup): initialise Python project
docs(readme): document local development setup
feat(db): create initial SQLite schema
feat(transactions): add expense creation service
test(budgets): cover overspending calculations
feat(ui): add dashboard navigation tabs
fix(analytics): include zero-spend days in daily series
```

Make commits small and focused. A commit should represent one logical
change and leave the project in a runnable state where practical. Do not
bundle unrelated refactors with a feature.

------------------------------------------------------------------------

# 6. Development phases and commit-sized tasks

Work through the phases in order. Each task is intended to be small
enough for a focused commit. The suggested commit message is included
for each task.

## Phase 01 --- Project foundation

**Branch:** `phase/01-project-foundation`

**Outcome:** A clean Python project that can be installed, run and
tested.

-   [x] Create the repository and initial directory structure.\
    Commit: `chore(setup): initialise project structure`
-   [x] Create and document the virtual environment setup.\
    Commit: `docs(setup): document virtual environment setup`
-   [x] Add `requirements.txt` or project dependencies in
    `pyproject.toml`.\
    Commit: `chore(deps): add Textual Rich and pytest`
-   [x] Add a minimal application entry point that starts successfully.\
    Commit: `feat(app): add minimal application entry point`
-   [x] Add `.gitignore` for virtual environments, caches, local
    databases and secrets.\
    Commit: `chore(git): ignore generated and local files`
-   [ ] Add a README with project purpose, installation and run
    instructions.\
    Commit: `docs(readme): add project overview and setup guide`
-   [ ] Configure basic pytest discovery and add a smoke test.\
    Commit: `test(setup): add application smoke test`

**Done when:** A new developer can follow the README, install
dependencies, launch the app and run the tests.

## Phase 02 --- Database and domain foundation

**Branch:** `phase/02-database-and-domain`

**Outcome:** Reliable persistence and clearly defined domain concepts.

-   [ ] Design the initial SQLite schema for accounts, categories,
    transactions, budgets and settings.\
    Commit: `feat(db): add initial SQLite schema`
-   [ ] Implement database connection creation and configuration.\
    Commit: `feat(db): add SQLite connection helper`
-   [ ] Enable foreign-key enforcement and use parameterised SQL.\
    Commit: `fix(db): enforce foreign key constraints`
-   [ ] Add schema initialisation for a fresh database.\
    Commit: `feat(db): initialise database schema`
-   [ ] Add a small seed script for default categories and a starter
    account.\
    Commit: `feat(db): seed default account and categories`
-   [ ] Define transaction, account, category and budget domain models.\
    Commit: `feat(models): define core finance models`
-   [ ] Add tests for schema creation, constraints and database setup.\
    Commit: `test(db): cover schema and constraints`

**Done when:** The app can create a fresh database, seed defaults and
persist valid records while rejecting invalid data.

## Phase 03 --- Terminal interface foundation

**Branch:** `phase/03-terminal-interface`

**Outcome:** A navigable Textual shell with a consistent visual
language.

-   [ ] Create the main Textual application class.\
    Commit: `feat(ui): create Textual application shell`
-   [ ] Add the header, footer and application title.\
    Commit: `feat(ui): add application header and footer`
-   [ ] Add primary navigation for Dashboard, Transactions, Budgets and
    Categories.\
    Commit: `feat(ui): add primary screen navigation`
-   [ ] Add placeholder screens with consistent panel styling.\
    Commit: `feat(ui): add placeholder screens`
-   [ ] Define keyboard bindings for navigation, help and quit.\
    Commit: `feat(ui): add keyboard navigation bindings`
-   [ ] Add the initial dark theme and reusable CSS styles.\
    Commit: `style(ui): define initial dark terminal theme`
-   [ ] Add a help view listing supported shortcuts.\
    Commit: `feat(ui): add keyboard shortcut help`

**Done when:** All primary screens can be opened using the keyboard and
the app remains usable at a typical terminal size.

## Phase 04 --- Transaction management

**Branch:** `phase/04-transactions`

**Outcome:** Users can create and manage income and expense records.

-   [ ] Implement transaction creation in the service layer.\
    Commit: `feat(transactions): add transaction creation service`
-   [ ] Validate positive paise amounts, dates, type and required
    category.\
    Commit: `feat(transactions): validate transaction input`
-   [ ] Implement transaction listing with date ordering.\
    Commit: `feat(transactions): list transactions`
-   [ ] Implement transaction editing.\
    Commit: `feat(transactions): edit existing transactions`
-   [ ] Implement transaction deletion with confirmation in the UI.\
    Commit: `feat(transactions): delete transactions safely`
-   [ ] Add a Textual form for recording income and expenses.\
    Commit: `feat(ui): add transaction entry form`
-   [ ] Add a DataTable for transaction history.\
    Commit: `feat(ui): display transaction history`
-   [ ] Add date, type and category filters.\
    Commit: `feat(transactions): add transaction filters`
-   [ ] Add transaction service and validation tests.\
    Commit: `test(transactions): cover transaction workflows`

**Done when:** A user can add, view, edit, filter and delete
transactions, and the changes persist after restarting the app.

## Phase 05 --- Categories and classification

**Branch:** `phase/05-categories`

**Outcome:** Users can organise spending with editable hierarchical
categories.

-   [ ] Add category creation and validation.\
    Commit: `feat(categories): create categories`
-   [ ] Add parent-child category relationships.\
    Commit: `feat(categories): support nested categories`
-   [ ] Add `must`, `need` and `want` nature classification.\
    Commit: `feat(categories): classify category nature`
-   [ ] Add category editing and safe deletion rules.\
    Commit: `feat(categories): edit and delete categories safely`
-   [ ] Display the category hierarchy in the Categories screen.\
    Commit: `feat(ui): display category tree`
-   [ ] Populate a useful starter category set.\
    Commit: `feat(categories): add default category catalogue`
-   [ ] Test hierarchy validation and category deletion behaviour.\
    Commit: `test(categories): cover hierarchy and validation`

**Done when:** Users can manage a category tree and transactions can
reference valid categories.

## Phase 06 --- Budget management

**Branch:** `phase/06-budget-management`

**Outcome:** Users can define monthly spending limits and track
progress.

-   [ ] Define monthly budget records and month-key validation.\
    Commit: `feat(budgets): model monthly budgets`
-   [ ] Implement fixed-amount budget creation and editing.\
    Commit: `feat(budgets): manage fixed monthly budgets`
-   [ ] Calculate actual spending for a budget period.\
    Commit: `feat(budgets): calculate period spending`
-   [ ] Calculate remaining budget and overspend status.\
    Commit: `feat(budgets): calculate remaining budget`
-   [ ] Add budget progress bars and warning states.\
    Commit: `feat(ui): display budget progress`
-   [ ] Add savings target configuration without treating savings as an
    expense.\
    Commit: `feat(budgets): add savings target`
-   [ ] Add optional percentage-based allocation after fixed budgets
    work.\
    Commit: `feat(budgets): support percentage allocations`
-   [ ] Add tests for exact-limit, under-budget and overspending cases.\
    Commit: `test(budgets): cover budget calculations`

**Done when:** Monthly budgets show limits, actual spending, remaining
amounts and clear overspending states without double-counting savings.

## Phase 07 --- Analytics and dashboard

**Branch:** `phase/07-analytics-dashboard`

**Outcome:** The dashboard provides trustworthy summaries and spending
visualisations.

-   [ ] Implement monthly income, expense and balance summaries.\
    Commit: `feat(analytics): calculate monthly summary`
-   [ ] Implement category-wise spending aggregation.\
    Commit: `feat(analytics): aggregate spending by category`
-   [ ] Implement daily spending series including zero-spend days.\
    Commit: `feat(analytics): build daily spending series`
-   [ ] Implement previous-month and next-month navigation.\
    Commit: `feat(ui): add dashboard month navigation`
-   [ ] Add summary cards for income, spending and balance.\
    Commit: `feat(ui): add dashboard summary cards`
-   [ ] Add category breakdown visualisation.\
    Commit: `feat(ui): add category spending breakdown`
-   [ ] Add daily spending trajectory visualisation.\
    Commit: `feat(ui): add daily spending chart`
-   [ ] Add savings and wants progress indicators.\
    Commit: `feat(ui): add savings and wants progress`
-   [ ] Test analytics against known transaction fixtures.\
    Commit: `test(analytics): cover monthly and daily reports`

**Done when:** Dashboard totals reconcile with transaction history and
month changes update every chart and summary correctly.

## Phase 08 --- Data tools and quality-of-life features

**Branch:** `phase/08-data-tools`

**Outcome:** Users can move, protect and maintain their local data.

-   [ ] Export transactions to CSV.\
    Commit: `feat(data): export transactions to CSV`
-   [ ] Import CSV with validation and a preview or dry-run step.\
    Commit: `feat(data): import transactions from CSV`
-   [ ] Add database backup.\
    Commit: `feat(data): add database backup`
-   [ ] Add restore with validation and a safety confirmation.\
    Commit: `feat(data): restore database backup`
-   [ ] Add recurring transaction support if the core transaction model
    is stable.\
    Commit: `feat(transactions): support recurring transactions`
-   [ ] Add search across notes and category names.\
    Commit: `feat(transactions): add transaction search`
-   [ ] Test import/export round-trips and backup/restore behaviour.\
    Commit: `test(data): cover import export and backups`

**Done when:** Users can export their records, back up the database and
recover from a backup without silently losing data.

## Phase 09 --- Polish, documentation and release

**Branch:** `phase/09-polish-and-release`

**Outcome:** A dependable first release suitable for a portfolio
demonstration.

-   [ ] Review keyboard navigation and shortcut consistency.\
    Commit: `refactor(ui): standardise keyboard interactions`
-   [ ] Improve empty states, validation messages and error handling.\
    Commit: `feat(ui): improve empty and error states`
-   [ ] Check small terminal sizes and panel resizing.\
    Commit: `fix(ui): improve responsive terminal layout`
-   [ ] Add representative demo data that is clearly separate from
    personal data.\
    Commit: `chore(demo): add sample finance dataset`
-   [ ] Document the database, business rules and application
    architecture.\
    Commit: `docs(architecture): document application design`
-   [ ] Document all commands and keyboard shortcuts.\
    Commit: `docs(usage): document application workflows`
-   [ ] Run the full test suite and fix regressions.\
    Commit: `test(release): verify complete application`
-   [ ] Add version information and release notes.\
    Commit: `chore(release): prepare first release`

**Done when:** Installation, usage, tests, backup guidance and known
limitations are documented, and the app works from a clean setup.

------------------------------------------------------------------------

## 7. UI guidance

Aim for a compact, keyboard-first layout inspired by the reference
image.

### Main navigation

-   Dashboard
-   Transactions
-   Budgets
-   Categories
-   Settings (can be added later)

### Dashboard content

-   Month selector.
-   Income, expense and balance summary.
-   Daily spending trajectory.
-   Category spending breakdown.
-   Savings target progress.
-   Wants budget progress.
-   Recent transactions.

### Visual conventions

-   Dark background with readable contrast.
-   Blue for selection and active navigation.
-   Green for positive balances and completed targets.
-   Amber/yellow for approaching budget limits.
-   Red for overspending and destructive warnings.
-   Use consistent spacing, borders and number formatting.
-   Do not rely on colour alone to communicate a status; include text or
    symbols.

### Keyboard conventions

Suggested initial shortcuts:

  Key   Action
  ----- ----------------------
  `1`   Dashboard
  `2`   Transactions
  `3`   Budgets
  `4`   Categories
  `A`   Add transaction
  `E`   Edit selected item
  `D`   Delete selected item
  `/`   Search
  `?`   Help
  `Q`   Quit

Avoid assigning shortcuts that conflict with normal text entry while an
input field is focused.

------------------------------------------------------------------------

## 8. Engineering practices for coding agents

When working on this repository:

1.  Read this file and the relevant existing code before making changes.
2.  Identify the current phase and work only on the requested task
    unless asked to plan or implement more.
3.  Prefer small, focused changes over large rewrites.
4.  Keep business logic in `services/`, not inside Textual event
    handlers or widget classes.
5.  Keep SQL access in the database layer or repositories; do not
    scatter raw SQL through screens.
6.  Use parameterised SQL for all user-provided values.
7.  Use integer paise for money and avoid `float` for financial
    calculations.
8.  Use database transactions for multi-row operations.
9.  Add or update tests for every business-rule change.
10. Do not silently change existing data formats or schema. If a schema
    change is needed, provide a migration or a safe, documented upgrade
    path.
11. Do not add personal financial data, real account details, secrets or
    local database files to the repository.
12. Do not claim a task is complete unless relevant tests or checks have
    actually been run.
13. If a requirement is ambiguous and affects financial correctness, ask
    for clarification or document the assumption before implementing it.
14. Update the README or relevant documentation when setup, behaviour or
    shortcuts change.

### Definition of done for each task

A task is complete when:

-   The requested behaviour is implemented.
-   Relevant validation and error cases are handled.
-   Tests are added or updated and pass.
-   Existing functionality has not regressed.
-   Documentation is updated where necessary.
-   The change is focused and can be described by one clear commit.

------------------------------------------------------------------------

## 9. First-release acceptance checklist

-   [ ] A fresh installation can initialise and open the local database.
-   [ ] Income and expenses can be created, listed, edited and deleted.
-   [ ] Transfers do not inflate income or expense totals.
-   [ ] Money calculations use integer paise.
-   [ ] Categories support parent-child relationships.
-   [ ] Categories can be classified as `must`, `need` or `want`.
-   [ ] Monthly budgets calculate actual, remaining and exceeded amounts
    correctly.
-   [ ] Savings targets are not double-counted as expenses.
-   [ ] Dashboard summaries reconcile with the underlying transactions.
-   [ ] Daily charts include days with no spending.
-   [ ] Data persists across application restarts.
-   [ ] Users can export data and create a backup.
-   [ ] The test suite passes.
-   [ ] README setup and usage instructions work from a clean checkout.

------------------------------------------------------------------------

## 10. Recommended first action

Start with **Phase 01 --- Project foundation**. Complete its tasks one
at a time, committing after each coherent change. Do not start building
the dashboard until the database and transaction calculations are
dependable.
