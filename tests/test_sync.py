"""Загрузка с площадок: повторы, корректировки задним числом, ошибочные записи."""
from app import db, ledger, reports, sync
from app.reports import Filters


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_repeated_sync_changes_nothing(conn):
    before = [tuple(r) for r in conn.execute("SELECT * FROM v_pnl_lines")]
    raw = count(conn, "raw_events")
    sync.sync_all(conn, 1)
    assert [tuple(r) for r in conn.execute("SELECT * FROM v_pnl_lines")] == before
    assert count(conn, "raw_events") == raw
    assert all((r["created"], r["updated"]) == (0, 0) for r in sync.history(conn)[:2])


def test_backdated_corrections(conn):
    """Опоздавшая продажа 04.12, новая комиссия 05.12 и возврат 08.12."""
    sync.sync_all(conn, 2)
    total = reports.totals(conn, Filters())
    assert (total["revenue"], total["cogs"], total["expenses"], total["profit"]) == (
        6800_00, 4000_00, 1410_00, 1390_00)
    # Партию по 800 ₽ теперь забирает продажа 04.12, а продажа 05.12 дорожает до 2 000 ₽
    assert reports.totals(conn, Filters("2026-12-05", "2026-12-05"))["cogs"] == 2000_00
    assert reports.stock(conn, Filters())["value"] == 2800_00
    assert all(r["complete"] for r in sync.history(conn))


def wb_row(**changes):
    return {
        "rrdId": 1, "srid": "x-1", "docTypeName": "Продажа", "saleDt": "2026-12-09T10:00:00+03:00",
        "nmId": 84512001, "quantity": 1, "retailPriceWithDisc": "1500.00", "ppvzSalesCommission": "150.00",
        "deliveryAmount": "50.00", "advertisingAmount": "0.00",
    } | changes


def test_bad_records_are_isolated_and_reported(conn):
    rows = [
        wb_row(srid="ok"),
        wb_row(srid="unknown-sku", nmId=1),
        wb_row(srid="no-sale", docTypeName="Возврат"),
        {"srid": "broken"},
    ]
    payload = {"rows": rows, "control": {"operations": 5, "revenue": "4500.00"}}
    sync.sync_marketplace(conn, "wb", 1, payload)
    run = sync.history(conn)[0]
    assert (run["created"], run["failed"], run["complete"]) == (1, 3, False)
    assert len(run["errors"]) == 3


def test_marketplace_fact_without_stock_is_kept_and_flagged(conn):
    """Продажу площадки нельзя отклонить: она уже произошла. Нехватка закупок помечается."""
    payload = {"rows": [wb_row(quantity=3)], "control": {"operations": 2, "revenue": "6000.00"}}
    sync.sync_marketplace(conn, "wb", 1, payload)
    assert reports.dashboard(conn, Filters())["uncovered_operations"] == 1
    ledger.add_receipt(conn, 1, "2026-12-08", 2, 1100_00)
    assert reports.dashboard(conn, Filters())["uncovered_operations"] == 0


def test_reset_restores_task_data(conn):
    sync.sync_all(conn, 2)
    db.reset(conn)
    assert reports.totals(conn, Filters())["profit"] == 1610_00
