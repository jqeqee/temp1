"""Gate.io v4 signed REST client. Focused on cross margin borrow on the hot path."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Optional

import aiohttp
import orjson

logger = logging.getLogger(__name__)


class GateMarginClient:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        api_secret: str,
        base: str,
        prefix: str = "/api/v4",
        dry_run: bool = True,
    ):
        self._session = session
        self._key = api_key
        self._secret = api_secret.encode("utf-8") if api_secret else b""
        self._base = base.rstrip("/")
        self._prefix = prefix
        self._dry_run = dry_run

    # ---------- signing ----------

    def _sign(self, method: str, path: str, query: str, body: str) -> dict[str, str]:
        ts = str(int(time.time()))
        body_hash = hashlib.sha512(body.encode("utf-8")).hexdigest()
        payload = f"{method}\n{path}\n{query}\n{body_hash}\n{ts}"
        sig = hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha512).hexdigest()
        return {
            "KEY": self._key,
            "Timestamp": ts,
            "SIGN": sig,
            "Content-Type": "application/json",
        }

    # ---------- core request helpers ----------

    async def _signed(
        self,
        method: str,
        endpoint: str,
        *,
        query: Optional[dict] = None,
        body: Optional[dict] = None,
    ) -> Any:
        path = f"{self._prefix}{endpoint}"
        qs = ""
        if query:
            qs = "&".join(f"{k}={v}" for k, v in query.items())
        body_str = "" if body is None else orjson.dumps(body).decode("utf-8")
        headers = self._sign(method, path, qs, body_str)
        url = f"{self._base}{path}" + (f"?{qs}" if qs else "")
        async with self._session.request(
            method, url, data=body_str.encode("utf-8") if body_str else None, headers=headers
        ) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise GateApiError(resp.status, text)
            return orjson.loads(text) if text else None

    async def _public(self, method: str, endpoint: str, *, query: Optional[dict] = None) -> Any:
        path = f"{self._prefix}{endpoint}"
        url = f"{self._base}{path}"
        async with self._session.request(method, url, params=query) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise GateApiError(resp.status, text)
            return orjson.loads(text) if text else None

    # ---------- public market data ----------

    async def get_spot_price(self, pair: str) -> Optional[float]:
        data = await self._public("GET", "/spot/tickers", query={"currency_pair": pair})
        if not data:
            return None
        last = data[0].get("last")
        return float(last) if last is not None else None

    async def get_currency_pairs(self) -> list[dict]:
        return await self._public("GET", "/spot/currency_pairs")

    async def get_currency_chains(self, currency: str) -> list[dict]:
        return await self._public(
            "GET", "/wallet/currency_chains", query={"currency": currency}
        )

    # ---------- margin (signed) ----------

    async def warmup(self) -> None:
        """Prime TLS + auth path with a cheap signed call."""
        if not self._key or not self._secret:
            logger.info("Gate warmup skipped (no API key)")
            return
        try:
            await self._signed("GET", "/spot/accounts")
            logger.info("Gate warmup OK")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gate warmup failed: %s", exc)

    async def get_borrowable(self, currency: str) -> dict:
        return await self._signed(
            "GET", "/margin/cross/borrowable", query={"currency": currency}
        )

    async def borrow_cross(self, currency: str, amount: str) -> dict:
        """POST /margin/cross/loans — borrow `amount` of `currency` (cross margin).

        In DRY_RUN, returns a mock success payload immediately.
        """
        if self._dry_run:
            logger.info("[DRY_RUN] would borrow %s %s on Gate cross margin", amount, currency)
            return {
                "id": "DRY_RUN",
                "currency": currency,
                "amount": amount,
                "rate": "0",
                "status": "dry_run",
            }
        body = {"currency": currency, "amount": str(amount)}
        return await self._signed("POST", "/margin/cross/loans", body=body)


class GateApiError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"Gate API {status}: {body[:300]}")
        self.status = status
        self.body = body
