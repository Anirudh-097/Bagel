-- Bagel SQLite schema.
-- Money is stored as positive integer paise in transactions and budgets.
-- Dates use ISO-8601 (YYYY-MM-DD) and budget months use YYYY-MM.

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    kind TEXT NOT NULL DEFAULT 'cash'
        CHECK (kind IN ('cash', 'bank', 'credit', 'wallet', 'other')),
    opening_balance_paise INTEGER NOT NULL DEFAULT 0,
    is_archived INTEGER NOT NULL DEFAULT 0
        CHECK (is_archived IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_accounts_name
    ON accounts (name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    parent_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
    nature TEXT NOT NULL CHECK (nature IN ('must', 'need', 'want')),
    is_archived INTEGER NOT NULL DEFAULT 0
        CHECK (is_archived IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (parent_id IS NULL OR parent_id <> id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_root_name
    ON categories (name COLLATE NOCASE)
    WHERE parent_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_child_name
    ON categories (parent_id, name COLLATE NOCASE)
    WHERE parent_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_categories_parent_id
    ON categories (parent_id);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts (id) ON DELETE RESTRICT,
    category_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
    type TEXT NOT NULL CHECK (type IN ('income', 'expense', 'transfer')),
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    occurred_on TEXT NOT NULL CHECK (
        occurred_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
        AND date(occurred_on) IS NOT NULL
        AND date(occurred_on) = occurred_on
    ),
    transfer_account_id INTEGER REFERENCES accounts (id) ON DELETE RESTRICT,
    nature_override TEXT CHECK (
        nature_override IS NULL OR nature_override IN ('must', 'need', 'want')
    ),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (type <> 'expense' OR category_id IS NOT NULL),
    CHECK (
        (
            type = 'transfer'
            AND transfer_account_id IS NOT NULL
            AND transfer_account_id <> account_id
            AND category_id IS NULL
            AND nature_override IS NULL
        )
        OR (type <> 'transfer' AND transfer_account_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_transactions_occurred_on
    ON transactions (occurred_on);

CREATE INDEX IF NOT EXISTS idx_transactions_account_id
    ON transactions (account_id);

CREATE INDEX IF NOT EXISTS idx_transactions_category_id
    ON transactions (category_id);

CREATE INDEX IF NOT EXISTS idx_transactions_type
    ON transactions (type);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL CHECK (
        month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
        AND substr(month, 6, 2) BETWEEN '01' AND '12'
    ),
    category_id INTEGER REFERENCES categories (id) ON DELETE RESTRICT,
    amount_paise INTEGER CHECK (amount_paise IS NULL OR amount_paise > 0),
    percentage_bps INTEGER CHECK (
        percentage_bps IS NULL
        OR (percentage_bps BETWEEN 1 AND 10000)
    ),
    kind TEXT NOT NULL DEFAULT 'spending'
        CHECK (kind IN ('spending', 'savings')),
    include_descendants INTEGER NOT NULL DEFAULT 0
        CHECK (include_descendants IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (kind <> 'spending' OR category_id IS NOT NULL),
    CHECK (
        kind <> 'savings'
        OR (category_id IS NULL AND include_descendants = 0)
    ),
    CHECK (
        (amount_paise IS NOT NULL AND percentage_bps IS NULL)
        OR (amount_paise IS NULL AND percentage_bps IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_budgets_category_month
    ON budgets (month, category_id)
    WHERE category_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_budgets_savings_month
    ON budgets (month)
    WHERE kind = 'savings';

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY CHECK (length(trim(key)) > 0),
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
