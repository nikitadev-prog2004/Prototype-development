"""Расчёт себестоимости методом FIFO.

Чистая функция без БД и HTTP: на вход партии и операции одного товара,
на выход - какая операция из какой партии сколько взяла.

Правила:
* склад общий для всех площадок, списание идёт в хронологическом порядке;
* продажа берёт товар только из партий с датой не позже даты продажи;
* в пределах одного дня порядок такой: поступления, продажи, возвраты;
* возврат кладёт товар обратно в ту партию, из которой он был продан, по её цене.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Lot:
    id: int
    date: str
    quantity: int
    unit_cost: int


@dataclass(frozen=True)
class Operation:
    id: int
    type: str  # 'sale' | 'return'
    date: str
    quantity: int
    original_id: int | None = None


@dataclass(frozen=True)
class Allocation:
    operation_id: int
    lot_id: int
    quantity: int  # минус = товар вернулся в партию
    unit_cost: int


def allocate(lots: list[Lot], operations: list[Operation]) -> tuple[list[Allocation], dict[int, int]]:
    """Возвращает (списания, {id операции: сколько единиц не покрыто партиями})."""
    lots = sorted(lots, key=lambda lot: (lot.date, lot.id))
    remaining = {lot.id: lot.quantity for lot in lots}
    cost = {lot.id: lot.unit_cost for lot in lots}
    taken: dict[int, list[list[int]]] = {}  # продажа -> [[партия, ещё не возвращено], ...]
    result: list[Allocation] = []
    uncovered: dict[int, int] = {}

    for op in sorted(operations, key=lambda o: (o.date, o.type == "return", o.id)):
        need = op.quantity
        if op.type == "sale":
            taken[op.id] = []
            for lot in lots:
                if need == 0 or lot.date > op.date:
                    break
                quantity = min(need, remaining[lot.id])
                if quantity:
                    remaining[lot.id] -= quantity
                    need -= quantity
                    taken[op.id].append([lot.id, quantity])
                    result.append(Allocation(op.id, lot.id, quantity, lot.unit_cost))
        else:
            # Первыми возвращаются единицы, списанные последними
            for entry in reversed(taken.get(op.original_id, [])):
                quantity = min(need, entry[1])
                if quantity:
                    entry[1] -= quantity
                    remaining[entry[0]] += quantity
                    need -= quantity
                    result.append(Allocation(op.id, entry[0], -quantity, cost[entry[0]]))
        if need:
            uncovered[op.id] = need

    return result, uncovered
