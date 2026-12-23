"""Wildberries API. Прообраз ответа - POST /api/finance/v1/sales-reports/detailed (структура упрощена).

Особенности: суммы приходят строками; продажа и её возврат имеют общий srid,
поэтому ключ операции = srid + тип документа. rrdId (номер строки отчёта) ключом
не служит: при переиздании отчёта у той же операции он может быть другим.
"""
from typing import Any

from .base import MarketplaceOperation, load_mock, to_kop

DOC_TYPES = {"Продажа": "sale", "Возврат": "return"}


class WildberriesAdapter:
    code = "wb"

    def fetch(self, batch: int) -> dict[str, Any]:
        return load_mock("wb", batch)

    def records(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return payload["rows"]

    def parse(self, record: dict[str, Any]) -> MarketplaceOperation:
        op_type = DOC_TYPES[record["docTypeName"]]
        return MarketplaceOperation(
            external_id=f"{record['srid']}:{op_type}",
            type=op_type,
            date=record["saleDt"][:10],
            external_sku=str(record["nmId"]),
            quantity=record["quantity"],
            unit_price=to_kop(record["retailPriceWithDisc"]),
            expenses={
                "commission": to_kop(record["ppvzSalesCommission"]),
                "logistics": to_kop(record["deliveryAmount"]),
                "ads": to_kop(record["advertisingAmount"]),
            },
            original_external_id=f"{record['srid']}:sale" if op_type == "return" else None,
        )
