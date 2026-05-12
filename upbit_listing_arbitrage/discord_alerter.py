"""Discord webhook alerter. Fire-and-forget; never blocks the hot path."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

import aiohttp
import orjson

logger = logging.getLogger(__name__)


class DiscordAlerter:
    def __init__(self, session: aiohttp.ClientSession, webhook_url: str):
        self._session = session
        self._url = webhook_url

    def fire(
        self,
        *,
        listing: Any,
        gate_price: Optional[float],
        borrow_result: Any,
        networks: list[str],
        upbit_wallet_state: Optional[str] = None,
        stage_ms: Optional[dict[str, float]] = None,
    ) -> asyncio.Task:
        """Schedule the webhook send without awaiting. Returns the task."""
        return asyncio.create_task(
            self._send(
                listing=listing,
                gate_price=gate_price,
                borrow_result=borrow_result,
                networks=networks,
                upbit_wallet_state=upbit_wallet_state,
                stage_ms=stage_ms,
            )
        )

    async def _send(
        self,
        *,
        listing: Any,
        gate_price: Optional[float],
        borrow_result: Any,
        networks: list[str],
        upbit_wallet_state: Optional[str],
        stage_ms: Optional[dict[str, float]],
    ) -> None:
        if not self._url:
            logger.warning("DISCORD_WEBHOOK_URL not configured; skipping alert")
            return

        embed = self._build_embed(
            listing=listing,
            gate_price=gate_price,
            borrow_result=borrow_result,
            networks=networks,
            upbit_wallet_state=upbit_wallet_state,
            stage_ms=stage_ms,
        )
        payload = {"embeds": [embed]}

        try:
            async with self._session.post(
                self._url,
                data=orjson.dumps(payload),
                headers={"Content-Type": "application/json"},
            ) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    logger.error("Discord webhook %d: %s", resp.status, body[:200])
        except Exception as exc:  # noqa: BLE001
            logger.exception("Discord webhook send failed: %s", exc)

    @staticmethod
    def _build_embed(
        *,
        listing: Any,
        gate_price: Optional[float],
        borrow_result: Any,
        networks: list[str],
        upbit_wallet_state: Optional[str],
        stage_ms: Optional[dict[str, float]],
    ) -> dict:
        ok = isinstance(borrow_result, dict) and not borrow_result.get("error")
        color = 0x2ECC71 if ok else 0xE74C3C
        title = f"[UPBIT KRW LISTING] {listing.symbol}"
        markets = ", ".join(sorted(listing.markets))

        fields = [
            {"name": "Symbol", "value": listing.symbol, "inline": True},
            {"name": "Markets", "value": markets, "inline": True},
            {
                "name": "Notice ID",
                "value": str(listing.notice_id),
                "inline": True,
            },
        ]

        if gate_price is not None and isinstance(gate_price, (int, float)):
            fields.append(
                {"name": "Gate spot (USDT)", "value": f"{gate_price:.8g}", "inline": True}
            )
        elif isinstance(gate_price, Exception):
            fields.append(
                {"name": "Gate spot", "value": f"ERR: {gate_price}", "inline": True}
            )

        if isinstance(borrow_result, dict):
            if borrow_result.get("error"):
                fields.append(
                    {"name": "Borrow", "value": f"FAILED: {borrow_result.get('error')}", "inline": False}
                )
            else:
                amt = borrow_result.get("amount") or borrow_result.get("borrowed", "?")
                rate = borrow_result.get("rate", "?")
                loan_id = borrow_result.get("id") or borrow_result.get("loan_id", "?")
                fields.append(
                    {
                        "name": "Borrow",
                        "value": f"OK id={loan_id} amount={amt} rate={rate}",
                        "inline": False,
                    }
                )
        elif isinstance(borrow_result, Exception):
            fields.append(
                {"name": "Borrow", "value": f"EXC: {borrow_result}", "inline": False}
            )

        if networks:
            fields.append(
                {"name": "Transfer networks (Upbit ∩ Gate)", "value": ", ".join(networks), "inline": False}
            )
        else:
            fields.append(
                {"name": "Transfer networks", "value": "NONE — transfer infeasible", "inline": False}
            )

        if upbit_wallet_state:
            fields.append(
                {"name": "Upbit wallet state", "value": upbit_wallet_state, "inline": True}
            )

        if stage_ms:
            fields.append(
                {
                    "name": "Latency (ms)",
                    "value": " ".join(f"{k}={v:.0f}" for k, v in stage_ms.items()),
                    "inline": False,
                }
            )

        return {
            "title": title,
            "description": listing.title[:1900],
            "color": color,
            "fields": fields,
            "timestamp": _iso(time.time()),
        }


def _iso(ts: float) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
