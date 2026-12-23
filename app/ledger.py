"""Запись фактов (поступления, продажи) и пересчёт расчётного слоя.

Функции работают внутри транзакции вызывающего кода: при ошибке откатывается всё.
"""
import sqlite3

from .fifo import Lot, Operation, allocate


class BusinessError(Exception):
    """Нарушено бизнес-правило; текст показывается пользователю."""


def ru_date(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{day}.{month}.{year}"


def recalculate(conn: sqlite3.Connection, product_id: int) -> None:
    """Полностью пересчитывает FIFO товара. Повторный вызов даёт тот же результат."""
    lots = [
        Lot(r["id"], r["receipt_date"], r["quantity"], r["unit_cost_kop"])
        for r in conn.execute("SELECT * FROM receipts WHERE product_id = ?", (product_id,))
    ]
    operations = [
        Operation(r["id"], r["op_type"], r["op_date"], r["quantity"], r["original_operation_id"])
        for r in conn.execute("SELECT * FROM sales_operations WHERE product_id = ?", (product_id,))
    ]
    allocations, uncovered = allocate(lots, operations)

    conn.execute(
        "DELETE FROM fifo_allocations WHERE operation_id IN"
        " (SELECT id FROM sales_operations WHERE product_id = ?)",
        (product_id,),
    )
    conn.executemany(
        "INSERT INTO fifo_allocations (operation_id, receipt_id, quantity, unit_cost_kop) VALUES (?, ?, ?, ?)",
        [(a.operation_id, a.lot_id, a.quantity, a.unit_cost) for a in allocations],
    )
    conn.executemany(
        "UPDATE sales_operations SET uncovered_qty = ? WHERE id = ?",
        [(uncovered.get(op.id, 0), op.id) for op in operations],
    )


def _recalculate_strict(conn: sqlite3.Connection, product_id: int) -> None:
    """Пересчёт для ручных действий: запрещает создавать новую нехватку товара."""
    query = "SELECT id, uncovered_qty FROM sales_operations WHERE product_id = ?"
    before = {r["id"]: r["uncovered_qty"] for r in conn.execute(query, (product_id,))}
    recalculate(conn, product_id)
    for row in conn.execute(
        "SELECT o.*, m.name AS marketplace FROM sales_operations o"
        " JOIN marketplaces m ON m.id = o.marketplace_id"
        " WHERE product_id = ? AND uncovered_qty > 0 ORDER BY op_date, o.id",
        (product_id,),
    ):
        if row["uncovered_qty"] > before.get(row["id"], 0):
            raise BusinessError(
                f"Не хватает товара: продаже {row['marketplace']} от {ru_date(row['op_date'])}"
                f" нужно {row['quantity']} шт., не хватает {row['uncovered_qty']} шт."
                " Проверьте количество и дату или сначала внесите поступление."
            )


def _require(conn: sqlite3.Connection, table: str, row_id: int, label: str) -> None:
    if not conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone():
        raise BusinessError(f"{label} не найден(а)")


def create_product(conn: sqlite3.Connection, name: str) -> int:
    name = " ".join(name.split())
    if not name:
        raise BusinessError("Укажите название товара")
    # Сравнение в Python: LOWER() в SQLite не понимает кириллицу
    if any(r["name"].casefold() == name.casefold() for r in conn.execute("SELECT name FROM products")):
        raise BusinessError(f"Товар «{name}» уже есть - выберите его из списка")
    next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM products").fetchone()[0]
    conn.execute("INSERT INTO products (id, sku, name) VALUES (?, ?, ?)", (next_id, f"SKU-{next_id:03d}", name))
    return next_id


def add_receipt(conn: sqlite3.Connection, product_id: int, date: str, quantity: int, unit_cost: int) -> int:
    _require(conn, "products", product_id, "Товар")
    receipt_id = conn.execute(
        "INSERT INTO receipts (product_id, receipt_date, quantity, unit_cost_kop) VALUES (?, ?, ?, ?)",
        (product_id, date, quantity, unit_cost),
    ).lastrowid
    recalculate(conn, product_id)
    return receipt_id


def replace_expenses(conn: sqlite3.Connection, operation_id: int, expenses: dict[str, int]) -> None:
    conn.execute("DELETE FROM finance_entries WHERE operation_id = ?", (operation_id,))
    conn.executemany(
        "INSERT INTO finance_entries (operation_id, marketplace_id, product_id, entry_date, expense_type, amount_kop)"
        " SELECT id, marketplace_id, product_id, op_date, ?, ? FROM sales_operations WHERE id = ?",
        [(code, amount, operation_id) for code, amount in expenses.items() if amount],
    )


def add_sale(
    conn: sqlite3.Connection, product_id: int, marketplace_id: int, date: str,
    quantity: int, unit_price: int, expenses: dict[str, int],
) -> int:
    _require(conn, "products", product_id, "Товар")
    _require(conn, "marketplaces", marketplace_id, "Площадка")
    operation_id = conn.execute(
        "INSERT INTO sales_operations (op_type, marketplace_id, product_id, op_date, quantity, unit_price_kop, source)"
        " VALUES ('sale', ?, ?, ?, ?, ?, 'manual')",
        (marketplace_id, product_id, date, quantity, unit_price),
    ).lastrowid
    replace_expenses(conn, operation_id, expenses)
    _recalculate_strict(conn, product_id)
    return operation_id


def delete_receipt(conn: sqlite3.Connection, receipt_id: int) -> None:
    row = conn.execute("SELECT product_id FROM receipts WHERE id = ?", (receipt_id,)).fetchone()
    if not row:
        raise BusinessError("Поступление не найдено")
    conn.execute("DELETE FROM fifo_allocations WHERE receipt_id = ?", (receipt_id,))
    conn.execute("DELETE FROM receipts WHERE id = ?", (receipt_id,))
    _recalculate_strict(conn, row["product_id"])


def delete_sale(conn: sqlite3.Connection, operation_id: int) -> None:
    row = conn.execute("SELECT product_id, source FROM sales_operations WHERE id = ?", (operation_id,)).fetchone()
    if not row:
        raise BusinessError("Продажа не найдена")
    if row["source"] == "api":
        raise BusinessError("Операция загружена с площадки: удалить можно только введённые вручную")
    conn.execute("DELETE FROM sales_operations WHERE id = ?", (operation_id,))
    _recalculate_strict(conn, row["product_id"])
