from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .coingecko import COINGECKO_IDS, CoinGeckoClient
from .storage import CryptoStore, SYMBOLS

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB_PATH = BASE_DIR / "crypto-dashboard.sqlite3"


class ThresholdInput(BaseModel):
    symbol: str = Field(min_length=3, max_length=10)
    lower_threshold: float | None = None
    upper_threshold: float | None = None
    enabled: bool = True


def create_app(db_path: str | Path | None = None, client: CoinGeckoClient | None = None) -> FastAPI:
    store = CryptoStore(db_path or DEFAULT_DB_PATH)
    coin_client = client or CoinGeckoClient()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.init_db()
        yield

    app = FastAPI(title="crypto-dashboard", version="0.1.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    templates = Jinja2Templates(directory=TEMPLATES_DIR)
    app.state.store = store
    app.state.coin_client = coin_client

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> Any:
        return templates.TemplateResponse(
            "index.html",
            {
                "request": request,
                "symbols": list(SYMBOLS),
                "coin_ids": COINGECKO_IDS,
            },
        )

    @app.get("/api/refresh")
    def refresh() -> dict[str, Any]:
        snapshot = coin_client.fetch_prices()
        if not snapshot:
            raise HTTPException(status_code=502, detail="CoinGecko returned no prices")
        store.save_snapshot(snapshot)
        return store.latest_snapshot()

    @app.get("/api/prices")
    def prices(refresh_data: bool = Query(default=False, alias="refresh")) -> dict[str, Any]:
        if refresh_data:
            return refresh()
        return store.latest_snapshot()

    @app.get("/api/history")
    def history(
        symbol: str = Query(..., min_length=3, max_length=10),
        limit: int = Query(default=120, ge=1, le=500),
    ) -> dict[str, Any]:
        symbol = symbol.upper()
        if symbol not in SYMBOLS:
            raise HTTPException(status_code=400, detail=f"Unsupported symbol: {symbol}")
        return {"symbol": symbol, "history": store.get_recent_prices(symbol, limit)}

    @app.get("/api/alerts")
    def alerts() -> dict[str, Any]:
        return {"alerts": store.list_alerts(100), "thresholds": store.list_thresholds()}

    @app.post("/api/alerts/{alert_id}/resolve")
    def resolve_alert(alert_id: int) -> dict[str, str]:
        store.resolve_alert(alert_id)
        return {"status": "resolved"}

    @app.get("/api/thresholds")
    def thresholds() -> dict[str, Any]:
        return {"thresholds": store.list_thresholds()}

    @app.post("/api/thresholds")
    def set_threshold(payload: ThresholdInput = Body(...)) -> dict[str, Any]:
        symbol = payload.symbol.upper()
        if symbol not in SYMBOLS:
            raise HTTPException(status_code=400, detail=f"Unsupported symbol: {symbol}")
        store.upsert_threshold(
            symbol=symbol,
            lower_threshold=payload.lower_threshold,
            upper_threshold=payload.upper_threshold,
            enabled=payload.enabled,
        )
        return {"threshold": store.get_threshold(symbol)}

    return app


app = create_app()
