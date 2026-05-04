"""Seoul -> Tokyo round-trip flight price monitor with Discord webhook alerts.

Polls Amadeus Flight Offers Search across configured origin/destination pairs,
compares the minimum to a persisted baseline, and posts to a Discord webhook
whenever a new all-time low is observed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


load_dotenv()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

AMADEUS_API_KEY = os.getenv("AMADEUS_API_KEY", "")
AMADEUS_API_SECRET = os.getenv("AMADEUS_API_SECRET", "")
AMADEUS_ENV = os.getenv("AMADEUS_ENV", "test").strip().lower()
AMADEUS_BASE = (
    "https://test.api.amadeus.com"
    if AMADEUS_ENV != "prod"
    else "https://api.amadeus.com"
)

DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")

DEPARTURE_DATE = os.getenv("DEPARTURE_DATE", "2026-06-03")
RETURN_DATE = os.getenv("RETURN_DATE", "2026-06-07")
ORIGINS = [s.strip().upper() for s in os.getenv("ORIGINS", "GMP,ICN").split(",") if s.strip()]
DESTINATIONS = [s.strip().upper() for s in os.getenv("DESTINATIONS", "HND,NRT").split(",") if s.strip()]
ADULTS = int(os.getenv("ADULTS", "1"))
TRAVEL_CLASS = os.getenv("TRAVEL_CLASS", "ECONOMY").upper()
CURRENCY = os.getenv("CURRENCY", "KRW").upper()
NON_STOP = os.getenv("NON_STOP", "false").lower() == "true"

INTERVAL_MINUTES = int(os.getenv("INTERVAL_MINUTES", "60"))
STATE_FILE = Path(os.getenv("STATE_FILE", "state.json"))


# ---------------------------------------------------------------------------
# Amadeus client
# ---------------------------------------------------------------------------

_token_cache: dict[str, Any] = {"access_token": None, "expires_at": 0.0}


def get_amadeus_token() -> str:
    now = time.time()
    if _token_cache["access_token"] and _token_cache["expires_at"] - 60 > now:
        return _token_cache["access_token"]

    if not AMADEUS_API_KEY or not AMADEUS_API_SECRET:
        raise RuntimeError("AMADEUS_API_KEY / AMADEUS_API_SECRET are required")

    resp = requests.post(
        f"{AMADEUS_BASE}/v1/security/oauth2/token",
        data={
            "grant_type": "client_credentials",
            "client_id": AMADEUS_API_KEY,
            "client_secret": AMADEUS_API_SECRET,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    _token_cache["access_token"] = data["access_token"]
    _token_cache["expires_at"] = now + float(data.get("expires_in", 1799))
    return _token_cache["access_token"]


@dataclass
class Offer:
    origin: str
    destination: str
    price_total: float
    currency: str
    carriers: list[str]
    summary: str

    def label(self) -> str:
        return f"{self.origin}->{self.destination} {','.join(self.carriers) or '?'} {self.summary}"


def _summarize_itineraries(itineraries: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for it in itineraries:
        segs = it.get("segments", [])
        if not segs:
            continue
        dep = segs[0].get("departure", {})
        arr = segs[-1].get("arrival", {})
        stops = len(segs) - 1
        stop_label = "direct" if stops == 0 else f"{stops} stop"
        parts.append(
            f"{dep.get('iataCode', '?')} {dep.get('at', '')[:16]} -> "
            f"{arr.get('iataCode', '?')} {arr.get('at', '')[:16]} ({stop_label})"
        )
    return " | ".join(parts)


def _collect_carriers(itineraries: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for it in itineraries:
        for seg in it.get("segments", []):
            code = seg.get("carrierCode")
            if code and code not in seen:
                seen.append(code)
    return seen


def search_offers(token: str, origin: str, destination: str) -> list[Offer]:
    params = {
        "originLocationCode": origin,
        "destinationLocationCode": destination,
        "departureDate": DEPARTURE_DATE,
        "returnDate": RETURN_DATE,
        "adults": ADULTS,
        "travelClass": TRAVEL_CLASS,
        "currencyCode": CURRENCY,
        "nonStop": "true" if NON_STOP else "false",
        "max": 20,
    }
    resp = requests.get(
        f"{AMADEUS_BASE}/v2/shopping/flight-offers",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json().get("data", [])

    offers: list[Offer] = []
    for raw in payload:
        price = raw.get("price", {})
        try:
            total = float(price.get("grandTotal") or price.get("total"))
        except (TypeError, ValueError):
            continue
        itineraries = raw.get("itineraries", [])
        offers.append(
            Offer(
                origin=origin,
                destination=destination,
                price_total=total,
                currency=price.get("currency", CURRENCY),
                carriers=_collect_carriers(itineraries),
                summary=_summarize_itineraries(itineraries),
            )
        )
    return offers


def find_cheapest(token: str) -> Offer | None:
    all_offers: list[Offer] = []
    for origin in ORIGINS:
        for dest in DESTINATIONS:
            try:
                all_offers.extend(search_offers(token, origin, dest))
            except requests.HTTPError as e:
                body = e.response.text[:300] if e.response is not None else ""
                print(f"[warn] {origin}->{dest} HTTP {e.response.status_code if e.response else '?'}: {body}", file=sys.stderr)
            except requests.RequestException as e:
                print(f"[warn] {origin}->{dest} request failed: {e}", file=sys.stderr)
    if not all_offers:
        return None
    return min(all_offers, key=lambda o: o.price_total)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        print(f"[warn] could not read state file: {e}", file=sys.stderr)
        return {}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def build_purchase_link(offer: Offer) -> str:
    q = (
        f"Flights from {offer.origin} to {offer.destination} "
        f"on {DEPARTURE_DATE} returning {RETURN_DATE}"
    )
    return "https://www.google.com/travel/flights?" + urllib.parse.urlencode({"q": q})


def _format_price(value: float, currency: str) -> str:
    if currency == "KRW":
        return f"{value:,.0f} {currency}"
    return f"{value:,.2f} {currency}"


def send_discord(
    webhook_url: str,
    offer: Offer,
    prev_min: float | None,
    *,
    is_baseline: bool = False,
) -> None:
    if not webhook_url:
        print("[warn] DISCORD_WEBHOOK_URL is not set; skipping notification", file=sys.stderr)
        return

    link = build_purchase_link(offer)
    if is_baseline:
        title = "기준가 캡처"
        description = "최초 실행 - 현재 최저가를 baseline으로 저장했어요."
        color = 0x808080
    else:
        title = "신규 최저가 발견"
        description = "이전 최저가보다 더 싼 항공권이 나타났어요."
        color = 0x2ECC71

    fields = [
        {"name": "현재 최저가", "value": _format_price(offer.price_total, offer.currency), "inline": True},
    ]
    if prev_min is not None:
        savings = prev_min - offer.price_total
        fields.append(
            {"name": "이전 최저가", "value": _format_price(prev_min, offer.currency), "inline": True}
        )
        if savings > 0:
            fields.append(
                {"name": "절감액", "value": _format_price(savings, offer.currency), "inline": True}
            )
    fields.extend(
        [
            {"name": "구간", "value": f"{offer.origin} -> {offer.destination}", "inline": True},
            {"name": "항공사", "value": ", ".join(offer.carriers) or "-", "inline": True},
            {"name": "여정", "value": offer.summary or "-", "inline": False},
            {"name": "구매 링크", "value": f"[Google Flights에서 보기]({link})", "inline": False},
        ]
    )

    payload = {
        "embeds": [
            {
                "title": title,
                "description": description,
                "color": color,
                "fields": fields,
                "footer": {
                    "text": f"{DEPARTURE_DATE} -> {RETURN_DATE} · {TRAVEL_CLASS} · {ADULTS} adult(s)"
                },
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ]
    }

    resp = requests.post(webhook_url, json=payload, timeout=20)
    if resp.status_code >= 300:
        print(f"[warn] Discord webhook returned {resp.status_code}: {resp.text[:300]}", file=sys.stderr)
        resp.raise_for_status()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


def run_once() -> None:
    print(f"[{datetime.now().isoformat(timespec='seconds')}] checking prices...", flush=True)
    token = get_amadeus_token()
    cheapest = find_cheapest(token)
    if cheapest is None:
        print("[warn] no offers returned across all origin/destination pairs", file=sys.stderr)
        return

    print(
        f"  cheapest: {_format_price(cheapest.price_total, cheapest.currency)} "
        f"[{cheapest.label()}]",
        flush=True,
    )

    state = load_state(STATE_FILE)
    prev_min = state.get("min_price")

    if prev_min is None:
        send_discord(DISCORD_WEBHOOK_URL, cheapest, None, is_baseline=True)
        save_state(
            STATE_FILE,
            {
                "min_price": cheapest.price_total,
                "currency": cheapest.currency,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "offer_summary": cheapest.label(),
            },
        )
        print("  -> baseline captured", flush=True)
        return

    if cheapest.price_total < float(prev_min):
        send_discord(DISCORD_WEBHOOK_URL, cheapest, float(prev_min))
        save_state(
            STATE_FILE,
            {
                "min_price": cheapest.price_total,
                "currency": cheapest.currency,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "offer_summary": cheapest.label(),
            },
        )
        print(f"  -> new low (was {_format_price(float(prev_min), cheapest.currency)})", flush=True)
    else:
        print(
            f"  -> no change (current floor {_format_price(float(prev_min), cheapest.currency)})",
            flush=True,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Seoul<->Tokyo flight price monitor")
    parser.add_argument("--once", action="store_true", help="Run a single check and exit")
    args = parser.parse_args()

    if args.once:
        try:
            run_once()
        except Exception as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1
        return 0

    interval = max(1, INTERVAL_MINUTES) * 60
    print(f"starting loop, interval = {INTERVAL_MINUTES} min", flush=True)
    while True:
        try:
            run_once()
        except KeyboardInterrupt:
            print("\nstopped by user", flush=True)
            return 0
        except Exception as e:
            print(f"[error] cycle failed: {e}", file=sys.stderr)
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\nstopped by user", flush=True)
            return 0


if __name__ == "__main__":
    sys.exit(main())
