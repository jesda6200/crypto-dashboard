from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage import CryptoStore


class FakeCoinGeckoClient:
    def __init__(self, price_map):
        self.price_map = price_map

    def fetch_prices(self):
        return self.price_map


@pytest.fixture()
def sample_prices():
    fetched_at = "2026-03-29T18:00:00+00:00"
    return {
        "BTC": {"symbol": "BTC", "name": "Bitcoin", "price_usd": 70000.0, "change_24h": 2.4, "fetched_at": fetched_at},
        "ETH": {"symbol": "ETH", "name": "Ethereum", "price_usd": 3500.0, "change_24h": 1.1, "fetched_at": fetched_at},
        "SOL": {"symbol": "SOL", "name": "Solana", "price_usd": 180.0, "change_24h": 4.2, "fetched_at": fetched_at},
        "BNB": {"symbol": "BNB", "name": "BNB", "price_usd": 590.0, "change_24h": -0.5, "fetched_at": fetched_at},
        "ADA": {"symbol": "ADA", "name": "Cardano", "price_usd": 0.45, "change_24h": 3.0, "fetched_at": fetched_at},
    }


@pytest.fixture()
def app(tmp_path: Path, sample_prices):
    db_path = tmp_path / "crypto.sqlite3"
    return create_app(db_path=db_path, client=FakeCoinGeckoClient(sample_prices))


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def test_refresh_persists_prices_and_returns_snapshot(client):
    response = client.get("/api/refresh")
    assert response.status_code == 200
    data = response.json()
    assert len(data["prices"]) == 5
    assert data["prices"][0]["symbol"] == "BTC"
    assert data["prices"][0]["history"]


def test_threshold_creation_and_alert_trigger(client):
    set_threshold = client.post(
        "/api/thresholds",
        json={"symbol": "BTC", "lower_threshold": 71000, "upper_threshold": 75000, "enabled": True},
    )
    assert set_threshold.status_code == 200

    refresh = client.get("/api/refresh")
    assert refresh.status_code == 200

    alerts = client.get("/api/alerts").json()["alerts"]
    assert any(alert["symbol"] == "BTC" and alert["status"] == "open" and alert["alert_type"] == "below" for alert in alerts)


def test_history_and_thresholds_endpoints(client):
    client.get("/api/refresh")
    history = client.get("/api/history", params={"symbol": "ETH", "limit": 10})
    assert history.status_code == 200
    payload = history.json()
    assert payload["symbol"] == "ETH"
    assert len(payload["history"]) == 1

    thresholds = client.get("/api/thresholds")
    assert thresholds.status_code == 200
    assert thresholds.json()["thresholds"] == []


def test_store_init_and_threshold_validation(tmp_path: Path):
    store = CryptoStore(tmp_path / "store.sqlite3")
    store.init_db()
    store.upsert_threshold("ADA", 0.4, 0.6)
    row = store.get_threshold("ADA")
    assert row is not None
    assert row["symbol"] == "ADA"
