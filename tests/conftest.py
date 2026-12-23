import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture
def conn():
    """База в памяти с исходными данными задания."""
    connection = db.connect(":memory:")
    db.init(connection)
    yield connection
    connection.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPIM_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client
