"""Polls Upbit announcement endpoints in parallel and emits parsed listings.

KRW-market-only: BTC/USDT-only listings are skipped silently (still recorded
in `seen_ids` so they aren't reconsidered).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import orjson

from . import config

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UpbitListing:
    notice_id: int
    title: str
    symbol: str
    markets: frozenset[str]
    published_at: float
    detected_at: float


# Upbit listing titles vary, but consistently include:
#   - one or more uppercase ticker tokens of length 2..15 (e.g. SUI, ARB)
#   - market tokens KRW / BTC / USDT
# Extract any uppercase token; the first non-market one is the symbol.
_TOKEN_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,14})\b")
_MARKET_TOKENS = ("KRW", "BTC", "USDT")


def parse_listing(title: str) -> Optional[tuple[str, frozenset[str]]]:
    """Return (symbol, markets) if `title` is a listing announcement, else None.

    A title qualifies when:
    - It contains at least one POSITIVE_KEYWORDS entry.
    - It contains none of NEGATIVE_KEYWORDS.
    - A coin symbol can be extracted (first uppercase token that is not a market).
    - At least one of KRW/BTC/USDT market tokens is present.
    """
    if not title:
        return None
    if not any(k in title for k in config.POSITIVE_KEYWORDS):
        return None
    if any(k in title for k in config.NEGATIVE_KEYWORDS):
        return None

    tokens = _TOKEN_RE.findall(title)
    if not tokens:
        return None

    markets = frozenset(t for t in tokens if t in _MARKET_TOKENS)
    if not markets:
        return None

    symbol: Optional[str] = None
    for t in tokens:
        if t in _MARKET_TOKENS:
            continue
        symbol = t
        break
    if not symbol:
        return None

    return symbol, markets


class UpbitNoticeListener:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        state_file: str,
        poll_interval: float,
        cold_start_max_age: float,
    ):
        self._session = session
        self._state_file = state_file
        self._poll_interval = poll_interval
        self._cold_start_max_age = cold_start_max_age
        self._seen_ids: set[int] = _load_state(state_file)
        self._etags: dict[str, str] = {}
        self._bootstrapped = False

    # ---------- main loop ----------

    async def run(
        self,
        on_listing: Callable[[UpbitListing], Awaitable[None]],
    ) -> None:
        while True:
            t0 = time.perf_counter()
            try:
                entries = await self._race_poll()
                if entries:
                    await self._process(entries, on_listing)
            except Exception as exc:  # noqa: BLE001
                logger.warning("poll cycle error: %s", exc)
            # Tight, jitter-free interval; subtract elapsed work
            elapsed = time.perf_counter() - t0
            await asyncio.sleep(max(0.0, self._poll_interval - elapsed))

    # ---------- internals ----------

    async def _race_poll(self) -> Optional[list[dict]]:
        tasks = [
            asyncio.create_task(self._poll_once(url))
            for url in config.UPBIT_ANNOUNCE_URLS
        ]
        try:
            done, pending = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            pass
        winner = None
        for d in done:
            try:
                res = d.result()
            except Exception as exc:  # noqa: BLE001
                logger.debug("poll task failed: %s", exc)
                continue
            if res is not None:
                winner = res
                break
        # Cancel slower tasks; don't await them.
        for p in pending:
            p.cancel()
        # If the first finisher returned None (304), wait for one of the others.
        if winner is None and pending:
            try:
                done2, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for d in done2:
                    try:
                        res = d.result()
                    except (asyncio.CancelledError, Exception):
                        continue
                    if res is not None:
                        winner = res
                        break
            except Exception:
                pass
        return winner

    async def _poll_once(self, url: str) -> Optional[list[dict]]:
        headers = {}
        et = self._etags.get(url)
        if et:
            headers["If-None-Match"] = et
        async with self._session.get(url, headers=headers) as resp:
            if resp.status == 304:
                return None
            if resp.status != 200:
                logger.debug("upbit poll %s -> %d", url, resp.status)
                return None
            new_etag = resp.headers.get("ETag")
            if new_etag:
                self._etags[url] = new_etag
            raw = await resp.read()
        try:
            payload = orjson.loads(raw)
        except Exception:
            return None
        # Endpoint returns {"data": {"list": [...]}} or {"data": {"notices": [...]}}.
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, dict):
            for key in ("list", "notices", "items"):
                if isinstance(data.get(key), list):
                    return data[key][:10]
        if isinstance(payload, list):
            return payload[:10]
        return None

    async def _process(
        self,
        entries: list[dict],
        on_listing: Callable[[UpbitListing], Awaitable[None]],
    ) -> None:
        now = time.time()
        for entry in entries:
            nid = entry.get("id")
            title = entry.get("title") or ""
            if not isinstance(nid, int):
                continue
            if nid in self._seen_ids:
                continue
            # Cold-start: ignore old notices on first run
            published_at = _parse_ts(entry.get("first_listed_at") or entry.get("listed_at"))
            if not self._bootstrapped:
                if published_at and now - published_at > self._cold_start_max_age:
                    self._seen_ids.add(nid)
                    continue

            parsed = parse_listing(title)
            if not parsed:
                self._seen_ids.add(nid)
                continue
            symbol, markets = parsed

            # KRW-market-only filter — required.
            if not (markets & config.TARGET_MARKETS):
                logger.info(
                    "skipped non-KRW listing: %s markets=%s title=%r",
                    symbol,
                    sorted(markets),
                    title,
                )
                self._seen_ids.add(nid)
                _save_state(self._state_file, self._seen_ids)
                continue

            listing = UpbitListing(
                notice_id=nid,
                title=title,
                symbol=symbol,
                markets=markets,
                published_at=published_at or now,
                detected_at=now,
            )
            self._seen_ids.add(nid)
            _save_state(self._state_file, self._seen_ids)
            try:
                await on_listing(listing)
            except Exception as exc:  # noqa: BLE001
                logger.exception("on_listing raised: %s", exc)
        self._bootstrapped = True


# ---------- state persistence ----------


def _load_state(path: str) -> set[int]:
    try:
        with open(path, "rb") as f:
            obj = orjson.loads(f.read())
        ids = obj.get("seen_ids", [])
        return {int(x) for x in ids}
    except FileNotFoundError:
        return set()
    except Exception as exc:  # noqa: BLE001
        logger.warning("state load failed (%s); starting fresh", exc)
        return set()


def _save_state(path: str, ids: set[int]) -> None:
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(orjson.dumps({"seen_ids": sorted(ids)}))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception as exc:  # noqa: BLE001
        logger.warning("state save failed: %s", exc)


def _parse_ts(raw: Any) -> Optional[float]:
    if not raw:
        return None
    if isinstance(raw, (int, float)):
        # Upbit publishes ms epochs sometimes.
        return raw / 1000.0 if raw > 1e12 else float(raw)
    if isinstance(raw, str):
        try:
            # Try ISO 8601.
            from datetime import datetime

            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except Exception:
            return None
    return None
