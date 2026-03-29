from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .coingecko import COIN_NAMES, COINGECKO_IDS

SYMBOLS = tuple(COINGECKO_IDS.keys())


class CryptoStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    name TEXT NOT NULL,
                    price_usd REAL NOT NULL,
                    change_24h REAL,
                    fetched_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS thresholds (
                    symbol TEXT PRIMARY KEY,
                    lower_threshold REAL,
                    upper_threshold REAL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    threshold REAL NOT NULL,
                    price_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    triggered_at TEXT NOT NULL,
                    resolved_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_prices_symbol_fetched_at
                    ON prices(symbol, fetched_at DESC);
                CREATE INDEX IF NOT EXISTS idx_alerts_status_symbol
                    ON alerts(status, symbol);
                """
            )

    def save_snapshot(self, snapshot: dict[str, dict[str, Any]]) -> None:
        with self._connect() as conn:
            for symbol, row in snapshot.items():
                conn.execute(
                    "INSERT INTO prices(symbol, name, price_usd, change_24h, fetched_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        symbol,
                        row["name"],
                        float(row["price_usd"]),
                        row.get("change_24h"),
                        row["fetched_at"],
                    ),
                )
                self._evaluate_alerts(conn, symbol, float(row["price_usd"]))

    def _evaluate_alerts(self, conn: sqlite3.Connection, symbol: str, price: float) -> None:
        threshold = conn.execute(
            "SELECT symbol, lower_threshold, upper_threshold, enabled FROM thresholds WHERE symbol = ?",
            (symbol,),
        ).fetchone()
        open_alerts = conn.execute(
            "SELECT * FROM alerts WHERE symbol = ? AND status = 'open'",
            (symbol,),
        ).fetchall()

        if not threshold or int(threshold["enabled"]) == 0:
            for alert in open_alerts:
                conn.execute(
                    "UPDATE alerts SET status = 'resolved', resolved_at = ? WHERE id = ?",
                    (datetime.now(timezone.utc).isoformat(), alert["id"]),
                )
            return

        triggered: dict[str, float] = {}
        lower = threshold["lower_threshold"]
        upper = threshold["upper_threshold"]
        if lower is not None and price <= float(lower):
            triggered["below"] = float(lower)
        if upper is not None and price >= float(upper):
            triggered["above"] = float(upper)

        open_by_type = {alert["alert_type"]: alert for alert in open_alerts}

        for alert_type, threshold_value in triggered.items():
            if alert_type not in open_by_type:
                conn.execute(
                    """
                    INSERT INTO alerts(symbol, alert_type, threshold, price_usd, status, triggered_at)
                    VALUES (?, ?, ?, ?, 'open', ?)
                    """,
                    (
                        symbol,
                        alert_type,
                        threshold_value,
                        price,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )

        for alert in open_alerts:
            if alert["alert_type"] not in triggered:
                conn.execute(
                    "UPDATE alerts SET status = 'resolved', resolved_at = ? WHERE id = ?",
                    (datetime.now(timezone.utc).isoformat(), alert["id"]),
                )

    def upsert_threshold(self, symbol: str, lower_threshold: float | None, upper_threshold: float | None, enabled: bool = True) -> None:
        symbol = symbol.upper()
        if symbol not in SYMBOLS:
            raise ValueError(f"Unsupported symbol: {symbol}")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO thresholds(symbol, lower_threshold, upper_threshold, enabled, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    lower_threshold = excluded.lower_threshold,
                    upper_threshold = excluded.upper_threshold,
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
                """,
                (
                    symbol,
                    lower_threshold,
                    upper_threshold,
                    1 if enabled else 0,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def list_thresholds(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM thresholds ORDER BY symbol ASC").fetchall()
        return [dict(row) for row in rows]

    def get_threshold(self, symbol: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM thresholds WHERE symbol = ?", (symbol.upper(),)).fetchone()
        return dict(row) if row else None

    def list_alerts(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY triggered_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def resolve_alert(self, alert_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE alerts SET status = 'resolved', resolved_at = ? WHERE id = ?",
                (datetime.now(timezone.utc).isoformat(), alert_id),
            )

    def get_recent_prices(self, symbol: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT symbol, name, price_usd, change_24h, fetched_at
                FROM prices
                WHERE symbol = ?
                ORDER BY fetched_at DESC, id DESC
                LIMIT ?
                """,
                (symbol.upper(), limit),
            ).fetchall()
        history = [dict(row) for row in reversed(rows)]
        return history

    def latest_rows(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for symbol in SYMBOLS:
            history = self.get_recent_prices(symbol, limit=1)
            if history:
                result.append(history[-1])
        return result

    def latest_snapshot(self, history_limit: int = 60) -> dict[str, Any]:
        prices = []
        for symbol in SYMBOLS:
            history = self.get_recent_prices(symbol, history_limit)
            latest = history[-1] if history else None
            if latest is None:
                prices.append(
                    {
                        "symbol": symbol,
                        "name": COIN_NAMES[symbol],
                        "price_usd": None,
                        "change_24h": None,
                        "fetched_at": None,
                        "history": [],
                    }
                )
                continue
            prices.append(
                {
                    "symbol": symbol,
                    "name": latest["name"],
                    "price_usd": latest["price_usd"],
                    "change_24h": latest["change_24h"],
                    "fetched_at": latest["fetched_at"],
                    "history": history,
                }
            )
        return {
            "prices": prices,
            "thresholds": self.list_thresholds(),
            "alerts": self.list_alerts(100),
        }
