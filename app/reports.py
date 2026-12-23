"""Чтение отчётов. Весь расчёт - в SQL-файлах app/sql, здесь только сборка ответа."""
import sqlite3
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

SQL = Path(__file__).parent / "sql"
MAX_DAILY_POINTS = 31


@cache
def _sql(name: str) -> str:
    return (SQL / f"{name}.sql").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Filters:
    date_from: str | None = None
    date_to: str | None = None
    marketplace_id: int | None = None
    product_id: int | None = None


def _rows(conn: sqlite3.Connection, name: str, params: dict) -> list[dict]:
    return [dict(row) for row in conn.execute(_sql(name), params)]


def pnl(conn: sqlite3.Connection, filters: Filters, group_by: str) -> list[dict]:
    return _rows(conn, "pnl", {**asdict(filters), "group_by": group_by})


def totals(conn: sqlite3.Connection, filters: Filters) -> dict:
    rows = pnl(conn, filters, "total")
    if rows:
        return rows[0]
    return {"units": 0, "revenue": 0, "cogs": 0, "expenses": 0, "profit": 0, "margin_pct": None}


def stock(conn: sqlite3.Connection, filters: Filters) -> dict:
    """Остатки на конец периода. Склад общий, поэтому фильтр по площадке не применяется."""
    lots = _rows(conn, "stock", {"date_to": filters.date_to, "product_id": filters.product_id})
    products: dict[int, dict] = {}
    for lot in lots:
        item = products.setdefault(
            lot["product_id"],
            {"product_id": lot["product_id"], "product": lot["product"], "quantity": 0, "value": 0, "lots": []},
        )
        item["quantity"] += lot["remaining"]
        item["value"] += lot["value"]
        item["lots"].append(lot)
    return {
        "quantity": sum(p["quantity"] for p in products.values()),
        "value": sum(p["value"] for p in products.values()),
        "products": sorted(products.values(), key=lambda p: -p["value"]),
    }


def dashboard(conn: sqlite3.Connection, filters: Filters) -> dict:
    timeline, step = pnl(conn, filters, "day"), "day"
    if len(timeline) > MAX_DAILY_POINTS:
        timeline, step = pnl(conn, filters, "month"), "month"
    return {
        "total": totals(conn, filters),
        "by_product": pnl(conn, filters, "product"),
        "by_marketplace": pnl(conn, filters, "marketplace"),
        "timeline": timeline,
        "timeline_step": step,
        "expenses": _rows(conn, "expenses", asdict(filters)),
        "stock": stock(conn, filters),
        "uncovered_operations": sum(1 for op in _rows(conn, "operations", asdict(filters)) if op["uncovered_qty"]),
    }


def operations(conn: sqlite3.Connection, filters: Filters) -> dict:
    """Операции с полной расшифровкой + расходы, не привязанные к продажам.

    Сумма по этому списку всегда равна показателям сводки за те же фильтры.
    """
    ops = _rows(conn, "operations", asdict(filters))
    by_id = {op["id"]: op | {"allocations": [], "expense_items": []} for op in ops}

    # Дочерние строки читаются двумя запросами, а не по запросу на каждую операцию
    for row in conn.execute(
        "SELECT a.operation_id, a.receipt_id, a.quantity, a.unit_cost_kop AS unit_cost, r.receipt_date"
        " FROM fifo_allocations a JOIN receipts r ON r.id = a.receipt_id ORDER BY r.receipt_date, r.id"
    ):
        if row["operation_id"] in by_id:
            by_id[row["operation_id"]]["allocations"].append(dict(row))

    unlinked = []
    for row in conn.execute(
        "SELECT f.*, t.name, m.name AS marketplace, p.name AS product"
        " FROM finance_entries f JOIN expense_types t ON t.code = f.expense_type"
        " LEFT JOIN marketplaces m ON m.id = f.marketplace_id LEFT JOIN products p ON p.id = f.product_id"
        " ORDER BY f.id"
    ):
        if row["operation_id"] in by_id:
            by_id[row["operation_id"]]["expense_items"].append(
                {"type": row["expense_type"], "name": row["name"], "amount": row["amount_kop"]}
            )
        elif row["operation_id"] is None and _matches(row, filters):
            unlinked.append({
                "date": row["entry_date"], "marketplace": row["marketplace"], "product": row["product"],
                "name": row["name"], "amount": row["amount_kop"],
            })

    for op in by_id.values():
        sign = 1 if op["op_type"] == "sale" else -1
        op["revenue"] = sign * op["quantity"] * op["unit_price"]
        op["cogs"] = sum(a["quantity"] * a["unit_cost"] for a in op["allocations"])
        op["expenses"] = sum(e["amount"] for e in op["expense_items"])
        op["profit"] = op["revenue"] - op["cogs"] - op["expenses"]
    return {"operations": list(by_id.values()), "unlinked_expenses": unlinked}


def _matches(row: sqlite3.Row, f: Filters) -> bool:
    return (
        (f.date_from is None or row["entry_date"] >= f.date_from)
        and (f.date_to is None or row["entry_date"] <= f.date_to)
        and (f.marketplace_id is None or row["marketplace_id"] == f.marketplace_id)
        and (f.product_id is None or row["product_id"] == f.product_id)
    )


def receipts(conn: sqlite3.Connection, filters: Filters) -> list[dict]:
    """Поступления периода; остаток партии - на конец периода."""
    lots = _rows(conn, "stock", {"date_to": filters.date_to, "product_id": filters.product_id})
    lots = [lot for lot in lots if filters.date_from is None or lot["receipt_date"] >= filters.date_from]
    return sorted(lots, key=lambda lot: (lot["receipt_date"], lot["receipt_id"]), reverse=True)
