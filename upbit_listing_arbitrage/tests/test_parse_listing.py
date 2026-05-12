"""Tests for upbit_notice_listener.parse_listing.

Run with: python -m pytest upbit_listing_arbitrage/tests -q
"""

from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from upbit_listing_arbitrage.upbit_notice_listener import parse_listing


def test_krw_btc_usdt_listing():
    title = "[거래] 신규 거래지원 안내 (SUI KRW, BTC, USDT 마켓)"
    res = parse_listing(title)
    assert res is not None
    sym, markets = res
    assert sym == "SUI"
    assert markets == frozenset({"KRW", "BTC", "USDT"})


def test_btc_usdt_only_listing_parses_but_no_krw():
    """Parses but the listener should skip when KRW not in markets."""
    title = "[거래] 신규 거래지원 안내 (XYZ BTC, USDT 마켓)"
    res = parse_listing(title)
    assert res is not None
    sym, markets = res
    assert sym == "XYZ"
    assert "KRW" not in markets
    assert markets == frozenset({"BTC", "USDT"})


def test_krw_only_listing():
    title = "[거래] 신규 거래지원 안내 (ABC KRW 마켓)"
    res = parse_listing(title)
    assert res is not None
    sym, markets = res
    assert sym == "ABC"
    assert markets == frozenset({"KRW"})


def test_deposit_notice_rejected():
    title = "[입금] FOO 입금 일시 중단 안내"
    assert parse_listing(title) is None


def test_maintenance_rejected():
    title = "정기 점검 안내"
    assert parse_listing(title) is None


def test_warning_designation_rejected():
    title = "거래 유의 종목 지정 안내 (DOGE)"
    assert parse_listing(title) is None


def test_random_unrelated_title():
    title = "공지사항: 이벤트 안내"
    assert parse_listing(title) is None


def test_pair_slash_form():
    title = "[거래] 신규 거래지원 (SUI/KRW)"
    res = parse_listing(title)
    assert res is not None
    sym, markets = res
    assert sym == "SUI"
    assert "KRW" in markets


def test_empty_title():
    assert parse_listing("") is None
    assert parse_listing(None) is None  # type: ignore[arg-type]
