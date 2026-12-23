"""Ozon Seller API. Прообраз ответа - POST /v1/finance/accrual/by-day (структура упрощена).

Отдельного ключа возврата в примере нет, поэтому тип операции задан полем operation.
"""
from typing import Any

from .base import MarketplaceOperation, load_mock, to_kop


class OzonAdapter:
    code = "ozon"

    def fetch(self, batch: int) -> dict[str, Any]:
        return load_mock("ozon", batch)

    def records(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return payload["accruals"]

    def parse(self, record: dict[str, Any]) -> MarketplaceOperation:
        product = record["posting"]["product"]
        original = record.get("original_accrual_id")
        return MarketplaceOperation(
            external_id=str(record["accrual_id"]),
            type=record["operation"],
            date=record["date"],
            external_sku=str(product["sku"]),
            quantity=product["quantity"],
            unit_price=to_kop(product["seller_price"]),
            expenses={
                "commission": to_kop(product["commission"]),
                "logistics": to_kop(product["delivery"]),
                "ads": to_kop(product["advertising"]),
            },
            original_external_id=str(original) if original else None,
        )
