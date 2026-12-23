"""HTTP API и раздача интерфейса. Все суммы в API - целые копейки."""
import datetime as dt
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from . import db, ledger, reports, sync


@asynccontextmanager
async def lifespan(_: FastAPI):
    conn = db.connect()
    db.init(conn)
    conn.close()
    yield


app = FastAPI(title="EXPIM - управленческая аналитика", lifespan=lifespan)


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def get_filters(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    marketplace_id: int | None = None,
    product_id: int | None = None,
) -> reports.Filters:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Начало периода позже его конца")
    return reports.Filters(
        date_from.isoformat() if date_from else None,
        date_to.isoformat() if date_to else None,
        marketplace_id, product_id,
    )


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
Filters = Annotated[reports.Filters, Depends(get_filters)]
Quantity = Annotated[int, Field(gt=0, le=1_000_000)]
Kop = Annotated[int, Field(ge=0, le=10_000_000_000)]


class ReceiptIn(BaseModel):
    product_id: int | None = None
    new_product_name: Annotated[str, Field(max_length=100)] | None = None
    date: dt.date
    quantity: Quantity
    unit_cost: Kop

    @model_validator(mode="after")
    def one_product(self):
        if (self.product_id is None) == (self.new_product_name is None):
            raise ValueError("Выберите товар или укажите название нового")
        return self


class ExpensesIn(BaseModel):
    commission: Kop = 0
    logistics: Kop = 0
    ads: Kop = 0


class SaleIn(BaseModel):
    product_id: int
    marketplace_id: int
    date: dt.date
    quantity: Quantity
    unit_price: Kop
    expenses: ExpensesIn = ExpensesIn()


class SyncIn(BaseModel):
    mode: Literal["repeat", "corrections"]


@app.exception_handler(ledger.BusinessError)
def business_error(_: Request, error: ledger.BusinessError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/references")
def get_references(conn: Conn) -> dict:
    return {
        "products": [dict(r) for r in conn.execute("SELECT id, sku, name FROM products ORDER BY name")],
        "marketplaces": [dict(r) for r in conn.execute("SELECT id, code, name FROM marketplaces ORDER BY id")],
    }


@app.get("/api/dashboard")
def get_dashboard(conn: Conn, filters: Filters) -> dict:
    return reports.dashboard(conn, filters)


@app.get("/api/operations")
def get_operations(conn: Conn, filters: Filters) -> dict:
    return reports.operations(conn, filters)


@app.get("/api/receipts")
def get_receipts(conn: Conn, filters: Filters) -> list[dict]:
    return reports.receipts(conn, filters)


@app.get("/api/stock")
def get_stock(conn: Conn, filters: Filters) -> dict:
    return reports.stock(conn, filters)


@app.post("/api/receipts", status_code=201)
def post_receipt(conn: Conn, body: ReceiptIn) -> dict:
    with db.transaction(conn):
        product_id = body.product_id
        if product_id is None:
            product_id = ledger.create_product(conn, body.new_product_name)
        return {"id": ledger.add_receipt(conn, product_id, body.date.isoformat(), body.quantity, body.unit_cost)}


@app.post("/api/sales", status_code=201)
def post_sale(conn: Conn, body: SaleIn) -> dict:
    with db.transaction(conn):
        operation_id = ledger.add_sale(
            conn, body.product_id, body.marketplace_id, body.date.isoformat(),
            body.quantity, body.unit_price, body.expenses.model_dump(),
        )
    day = body.date.isoformat()
    found = reports.operations(conn, reports.Filters(day, day))["operations"]
    return next(op for op in found if op["id"] == operation_id)


@app.delete("/api/receipts/{receipt_id}", status_code=204)
def delete_receipt(conn: Conn, receipt_id: int) -> None:
    with db.transaction(conn):
        ledger.delete_receipt(conn, receipt_id)


@app.delete("/api/sales/{operation_id}", status_code=204)
def delete_sale(conn: Conn, operation_id: int) -> None:
    with db.transaction(conn):
        ledger.delete_sale(conn, operation_id)


@app.get("/api/sync")
def get_sync(conn: Conn) -> dict:
    return {"batch": sync.current_batch(conn), "last_batch": sync.LAST_BATCH, "runs": sync.history(conn)}


@app.post("/api/sync")
def post_sync(conn: Conn, body: SyncIn) -> dict:
    """repeat - тот же ответ площадок ещё раз; corrections - ответ с изменениями задним числом."""
    with db.transaction(conn):
        batch = sync.LAST_BATCH if body.mode == "corrections" else sync.current_batch(conn)
        sync.sync_all(conn, batch)
    return get_sync(conn)


@app.post("/api/reset", status_code=204)
def post_reset(conn: Conn) -> None:
    """Возвращает исходные данные задания."""
    db.reset(conn)


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
