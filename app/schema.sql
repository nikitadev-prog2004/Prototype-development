-- EXPIM: структура БД. Эту же схему использует прототип (SQLite).
-- Деньги хранятся целым числом копеек (*_kop), даты - ISO-строками YYYY-MM-DD.

-- ───────────── Справочники ─────────────
CREATE TABLE IF NOT EXISTS products (
    id   INTEGER PRIMARY KEY,
    sku  TEXT NOT NULL UNIQUE,              -- внутренний артикул, единый для всех модулей
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS marketplaces (
    id   INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,              -- ozon, wb
    name TEXT NOT NULL
);

-- Один товар - разные идентификаторы на разных площадках
CREATE TABLE IF NOT EXISTS product_listings (
    id             INTEGER PRIMARY KEY,
    product_id     INTEGER NOT NULL REFERENCES products(id),
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    external_sku   TEXT NOT NULL,           -- sku в Ozon, nmId в Wildberries
    UNIQUE (marketplace_id, external_sku)
);

CREATE TABLE IF NOT EXISTS expense_types (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

-- ───────────── Первичные факты ─────────────
-- Поступление = партия FIFO
CREATE TABLE IF NOT EXISTS receipts (
    id            INTEGER PRIMARY KEY,
    product_id    INTEGER NOT NULL REFERENCES products(id),
    receipt_date  TEXT    NOT NULL CHECK (receipt_date = date(receipt_date)),
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost_kop INTEGER NOT NULL CHECK (unit_cost_kop >= 0),
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Продажи и возвраты. Возврат ссылается на исходную продажу.
CREATE TABLE IF NOT EXISTS sales_operations (
    id                    INTEGER PRIMARY KEY,
    op_type               TEXT    NOT NULL CHECK (op_type IN ('sale', 'return')),
    marketplace_id        INTEGER NOT NULL REFERENCES marketplaces(id),
    product_id            INTEGER NOT NULL REFERENCES products(id),
    original_operation_id INTEGER REFERENCES sales_operations(id),
    op_date               TEXT    NOT NULL CHECK (op_date = date(op_date)),
    quantity              INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_kop        INTEGER NOT NULL CHECK (unit_price_kop >= 0),
    source                TEXT    NOT NULL CHECK (source IN ('manual', 'api')),
    external_id           TEXT,             -- ключ идемпотентности; NULL у ручного ввода
    content_hash          TEXT,             -- отпечаток данных площадки: изменились или нет
    uncovered_qty         INTEGER NOT NULL DEFAULT 0, -- сколько единиц не покрыто партиями
    created_at            TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (marketplace_id, external_id),
    CHECK ((op_type = 'return') = (original_operation_id IS NOT NULL)),
    CHECK ((source = 'api') = (external_id IS NOT NULL))
);

-- Финансовые операции. operation_id = NULL - расход без привязки к продаже (например, хранение).
-- Плюс - расход, минус - компенсация (площадка вернула комиссию).
CREATE TABLE IF NOT EXISTS finance_entries (
    id             INTEGER PRIMARY KEY,
    operation_id   INTEGER REFERENCES sales_operations(id) ON DELETE CASCADE,
    marketplace_id INTEGER REFERENCES marketplaces(id),
    product_id     INTEGER REFERENCES products(id),
    entry_date     TEXT    NOT NULL CHECK (entry_date = date(entry_date)),
    expense_type   TEXT    NOT NULL REFERENCES expense_types(code),
    amount_kop     INTEGER NOT NULL
);

-- ───────────── Расчётный слой (всегда можно пересчитать из фактов) ─────────────
-- Какая операция из какой партии сколько взяла. Возврат - строка с минусом.
CREATE TABLE IF NOT EXISTS fifo_allocations (
    operation_id  INTEGER NOT NULL REFERENCES sales_operations(id) ON DELETE CASCADE,
    receipt_id    INTEGER NOT NULL REFERENCES receipts(id),
    quantity      INTEGER NOT NULL CHECK (quantity <> 0),
    unit_cost_kop INTEGER NOT NULL,
    PRIMARY KEY (operation_id, receipt_id)
);

-- ───────────── Интеграции ─────────────
-- Сырые ответы API: каждая новая версия записи сохраняется отдельно
CREATE TABLE IF NOT EXISTS raw_events (
    id             INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    external_id    TEXT NOT NULL,
    payload_hash   TEXT NOT NULL,
    payload        TEXT NOT NULL,
    received_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (marketplace_id, external_id, payload_hash)
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id                   INTEGER PRIMARY KEY,
    marketplace_id       INTEGER NOT NULL REFERENCES marketplaces(id),
    batch                INTEGER NOT NULL,
    started_at           TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created              INTEGER NOT NULL,
    updated              INTEGER NOT NULL,
    unchanged            INTEGER NOT NULL,
    failed               INTEGER NOT NULL,
    details              TEXT    NOT NULL,   -- JSON: что изменилось и что не загрузилось
    expected_ops         INTEGER NOT NULL,   -- контрольные цифры площадки
    actual_ops           INTEGER NOT NULL,   -- то же самое по нашей БД
    expected_revenue_kop INTEGER NOT NULL,
    actual_revenue_kop   INTEGER NOT NULL,
    profit_before_kop    INTEGER NOT NULL,
    profit_after_kop     INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_receipts_fifo   ON receipts (product_id, receipt_date, id);
CREATE INDEX IF NOT EXISTS ix_ops_fifo        ON sales_operations (product_id, op_date, id);
CREATE INDEX IF NOT EXISTS ix_ops_date        ON sales_operations (op_date);
CREATE INDEX IF NOT EXISTS ix_ops_original    ON sales_operations (original_operation_id);
CREATE INDEX IF NOT EXISTS ix_finance_date    ON finance_entries (entry_date);
CREATE INDEX IF NOT EXISTS ix_finance_op      ON finance_entries (operation_id);
CREATE INDEX IF NOT EXISTS ix_alloc_receipt   ON fifo_allocations (receipt_id);

-- ───────────── Единая лента P&L ─────────────
-- Любой финансовый показатель = сумма строк этой ленты, поэтому итог всегда
-- раскладывается до операций. Новый модуль добавляет сюда свои строки.
DROP VIEW IF EXISTS v_pnl_lines;
CREATE VIEW v_pnl_lines AS
SELECT op_date AS entry_date, marketplace_id, product_id, id AS operation_id,
       'revenue' AS metric, NULL AS expense_type,
       CASE op_type WHEN 'sale' THEN quantity ELSE -quantity END AS units,
       CASE op_type WHEN 'sale' THEN quantity ELSE -quantity END * unit_price_kop AS amount_kop
  FROM sales_operations
UNION ALL
SELECT o.op_date, o.marketplace_id, o.product_id, o.id,
       'cogs', NULL, 0, a.quantity * a.unit_cost_kop
  FROM fifo_allocations a
  JOIN sales_operations o ON o.id = a.operation_id
UNION ALL
SELECT entry_date, marketplace_id, product_id, operation_id,
       'expense', expense_type, 0, amount_kop
  FROM finance_entries;
