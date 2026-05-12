"""Smoke-test the Discord webhook before running the real bot.

Usage:
    python -m upbit_listing_arbitrage.tools.test_discord
"""

from __future__ import annotations

import asyncio
import sys
import time

import aiohttp

from .. import config


async def _main() -> int:
    if not config.DISCORD_WEBHOOK_URL:
        print("DISCORD_WEBHOOK_URL is empty. Edit .env and try again.", file=sys.stderr)
        return 2

    payload = {
        "embeds": [
            {
                "title": "Upbit listing bot — webhook smoke test",
                "description": (
                    "If you can read this, the bot can talk to Discord. "
                    "DRY_RUN={}, POLL_INTERVAL={}s.".format(
                        config.DRY_RUN, config.POLL_INTERVAL
                    )
                ),
                "color": 0x3498DB,
                "fields": [
                    {"name": "Time", "value": str(int(time.time())), "inline": True},
                    {"name": "Mode", "value": "DRY_RUN" if config.DRY_RUN else "LIVE", "inline": True},
                ],
            }
        ]
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(config.DISCORD_WEBHOOK_URL, json=payload) as resp:
            body = await resp.text()
            if resp.status >= 400:
                print(f"FAIL {resp.status}: {body}", file=sys.stderr)
                return 1
    print("OK — check your Discord channel.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
