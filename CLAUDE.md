# Project Memory — temp1 (Upbit KRW Listing Bot)

## Active task for any new session

If the user opens a fresh Claude Code session in this repo on their **Windows
desktop**, their goal is:

> "이 봇을 내 Windows 데스크탑에 24시간 운영하도록 자동으로 설치해줘."

The hand-off bundle for this is at
`upbit_listing_arbitrage/WINDOWS_SETUP.md` and the related installer files
(`setup.ps1`, `run_bot.bat`, `task_scheduler.xml`). Read those first, then
follow the steps. The fastest path:

1. Confirm the user really is on Windows (`$env:OS` should be `Windows_NT`;
   PowerShell available).
2. Confirm Python 3.10+ is installed (`python --version`). If not, prompt the
   user to install it from python.org (this is a manual step — do not try to
   install Python silently).
3. Run `upbit_listing_arbitrage\setup.ps1` from PowerShell — this creates the
   venv, installs requirements, copies `.env.example` → `.env`.
4. Prompt the user to fill in `.env` (Gate API key/secret, Discord webhook).
5. Smoke-test: `python -m upbit_listing_arbitrage.tools.test_discord` and
   `python -m pytest upbit_listing_arbitrage/tests -q`.
6. Run once in foreground with `DRY_RUN=true` for ~30s to confirm no errors.
7. Register Task Scheduler entry from `task_scheduler.xml` (this step needs
   admin; ask the user to confirm).

## Strategy in one paragraph

The bot watches Upbit (Korean exchange) listing announcements. When a new coin
is added to the **KRW market** (only — BTC-only / USDT-only listings are
intentionally skipped because Kimchi premium is a KRW-market phenomenon), the
bot fires a Gate.io cross-margin borrow for that coin (USDT collateral) and
posts a Discord alert with price, borrow result, and the intersection of
Upbit-deposit-network ∩ Gate-withdraw-network. The user manually does the
rest: transfer to Upbit → sell into the premium → buy back on Gate → repay
loan.

## Important constraints

- **DRY_RUN=true** must be the default until the user has confirmed alerts
  are flowing correctly for a few days.
- **Never push** `.env`. It's already in `.gitignore`.
- Gate.io API key must have Spot + Margin permission **but NOT withdraw**.
- The branch is `claude/upbit-arbitrage-strategy-Amr5X`. Stay on it unless
  the user asks otherwise.
- Latency-optimised path: do not insert blocking pre-flight checks on the hot
  path. Borrow is fired in parallel with price fetch.

## Module map

- `upbit_listing_arbitrage/config.py` — env + constants (KRW filter at
  `TARGET_MARKETS`)
- `upbit_listing_arbitrage/upbit_notice_listener.py` — race-poll Upbit
  announcements, KRW-only filter in `_process()`, `parse_listing()` extracts
  symbol + markets
- `upbit_listing_arbitrage/gate_margin_client.py` — HMAC-SHA512 signed v4
  client; `borrow_cross()` is the hot-path call
- `upbit_listing_arbitrage/coin_resolver.py` — Gate pair lookup + Upbit↔Gate
  network intersection
- `upbit_listing_arbitrage/discord_alerter.py` — fire-and-forget rich embed
- `upbit_listing_arbitrage/main.py` — asyncio orchestrator + uvloop
  (uvloop is unavailable on Windows; the install handles that gracefully)

## Tests

`python -m pytest upbit_listing_arbitrage/tests -q` — 9 cases covering
parse_listing, including the BTC-USDT-only skip path. All should pass.

## What is intentionally manual

- Transfer of borrowed coin from Gate → Upbit
- Selling on Upbit
- Buying back on Gate + repaying the loan
- Choosing transfer network when multiple are available

Do not "helpfully" add automation for these without an explicit user request.
