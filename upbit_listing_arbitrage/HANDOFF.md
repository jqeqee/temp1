# Handoff Document — Upbit KRW Listing Bot

This file captures **every decision and piece of context** from the session
that built this bot, so a fresh Claude Code session on the user's Windows
desktop can pick up exactly where we left off.

---

## 1. What the user wants

A bot that watches **Upbit (업비트)** new-listing announcements and, when a
coin is being added to the **KRW market**, immediately borrows that coin on
**Gate.io** using USDT collateral (cross margin) and posts a **Discord alert**.
The user manually does the rest of the cycle (transfer to Upbit → sell into
the Kimchi premium → buy back on Gate → repay loan).

Original Korean prompt summary:
> "업비트 코인 신규 상장 공지 빔을 활용한 매매 전략. Gate.io에서 신규 상장 공지
> 즉시 해당 코인을 loan에서 테더 담보로 대출받아 업비트에 보낸 뒤 거래소 간
> 가격 갭이 크게 발생할 때 업비트에서 매도 및 게이트에서 매수 후 상환 전략."

## 2. Decisions made during the planning session

| # | Question | User's choice |
|---|----------|---------------|
| 1 | Hedge mechanism | **User's own proposal: Gate.io USDT-collateral cross-margin borrow** (not perp short, not pre-positioning) |
| 2 | Scope of automation | **Announcement detection → borrow → Discord alert.** Transfer/sell/repay are manual. |
| 3 | Code style | **Lowest possible latency**, reuse polymarket_arbitrage patterns |
| 4 | Market filter | **KRW-market listings only.** BTC-only and USDT-only listings are skipped (still recorded as seen). |
| 5 | Deploy target | **User's own Windows desktop, 24/7** |

## 3. Architecture in one diagram

```
Upbit Announce API ─┐ (race-poll, ETag, 250ms)
                    ├─► UpbitNoticeListener ─► parse_listing()
Upbit Announce API ─┘                            │
                                                 ▼
                                      KRW in markets?
                                          │      │
                                         no     yes
                                          │      │
                                  seen_ids│      ▼
                                          │  on_listing()
                                          │      │
                                          │      ├─► Gate.borrow_cross()  (hot path)
                                          │      ├─► Gate.get_spot_price() (parallel)
                                          │      └─► Resolver.candidate_networks()
                                          │             │
                                          ▼             ▼
                                       skip      DiscordAlerter.fire()
```

## 4. Module map

Files under `upbit_listing_arbitrage/`:

| File | Purpose |
|------|---------|
| `config.py` | dotenv + constants. `TARGET_MARKETS = frozenset({"KRW"})` |
| `upbit_notice_listener.py` | Race-poll Upbit, ETag, `parse_listing()`, KRW filter, idempotency via `state.json` |
| `gate_margin_client.py` | HMAC-SHA512 v4 signing, `borrow_cross()`, dry-run mode, TLS/auth warmup |
| `coin_resolver.py` | Gate USDT-pair lookup, Upbit↔Gate withdraw-network intersection, 5-min refresh |
| `discord_alerter.py` | `fire()` returns asyncio.Task; rich embed; never blocks hot path |
| `main.py` | Orchestrator. asyncio + (optional) uvloop. Single-coin asyncio.Lock. Signal handlers. |
| `tests/test_parse_listing.py` | 9 cases — KRW/BTC/USDT, BTC-USDT-only skip, deposit/maintenance/warning rejects |
| `.env.example` | Template of every env var |
| `.gitignore` | Excludes `.env` and `state.json` |
| `requirements.txt` | `aiohttp`, `orjson`, `python-dotenv`, `uvloop` (Linux/macOS only) |

## 5. Branch & remote

- Branch: **`claude/upbit-arbitrage-strategy-Amr5X`**
- Remote: GitHub `jqeqee/temp1`
- All work lives on this branch. Stay on it unless the user asks otherwise.

## 6. Plan file

The full design plan is at `/root/.claude/plans/adaptive-orbiting-cocke.md`
on the originating machine. The high-impact bits are restated in this file
and in `CLAUDE.md` at the repo root, so a fresh session doesn't need it.

## 7. Manual steps that only the user can do

These cannot be automated by Claude on the user's machine — the user must
do them in a browser / terminal:

1. **Install Python 3.10+** from https://python.org (check "Add to PATH")
2. **Create Gate.io API key** at https://www.gate.io/myaccount/api_key_manage
   - Permissions: **Spot Trade + Margin Trade + Wallet (Read)**
   - **Do NOT** enable Withdraw
   - IP whitelist: their public IP (check at https://ifconfig.me)
3. **Create Discord webhook** in their Discord server (Channel Settings →
   Integrations → Webhooks → New Webhook → Copy URL)
4. **Edit `upbit_listing_arbitrage\.env`** with the three values above
5. **Deposit USDT** to Gate.io cross-margin account (only after DRY_RUN
   validation period)
6. **Confirm Task Scheduler** prompt to elevate to admin

## 8. What Claude should auto-do on Windows

When a new session starts on the user's Windows desktop:

```powershell
# from repo root (e.g. C:\Users\Me\temp1)
cd upbit_listing_arbitrage
.\setup.ps1
```

`setup.ps1` will:
- Check Python version
- Create `.venv\`
- Install requirements (uvloop is auto-skipped on Windows)
- Copy `.env.example` → `.env` if missing
- Run pytest to confirm parse_listing works
- Print next-step instructions

Then ask the user to fill `.env`, run `test_discord.py` smoke test, do a
DRY_RUN foreground run, and finally import `task_scheduler.xml`.

## 9. Things explicitly out of scope

- Auto-withdrawing from Gate to Upbit (security risk; Gate withdraw permission
  should be off)
- Auto-selling on Upbit (no Upbit API integration)
- Auto-repay of Gate loan
- Hedge with perp futures (user chose loan instead)
- Pre-positioning coin inventory

## 10. Known risks already documented in plan

- Borrow pool empty (`borrowable=0`) — alert says `BORROW_UNAVAILABLE`
- APR spike — alert includes the rate, ceiling check
- Upbit deposit halted — `upbit_state` field in alert
- Network mismatch — alert shows network intersection; empty = transfer
  infeasible
- Cold-start replay of old notices — `COLD_START_MAX_AGE` (default 600s)
- Local desktop latency vs Seoul VPS — alert quality validates first, then
  user can decide to migrate later
