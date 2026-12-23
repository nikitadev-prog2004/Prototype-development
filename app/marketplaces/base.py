"""Контракт адаптера площадки: формат API заканчивается здесь, дальше - единая модель."""
import hashlib
import json
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

MOCKS = Path(__file__).parent.parent / "mocks"


@dataclass(frozen=True)
class MarketplaceOperation:
    """Операция в едином виде, одинаковом для всех площадок."""
    external_id: str
    type: str  # 'sale' | 'return'
    date: str
    external_sku: str
    quantity: int
    unit_price: int  # копейки
    expenses: dict[str, int] = field(default_factory=dict)  # копейки
    original_external_id: str | None = None

    def content_hash(self) -> str:
        data = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(data.encode()).hexdigest()


class MarketplaceAdapter(Protocol):
    code: str

    def fetch(self, batch: int) -> dict[str, Any]: ...
    def records(self, payload: dict[str, Any]) -> list[dict[str, Any]]: ...
    def parse(self, record: dict[str, Any]) -> MarketplaceOperation: ...


def load_mock(name: str, batch: int) -> dict[str, Any]:
    """Имитация HTTP-ответа. Дробные числа читаются как Decimal, без потери копеек."""
    text = (MOCKS / f"{name}_{batch}.json").read_text(encoding="utf-8")
    return json.loads(text, parse_float=Decimal)


def to_kop(value: Any) -> int:
    """Рубли (число или строка) -> целые копейки."""
    kop = Decimal(str(value)) * 100
    if kop != kop.to_integral_value():
        raise ValueError(f"сумма {value} содержит доли копейки")
    return int(kop)
