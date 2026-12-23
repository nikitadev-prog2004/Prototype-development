"""Подключение к SQLite, создание схемы и исходные данные тестового задания."""
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import ledger, sync

ROOT = Path(__file__).parent
DEFAULT_PATH = ROOT.parent / "data" / "expim.db"

# Порядок удаления учитывает внешние ключи
TABLES = (
    "sync_runs", "raw_events", "fifo_allocations", "finance_entries", "sales_operations", "receipts",
    "product_listings", "products", "marketplaces", "expense_types",
)


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    path = path or os.environ.get("EXPIM_DB") or DEFAULT_PATH
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # Транзакциями управляет transaction(); соединение живёт в пределах одного запроса
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Факт и пересчёт показателей сохраняются вместе или не сохраняются совсем."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def init(conn: sqlite3.Connection) -> None:
    conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM marketplaces").fetchone():
            _seed(conn)


def reset(conn: sqlite3.Connection) -> None:
    with transaction(conn):
        conn.execute("PRAGMA defer_foreign_keys = ON")
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        _seed(conn)


def _seed(conn: sqlite3.Connection) -> None:
    """Данные из задания. Год не указан, принят 2026. Продажи приходят через имитацию API."""
    conn.executemany("INSERT INTO marketplaces VALUES (?, ?, ?)", [(1, "ozon", "Ozon"), (2, "wb", "Wildberries")])
    conn.executemany(
        "INSERT INTO expense_types VALUES (?, ?)",
        [("commission", "Комиссия"), ("logistics", "Логистика"), ("ads", "Реклама"), ("storage", "Хранение"),
         ("other", "Прочее")],
    )
    conn.executemany("INSERT INTO products VALUES (?, ?, ?)", [(1, "SKU-001", "Товар А"), (2, "SKU-002", "Товар Б")])
    conn.executemany(
        "INSERT INTO product_listings (product_id, marketplace_id, external_sku) VALUES (?, ?, ?)",
        [(1, 1, "1500100"), (1, 2, "84512001"), (2, 1, "1500200")],
    )
    for product_id, date, quantity, cost in [
        (1, "2026-12-01", 1, 800_00),
        (1, "2026-12-03", 3, 1000_00),
        (2, "2026-12-04", 5, 600_00),
    ]:
        ledger.add_receipt(conn, product_id, date, quantity, cost)
    sync.sync_all(conn, batch=1)
