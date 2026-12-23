"""Сценарии пользователя через HTTP."""

SALE = {"product_id": 1, "marketplace_id": 2, "date": "2026-12-10", "quantity": 1, "unit_price": 160000,
        "expenses": {"commission": 16000, "logistics": 5000, "ads": 0}}


def profit(client, **params):
    return client.get("/api/dashboard", params=params).json()["total"]["profit"]


def test_add_and_delete_sale_recalculates(client):
    response = client.post("/api/sales", json=SALE)
    assert response.status_code == 201
    assert (response.json()["cogs"], response.json()["profit"]) == (100000, 39000)
    assert profit(client) == 161000 + 39000
    assert client.delete(f"/api/sales/{response.json()['id']}").status_code == 204
    assert profit(client) == 161000


def test_shortage_returns_readable_error(client):
    response = client.post("/api/sales", json=SALE | {"quantity": 99})
    assert response.status_code == 409
    assert "Не хватает товара" in response.json()["detail"]
    assert profit(client) == 161000


def test_receipt_with_new_product(client):
    body = {"new_product_name": "Товар В", "date": "2026-12-09", "quantity": 2, "unit_cost": 30000}
    assert client.post("/api/receipts", json=body).status_code == 201
    assert client.get("/api/stock").json()["value"] == 280000 + 60000
    assert client.post("/api/receipts", json=body | {"new_product_name": "товар в"}).status_code == 409


def test_used_receipt_and_api_sale_cannot_be_deleted(client):
    # Без партии из 3 шт. продажам не хватит товара
    assert client.delete("/api/receipts/2").status_code == 409
    assert client.delete("/api/sales/1").status_code == 409


def test_input_validation(client):
    for change in ({"quantity": 0}, {"unit_price": -1}, {"date": "2026-13-40"}):
        assert client.post("/api/sales", json=SALE | change).status_code == 422
    assert client.get("/api/dashboard", params={"date_from": "2026-12-09", "date_to": "2026-12-01"}).status_code == 422


def test_empty_period(client):
    data = client.get("/api/dashboard", params={"date_from": "2027-01-01"}).json()
    assert data["total"]["revenue"] == 0
    assert data["total"]["margin_pct"] is None


def test_interface_is_served(client):
    assert "EXPIM" in client.get("/").text
