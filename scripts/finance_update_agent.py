from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections.abc import Callable
from typing import Any

import httpx


def _url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + path


def run_once(
    http_client: Any,
    build_payload: Callable[[], dict[str, Any]],
    base_url: str,
    agent_key: str,
) -> int:
    headers = {"X-Update-Agent-Key": agent_key}
    claimed = http_client.post(_url(base_url, "/agent/update/claim"), headers=headers)
    if claimed.status_code == 204:
        return 0
    claimed.raise_for_status()
    job_id = int(claimed.json()["id"])
    try:
        payload = build_payload()
        completed = http_client.post(
            _url(base_url, f"/agent/update/{job_id}/complete"),
            headers=headers,
            json=payload,
        )
        completed.raise_for_status()
        return 0
    except Exception as exc:
        error = _safe_error(exc)
        try:
            failed = http_client.post(
                _url(base_url, f"/agent/update/{job_id}/fail"),
                headers=headers,
                json={"error": error},
            )
            failed.raise_for_status()
        except Exception:
            pass
        return 1


def queue_update(http_client: Any, base_url: str, agent_key: str) -> int:
    try:
        response = http_client.post(
            _url(base_url, "/agent/update/schedule"),
            headers={"X-Update-Agent-Key": agent_key},
        )
        response.raise_for_status()
        return 0
    except Exception as exc:
        print(_safe_error(exc), file=sys.stderr)
        return 1


def _safe_error(exc: Exception) -> str:
    text = f"{type(exc).__name__}: {exc}"
    text = re.sub(
        r"(?i)(crtfc_key|api[_-]?key|secret|token)=([^&\s]+)",
        r"\1=[REDACTED]",
        text,
    )
    return text[:1000]


def build_local_payload() -> dict[str, Any]:
    from app.backend.database.connection import SessionLocal
    from app.backend.repositories.portfolio_repository import PortfolioRepository
    from app.backend.routes.portfolio import _position_input
    from app.backend.services.portfolio_advisory import build_advisory_report
    from app.backend.services.portfolio_settings import PortfolioSettings
    from app.backend.services.portfolio_sync import PortfolioSyncService

    settings = PortfolioSettings.from_env()
    connectors = settings.connectors()
    if not connectors:
        raise RuntimeError("No read-only portfolio connectors are configured")
    db = SessionLocal()
    try:
        results = PortfolioSyncService(PortfolioRepository(db), connectors).sync()
        failures = [item for item in results if item.status != "success"]
        if failures:
            detail = ", ".join(f"{item.source}: {item.message or item.status}" for item in failures)
            raise RuntimeError(f"Portfolio sync failed: {detail}")
        records = PortfolioRepository(db).list_all()
        positions = [_position_input(record) for record in records]
        advisory_positions = [
            position for position in positions
            if position.source == "kiwoom" and position.asset_type.value == "stock"
        ]
        if not advisory_positions:
            raise RuntimeError("No Kiwoom stock positions are available for advisory")
        advisory = build_advisory_report(advisory_positions, settings)
        return {
            "positions": [position.model_dump(mode="json") for position in positions],
            "advisory": advisory,
        }
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Outbound-only AI finance snapshot update agent")
    parser.add_argument("--once", action="store_true", help="Poll once and exit")
    parser.add_argument("--queue-update", action="store_true", help="Queue a daily update before polling")
    parser.add_argument("--interval", type=int, default=30, help="Polling interval in seconds")
    args = parser.parse_args()
    base_url = os.getenv("FINANCE_SERVER_URL", "").strip()
    agent_key = os.getenv("FINANCE_AGENT_KEY", "").strip()
    if not base_url.startswith("https://"):
        print("FINANCE_SERVER_URL must use HTTPS", file=sys.stderr)
        return 2
    if len(agent_key) < 32:
        print("FINANCE_AGENT_KEY must contain at least 32 characters", file=sys.stderr)
        return 2
    with httpx.Client(timeout=httpx.Timeout(60, connect=15)) as client:
        if args.queue_update:
            queued = queue_update(client, base_url, agent_key)
            if queued:
                return queued
        while True:
            result = run_once(client, build_local_payload, base_url, agent_key)
            if args.once:
                return result
            time.sleep(max(args.interval, 10))


if __name__ == "__main__":
    raise SystemExit(main())
