"""Maps Upbit coin symbol → Gate.io trading pair and computes transfer-network
intersection between Upbit and Gate.io."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import aiohttp
import orjson

from . import config
from .gate_margin_client import GateMarginClient

logger = logging.getLogger(__name__)


class CoinResolver:
    def __init__(self, session: aiohttp.ClientSession, gate: GateMarginClient):
        self._session = session
        self._gate = gate
        self._gate_pairs: set[str] = set()
        self._gate_chains: dict[str, list[str]] = {}
        self._upbit_networks: dict[str, list[str]] = {}
        self._upbit_state: dict[str, str] = {}
        self._last_upbit_refresh: float = 0.0
        self._lock = asyncio.Lock()

    async def bootstrap(self) -> None:
        await asyncio.gather(self._load_gate_pairs(), self.refresh_upbit_networks())

    async def _load_gate_pairs(self) -> None:
        try:
            pairs = await self._gate.get_currency_pairs()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gate pairs load failed: %s", exc)
            return
        # Only USDT-quoted pairs are useful for the borrow→sell flow.
        usdt_pairs = {
            p["id"] for p in pairs if p.get("quote") == "USDT" and p.get("id")
        }
        self._gate_pairs = usdt_pairs
        logger.info("Loaded %d Gate USDT pairs", len(usdt_pairs))

    async def refresh_upbit_networks(self) -> None:
        try:
            async with self._session.get(config.UPBIT_WALLET_STATUS_URL) as resp:
                data = orjson.loads(await resp.read())
        except Exception as exc:  # noqa: BLE001
            logger.warning("Upbit wallet status fetch failed: %s", exc)
            return

        nets: dict[str, list[str]] = {}
        states: dict[str, str] = {}
        for entry in data:
            cur = entry.get("currency")
            net = entry.get("net_type") or entry.get("network_name")
            state = entry.get("wallet_state")
            if not cur:
                continue
            if net:
                nets.setdefault(cur, []).append(net)
            if state:
                # Keep the worst state if multiple entries exist for a currency.
                prev = states.get(cur)
                if prev is None or _state_rank(state) < _state_rank(prev):
                    states[cur] = state
        self._upbit_networks = nets
        self._upbit_state = states
        self._last_upbit_refresh = time.time()
        logger.info("Refreshed Upbit network table: %d currencies", len(nets))

    async def periodic_refresh(self, interval: float = 300.0) -> None:
        while True:
            await asyncio.sleep(interval)
            try:
                await self.refresh_upbit_networks()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Periodic Upbit refresh failed: %s", exc)

    # ---------- lookups ----------

    def gate_pair(self, symbol: str) -> Optional[str]:
        pair = f"{symbol.upper()}_USDT"
        return pair if pair in self._gate_pairs else None

    async def gate_chains(self, symbol: str) -> list[str]:
        sym = symbol.upper()
        if sym in self._gate_chains:
            return self._gate_chains[sym]
        try:
            chains = await self._gate.get_currency_chains(sym)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gate chains fetch failed for %s: %s", sym, exc)
            self._gate_chains[sym] = []
            return []
        names = [c.get("chain") for c in chains if c.get("chain")]
        self._gate_chains[sym] = names
        return names

    def upbit_networks(self, symbol: str) -> list[str]:
        return self._upbit_networks.get(symbol.upper(), [])

    def upbit_state(self, symbol: str) -> Optional[str]:
        return self._upbit_state.get(symbol.upper())

    async def candidate_networks(self, symbol: str) -> list[str]:
        gate = {n.upper() for n in await self.gate_chains(symbol)}
        upbit = {n.upper() for n in self.upbit_networks(symbol)}
        if not gate or not upbit:
            return []
        return sorted(gate & upbit)


def _state_rank(state: str) -> int:
    # Lower rank = worse. Used so periodic merges keep the "most blocked" status.
    s = state.lower()
    if "withdraw_only" in s or "deposit" in s and "denied" in s:
        return 0
    if "paused" in s or "blocked" in s:
        return 1
    if "working" in s:
        return 3
    return 2
