"""Показатели на данных задания. Эталон посчитан вручную."""
import pytest

from app import db, ledger, reports
from app.reports import Filters


def figures(row):
    return row["revenue"], row["cogs"], row["expenses"], row["profit"], row["margin_pct"]


def test_task_totals(conn):
    assert figures(reports.totals(conn, Filters())) == (6900_00, 4000_00, 1290_00, 1610_00, 23.33)


def test_task_by_product_and_marketplace(conn):
    products = {r["name"]: figures(r) for r in reports.pnl(conn, Filters(), "product")}
    assert products == {
        "Товар А": (4500_00, 2800_00, 850_00, 850_00, 18.89),
        "Товар Б": (2400_00, 1200_00, 440_00, 760_00, 31.67),
    }
    marketplaces = {r["name"]: figures(r) for r in reports.pnl(conn, Filters(), "marketplace")}
    assert marketplaces == {
        "Ozon": (5400_00, 3000_00, 990_00, 1410_00, 26.11),
        "Wildberries": (1500_00, 1000_00, 300_00, 200_00, 13.33),
    }


def test_task_stock(conn):
    stock = reports.stock(conn, Filters())
    assert (stock["quantity"], stock["value"]) == (4, 2800_00)
    assert {p["product"]: (p["quantity"], p["value"]) for p in stock["products"]} == {
        "Товар А": (1, 1000_00), "Товар Б": (3, 1800_00),
    }


def test_period_filter_does_not_restart_fifo(conn):
    """За 06.12 себестоимость 1 000 ₽: партия по 800 ₽ уже израсходована 05.12, вне фильтра."""
    day = reports.totals(conn, Filters("2026-12-06", "2026-12-06"))
    assert figures(day) == (1500_00, 1000_00, 300_00, 200_00, 13.33)


def test_stock_is_shown_as_of_period_end(conn):
    assert reports.stock(conn, Filters(date_to="2026-12-05"))["value"] == 2 * 1000_00 + 5 * 600_00


def test_backdated_receipt_recalculates_later_sales(conn):
    ledger.add_receipt(conn, 1, "2026-11-30", 1, 500_00)
    # Продажи А забирают партии 500 + 800 + 1000 вместо 800 + 1000 + 1000
    assert reports.totals(conn, Filters())["cogs"] == 3500_00


def test_shortage_rolls_back_everything(conn):
    before = reports.totals(conn, Filters())
    with pytest.raises(ledger.BusinessError, match="Не хватает товара"):
        with db.transaction(conn):
            ledger.add_sale(conn, 1, 1, "2026-12-10", 2, 1500_00, {"commission": 300_00})
    assert reports.totals(conn, Filters()) == before


def test_backdated_sale_cannot_take_stock_from_later_sale(conn):
    ledger.add_sale(conn, 1, 1, "2026-12-10", 1, 1500_00, {})
    with pytest.raises(ledger.BusinessError, match="10.12.2026"):
        with db.transaction(conn):
            ledger.add_sale(conn, 1, 2, "2026-12-04", 1, 1500_00, {})


@pytest.mark.parametrize("filters", [
    Filters(), Filters("2026-12-06", "2026-12-07"), Filters(marketplace_id=1), Filters(product_id=1),
])
def test_breakdown_always_matches_totals(conn, filters):
    """Детализация сходится со сводкой, включая расход без привязки к продаже (новый модуль)."""
    conn.execute(
        "INSERT INTO finance_entries (marketplace_id, entry_date, expense_type, amount_kop)"
        " VALUES (1, '2026-12-07', 'storage', 5000)"
    )
    total, details = reports.totals(conn, filters), reports.operations(conn, filters)
    unlinked = sum(e["amount"] for e in details["unlinked_expenses"])
    for metric in ("revenue", "cogs"):
        assert sum(o[metric] for o in details["operations"]) == total[metric]
    assert sum(o["expenses"] for o in details["operations"]) + unlinked == total["expenses"]
    assert sum(o["profit"] for o in details["operations"]) - unlinked == total["profit"]
