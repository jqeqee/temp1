"""Orchestrates: Upbit announcement detection → Gate.io cross-margin borrow → Discord alert.

Single coin in flight at a time. The non-trivial subsequent steps (transfer
to Upbit, sell, repay) are intentionally manual.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import time
from typing import Optional

import aiohttp
import orjson

from . import config
from .coin_resolver import CoinResolver
from .discord_alerter import DiscordAlerter
from .gate_margin_client import GateMarginClient
from .upbit_notice_listener import UpbitListing, UpbitNoticeListener


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


logger = logging.getLogger("upbit_listing")


async def _run() -> None:
    connector = aiohttp.TCPConnector(
        limit=64,
        ttl_dns_cache=600,
        use_dns_cache=True,
        force_close=False,
        enable_cleanup_closed=True,
    )
    timeout = aiohttp.ClientTimeout(total=config.HTTP_TIMEOUT)
    async with aiohttp.ClientSession(
        connector=connector,
        timeout=timeout,
        json_serialize=lambda o: orjson.dumps(o).decode("utf-8"),
    ) as session:
        gate = GateMarginClient(
            session=session,
            api_key=config.GATE_API_KEY,
            api_secret=config.GATE_API_SECRET,
            base=config.GATE_API_BASE,
            prefix=config.GATE_PREFIX,
            dry_run=config.DRY_RUN,
        )
        resolver = CoinResolver(session, gate)
        alerter = DiscordAlerter(session, config.DISCORD_WEBHOOK_URL)

        await asyncio.gather(resolver.bootstrap(), gate.warmup())

        listener = UpbitNoticeListener(
            session=session,
            state_file=config.STATE_FILE,
            poll_interval=config.POLL_INTERVAL,
            cold_start_max_age=config.COLD_START_MAX_AGE,
        )

        lock = asyncio.Lock()

        async def on_listing(listing: UpbitListing) -> None:
            async with lock:
                await _handle(listing, gate, resolver, alerter)

        refresher = asyncio.create_task(resolver.periodic_refresh(300.0))
        try:
            logger.info(
                "Upbit listing bot started. DRY_RUN=%s POLL_INTERVAL=%.2fs",
                config.DRY_RUN,
                config.POLL_INTERVAL,
            )
            await listener.run(on_listing)
        finally:
            refresher.cancel()


async def _handle(
    listing: UpbitListing,
    gate: GateMarginClient,
    resolver: CoinResolver,
    alerter: DiscordAlerter,
) -> None:
    t_detect = listing.detected_at
    t0 = time.perf_counter()

    pair = resolver.gate_pair(listing.symbol)
    if not pair:
        logger.warning("No Gate USDT pair for %s; alerting only", listing.symbol)
        alerter.fire(
            listing=listing,
            gate_price=None,
            borrow_result={"error": "no Gate USDT pair"},
            networks=[],
            upbit_wallet_state=resolver.upbit_state(listing.symbol),
            stage_ms={"detect_age": (time.time() - t_detect) * 1000.0},
        )
        return

    amount_usdt = config.BORROW_USDT_AMOUNT

    async def borrow_with_price() -> tuple[Optional[float], object]:
        price_task = asyncio.create_task(gate.get_spot_price(pair))
        # Kick off the price fetch, then convert USDT amount → coin amount
        # using the resolved price. Falls back to a small bootstrap amount
        # if pricing fails so we still try the borrow.
        try:
            price = await asyncio.wait_for(price_task, timeout=0.4)
        except Exception as exc:  # noqa: BLE001
            logger.warning("price fetch failed: %s; using fallback amount=1.0", exc)
            price = None
        if price and price > 0:
            coin_amt = max(amount_usdt / price, 1e-8)
        else:
            coin_amt = 1.0
        try:
            borrow = await gate.borrow_cross(listing.symbol, f"{coin_amt:.8f}")
        except Exception as exc:  # noqa: BLE001
            borrow = {"error": str(exc)}
        return price, borrow

    networks_task = asyncio.create_task(resolver.candidate_networks(listing.symbol))
    price, borrow = await borrow_with_price()
    t1 = time.perf_counter()
    networks = await networks_task

    stage = {
        "detect_age": (time.time() - t_detect) * 1000.0,
        "borrow_total": (t1 - t0) * 1000.0,
    }
    logger.info(
        "LISTING %s pair=%s price=%s borrow=%s networks=%s stage=%s",
        listing.symbol,
        pair,
        price,
        borrow,
        networks,
        stage,
    )

    alerter.fire(
        listing=listing,
        gate_price=price,
        borrow_result=borrow,
        networks=networks,
        upbit_wallet_state=resolver.upbit_state(listing.symbol),
        stage_ms=stage,
    )


def main() -> None:
    _setup_logging()
    try:
        import uvloop  # type: ignore

        uvloop.install()
        logger.info("uvloop installed")
    except ImportError:
        pass

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    stop = asyncio.Event()

    def _signal_handler():
        logger.info("shutdown requested")
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            pass

    runner = loop.create_task(_run())

    async def wait_for_stop():
        await stop.wait()
        runner.cancel()

    try:
        loop.run_until_complete(asyncio.gather(runner, wait_for_stop(), return_exceptions=True))
    finally:
        loop.close()


if __name__ == "__main__":
    main()
