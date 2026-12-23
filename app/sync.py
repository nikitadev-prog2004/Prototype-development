"""Загрузка операций площадок: сырые данные -> проверка -> upsert -> пересчёт -> сверка."""
import hashlib
import json
import sqlite3

from . import ledger, reports
from .marketplaces import ADAPTERS
from .marketplaces.base import MarketplaceOperation, to_kop

LAST_BATCH = 2
EXPENSE_NAMES = {"commission": "комиссия", "logistics": "логистика", "ads": "реклама"}


class RecordError(Exception):
    """Запись площадки нельзя принять. Остальные записи продолжают загружаться."""


def _rub(kop: int) -> str:
    text = f"{kop / 100:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")
    return f"{text} ₽"


def _save_raw(conn: sqlite3.Connection, marketplace_id: int, external_id: str, record: dict) -> None:
    payload = json.dumps(record, ensure_ascii=False, sort_keys=True, default=str)
    conn.execute(
        "INSERT OR IGNORE INTO raw_events (marketplace_id, external_id, payload_hash, payload) VALUES (?, ?, ?, ?)",
        (marketplace_id, external_id, hashlib.sha256(payload.encode()).hexdigest(), payload),
    )


def _find(conn: sqlite3.Connection, marketplace_id: int, external_id: str | None) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM sales_operations WHERE marketplace_id = ? AND external_id = ?", (marketplace_id, external_id)
    ).fetchone()


def _describe_changes(conn: sqlite3.Connection, old: sqlite3.Row, new: MarketplaceOperation) -> str:
    changes = []
    if old["op_date"] != new.date:
        changes.append(f"дата {ledger.ru_date(old['op_date'])} → {ledger.ru_date(new.date)}")
    if old["quantity"] != new.quantity:
        changes.append(f"количество {old['quantity']} → {new.quantity}")
    if old["unit_price_kop"] != new.unit_price:
        changes.append(f"цена {_rub(old['unit_price_kop'])} → {_rub(new.unit_price)}")
    before = {
        r["expense_type"]: r["amount_kop"]
        for r in conn.execute("SELECT * FROM finance_entries WHERE operation_id = ?", (old["id"],))
    }
    for code in sorted(before.keys() | new.expenses.keys()):
        was, now = before.get(code, 0), new.expenses.get(code, 0)
        if was != now:
            changes.append(f"{EXPENSE_NAMES.get(code, code)} {_rub(was)} → {_rub(now)}")
    return ", ".join(changes) or "изменены служебные поля"


def _validate(conn: sqlite3.Connection, marketplace_id: int, op: MarketplaceOperation, existing_id: int | None):
    """Возвращает (product_id, id исходной продажи) или бросает RecordError."""
    listing = conn.execute(
        "SELECT product_id FROM product_listings WHERE marketplace_id = ? AND external_sku = ?",
        (marketplace_id, op.external_sku),
    ).fetchone()
    if not listing:
        raise RecordError(f"артикул {op.external_sku} не сопоставлен с товаром")
    if op.quantity <= 0 or op.unit_price < 0:
        raise RecordError("некорректное количество или цена")

    if op.type == "sale":
        returned = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM sales_operations WHERE original_operation_id = ?", (existing_id,)
        ).fetchone()[0]
        if op.quantity < returned:
            raise RecordError("в продаже стало меньше единиц, чем уже возвращено")
        return listing["product_id"], None

    original = _find(conn, marketplace_id, op.original_external_id)
    if not original:
        raise RecordError("возврат без исходной продажи")
    if original["product_id"] != listing["product_id"] or op.date < original["op_date"]:
        raise RecordError("возврат не соответствует исходной продаже")
    returned = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM sales_operations WHERE original_operation_id = ? AND id IS NOT ?",
        (original["id"], existing_id),
    ).fetchone()[0]
    if returned + op.quantity > original["quantity"]:
        raise RecordError("возвращено больше, чем продано")
    return listing["product_id"], original["id"]


def _apply(conn: sqlite3.Connection, marketplace_id: int, op: MarketplaceOperation, touched: set[int]):
    """Upsert одной операции. Возвращает ('created'|'updated'|'unchanged', описание)."""
    existing = _find(conn, marketplace_id, op.external_id)
    if existing and existing["content_hash"] == op.content_hash():
        return "unchanged", None

    product_id, original_id = _validate(conn, marketplace_id, op, existing["id"] if existing else None)
    title = f"{'Продажа' if op.type == 'sale' else 'Возврат'} {op.external_id} от {ledger.ru_date(op.date)}"
    if existing:
        status, note = "updated", f"{title}: {_describe_changes(conn, existing, op)}"
        operation_id = existing["id"]
        touched.add(existing["product_id"])
        conn.execute(
            "UPDATE sales_operations SET product_id = ?, op_date = ?, quantity = ?, unit_price_kop = ?,"
            " original_operation_id = ?, content_hash = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (product_id, op.date, op.quantity, op.unit_price, original_id, op.content_hash(), operation_id),
        )
    else:
        status, note = "created", f"{title}: новая, {op.quantity} шт. × {_rub(op.unit_price)}"
        operation_id = conn.execute(
            "INSERT INTO sales_operations (op_type, marketplace_id, product_id, original_operation_id, op_date,"
            " quantity, unit_price_kop, source, external_id, content_hash) VALUES (?, ?, ?, ?, ?, ?, ?, 'api', ?, ?)",
            (op.type, marketplace_id, product_id, original_id, op.date, op.quantity, op.unit_price,
             op.external_id, op.content_hash()),
        ).lastrowid
    ledger.replace_expenses(conn, operation_id, op.expenses)
    touched.add(product_id)
    return status, note


def sync_marketplace(conn: sqlite3.Connection, code: str, batch: int, payload: dict | None = None) -> None:
    """Загружает один ответ площадки. payload передаётся в тестах вместо имитации API."""
    adapter = ADAPTERS[code]
    marketplace_id = conn.execute("SELECT id FROM marketplaces WHERE code = ?", (code,)).fetchone()["id"]
    payload = payload or adapter.fetch(batch)
    profit_before = reports.totals(conn, reports.Filters())["profit"]

    counts = {"created": 0, "updated": 0, "unchanged": 0}
    changes: list[str] = []
    errors: list[str] = []
    operations: list[MarketplaceOperation] = []
    for number, record in enumerate(adapter.records(payload), 1):
        try:
            operation = adapter.parse(record)
        except (KeyError, TypeError, ValueError, ArithmeticError) as error:
            _save_raw(conn, marketplace_id, f"unparsed:{number}", record)
            errors.append(f"Запись {number}: формат не распознан ({type(error).__name__}: {error})")
            continue
        _save_raw(conn, marketplace_id, operation.external_id, record)
        operations.append(operation)

    touched: set[int] = set()
    # Сначала продажи: возврат может прийти в ответе раньше своей продажи
    for operation in sorted(operations, key=lambda o: o.type == "return"):
        try:
            status, note = _apply(conn, marketplace_id, operation, touched)
        except RecordError as error:
            errors.append(f"Операция {operation.external_id}: {error}")
            continue
        counts[status] += 1
        if note:
            changes.append(note)
    for product_id in touched:
        ledger.recalculate(conn, product_id)

    actual = conn.execute(
        "SELECT COUNT(*) AS ops, COALESCE(SUM(CASE op_type WHEN 'sale' THEN 1 ELSE -1 END"
        " * quantity * unit_price_kop), 0) AS revenue"
        " FROM sales_operations WHERE marketplace_id = ? AND source = 'api'",
        (marketplace_id,),
    ).fetchone()
    conn.execute(
        "INSERT INTO sync_runs (marketplace_id, batch, created, updated, unchanged, failed, details, expected_ops,"
        " actual_ops, expected_revenue_kop, actual_revenue_kop, profit_before_kop, profit_after_kop)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (marketplace_id, batch, counts["created"], counts["updated"], counts["unchanged"], len(errors),
         json.dumps({"changes": changes, "errors": errors}, ensure_ascii=False),
         payload["control"]["operations"], actual["ops"], to_kop(payload["control"]["revenue"]), actual["revenue"],
         profit_before, reports.totals(conn, reports.Filters())["profit"]),
    )


def current_batch(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COALESCE(MAX(batch), 1) FROM sync_runs").fetchone()[0]


def sync_all(conn: sqlite3.Connection, batch: int) -> None:
    for code in ADAPTERS:
        sync_marketplace(conn, code, batch)


def history(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT s.*, m.name AS marketplace FROM sync_runs s JOIN marketplaces m ON m.id = s.marketplace_id"
        " ORDER BY s.id DESC LIMIT 30"
    )
    return [
        dict(r) | json.loads(r["details"]) | {
            "complete": r["expected_ops"] == r["actual_ops"] and r["expected_revenue_kop"] == r["actual_revenue_kop"]
        }
        for r in rows
    ]
