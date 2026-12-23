"""Чистая логика FIFO, без БД."""
from app.fifo import Lot, Operation, allocate

LOTS = [Lot(1, "2026-12-01", 1, 800), Lot(2, "2026-12-03", 3, 1000)]


def cogs(allocations, operation_id):
    return sum(a.quantity * a.unit_cost for a in allocations if a.operation_id == operation_id)


def test_sale_is_split_between_lots():
    allocations, uncovered = allocate(LOTS, [Operation(1, "sale", "2026-12-05", 2)])
    assert [(a.lot_id, a.quantity) for a in allocations] == [(1, 1), (2, 1)]
    assert cogs(allocations, 1) == 1800
    assert uncovered == {}


def test_order_depends_on_date_not_on_input_order():
    sales = [Operation(1, "sale", "2026-12-06", 1), Operation(2, "sale", "2026-12-05", 2)]
    allocations, _ = allocate(list(reversed(LOTS)), sales)
    assert cogs(allocations, 2) == 1800
    assert cogs(allocations, 1) == 1000


def test_sale_cannot_use_future_receipt():
    allocations, uncovered = allocate(LOTS, [Operation(1, "sale", "2026-12-02", 2)])
    assert cogs(allocations, 1) == 800
    assert uncovered == {1: 1}


def test_return_restores_original_lot_at_its_cost():
    operations = [
        Operation(1, "sale", "2026-12-05", 2),
        Operation(2, "return", "2026-12-06", 2, original_id=1),
        Operation(3, "sale", "2026-12-07", 1),
    ]
    allocations, uncovered = allocate(LOTS, operations)
    assert cogs(allocations, 2) == -1800
    assert cogs(allocations, 3) == 800  # вернувшаяся единица снова первая в очереди
    assert uncovered == {}


def test_partial_return_takes_last_consumed_units_first():
    operations = [
        Operation(1, "sale", "2026-12-05", 2),
        Operation(2, "return", "2026-12-06", 1, original_id=1),
        Operation(3, "return", "2026-12-07", 1, original_id=1),
    ]
    allocations, _ = allocate(LOTS, operations)
    assert cogs(allocations, 2) == -1000
    assert cogs(allocations, 3) == -800
