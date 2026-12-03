"""Offline tests: no network, no API key. Run: python3 -m pytest -q (or python3 tests/test_kstock.py)."""

import json
import os
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KSTOCK_HOME"] = tempfile.mkdtemp(prefix="kstock-test-")

from kstock import __main__ as cli  # noqa: E402
from kstock import companies, config, filings, http, radar, store  # noqa: E402

CORPCODE = """<?xml version="1.0" encoding="UTF-8"?><result>
<list><corp_code>00126380</corp_code><corp_name>삼성전자</corp_name><stock_code>005930</stock_code></list>
<list><corp_code>00164779</corp_code><corp_name>SK하이닉스</corp_name><stock_code>000660</stock_code></list>
<list><corp_code>00126371</corp_code><corp_name>삼성전기</corp_name><stock_code>009150</stock_code></list>
<list><corp_code>00126229</corp_code><corp_name>삼성물산</corp_name><stock_code>000830</stock_code></list>
<list><corp_code>00149655</corp_code><corp_name>삼성물산</corp_name><stock_code>028260</stock_code></list>
<list><corp_code>00999999</corp_code><corp_name>비상장회사</corp_name><stock_code> </stock_code></list>
<list><corp_code>00164742</corp_code><corp_name>현대자동차</corp_name><stock_code>005380</stock_code></list>
<list><corp_code>00137997</corp_code><corp_name>현대차증권</corp_name><stock_code>001500</stock_code></list>
<list><corp_code>00888888</corp_code><corp_name>에이치디현대</corp_name><stock_code>267250</stock_code></list>
</result>""".encode()

DAY = date(2026, 12, 1)


def raw(no, name, code, title, cls="Y", day=DAY):
    return {"rcept_no": no, "rcept_dt": day.strftime("%Y%m%d"), "corp_code": "0", "stock_code": code,
            "corp_name": name, "corp_cls": cls, "report_nm": title, "flr_nm": name, "rm": ""}


def fresh_db():
    db = store.connect(Path(tempfile.mkdtemp()) / "t.db")
    rows = [dict(r, stamp="2099-01-01T00:00:00Z", active=int(r["stock_code"] != "000830"))
            for r in companies.parse(CORPCODE)]                              # 000830: the old, delisted 삼성물산
    db.executemany("""INSERT INTO companies (stock_code, corp_code, name, active, updated_at)
                      VALUES (:stock_code, :corp_code, :name, :active, :stamp)""", rows)
    filings.save(db, [filings.to_row(r) for r in [
        raw("1", "삼성전자", "005930", "분기보고서 (2026.09)"),
        raw("2", "에이치디현대", "267250", "주요사항보고서(유상증자결정)"),
        raw("3", "SK하이닉스", "000660", "[기재정정]단일판매ㆍ공급계약체결"),
        raw("4", "삼성전기", "009150", "주요사항보고서(전환사채권발행결정)", cls="K"),
        raw("5", "삼성전기", "009150", "기타경영사항(자율공시)", cls="K"),
    ]])
    db.execute("INSERT INTO fetched_days VALUES (?, 1)", (DAY.isoformat(),))   # no network needed
    db.commit()
    return db


# --- classification -------------------------------------------------------------------------------------

def test_classify():
    assert filings.classify("주요사항보고서(유상증자결정)") == ("rights_offering", 3, 0)
    assert filings.classify("[기재정정]주요사항보고서(전환사채권발행결정)") == ("convertible", 3, 1)
    assert filings.classify("유상증자결정(종속회사의주요경영사항)")[1] == 2          # subsidiary: capped
    assert filings.classify("주권매매거래정지해제 (액면병합 주권 변경상장)")[0] == "share_split"
    assert filings.classify("증권발행결과(자율공시) (제3자배정 유상증자)")[0] == "offering_followup"
    assert filings.classify("단일판매ㆍ공급계약체결") == ("supply_contract", 2, 0)
    assert filings.classify("단일판매 ㆍ 공급계약 체결") == ("supply_contract", 2, 0)   # spaces ignored
    assert filings.classify("전환가액의조정")[0] == "cb_reset"
    assert filings.classify("매매거래정지해제")[1] == 2                                  # lifted: not large
    assert filings.classify("일괄신고추가서류(파생결합사채)") == ("other", 0, 0)
    assert filings.classify(None) == ("other", 0, 0)


def test_every_class_has_meaning_and_valid_level():
    for tag, level, pats, meaning in filings.CLASSES:
        assert meaning and pats and level in filings.LEVEL_NAMES, tag


def test_subsidiary_meaning_says_so():
    own = filings.meaning("rights_offering", "주요사항보고서(유상증자결정)")
    sub = filings.meaning("rights_offering", "유상증자결정(종속회사의 주요경영사항)")
    assert not own.startswith("종속회사") and sub.startswith("종속회사(자회사)의 사안") and sub.endswith(own)


def test_to_row():
    r = filings.to_row(raw("20261201000123", "삼성전자", "005930 ", "  분기보고서   (2026.09) "))
    assert r["rcept_dt"] == "2026-12-01" and r["stock_code"] == "005930"
    assert r["report_nm"] == "분기보고서 (2026.09)" and r["tag"] == "periodic_report"


# --- data, not advice -------------------------------------------------------------------------------------

ADVICE = re.compile(r"추천|매수|매도|사세요|파세요|목표가|유망|호재|악재|급등 예상|수익 보장")


def test_no_advice_language_anywhere():
    texts = [m for *_, m in filings.CLASSES] + [radar.NOTICE, radar.SOURCE] + list(filings.LEVEL_NAMES.values())
    for t in texts:
        assert not ADVICE.search(t), t
    db = fresh_db()
    db.execute("INSERT INTO watchlist (stock_code) VALUES ('005930')")
    out = radar.render(radar.build(db, DAY, DAY, min_level=0))
    assert not ADVICE.search(out)
    assert "투자 권유가 아니" in out and "DART" in out


# --- companies --------------------------------------------------------------------------------------------

def test_parse_keeps_listed_only():
    codes = {r["stock_code"] for r in companies.parse(CORPCODE)}
    assert codes == {"005930", "000660", "009150", "267250", "005380", "001500", "000830", "028260"}


def test_find():
    db = fresh_db()
    assert companies.find(db, "005930")["name"] == "삼성전자"
    assert companies.find(db, "삼성전자")["stock_code"] == "005930"          # exact beats partial (삼성전기)
    assert companies.find(db, "sk하이닉스")["stock_code"] == "000660"        # case-insensitive
    assert companies.find(db, "에이치디현")["stock_code"] == "267250"        # single partial match
    assert companies.find(db, "삼성물산")["stock_code"] == "028260"          # the listed one, not the 2015 one
    assert companies.find(db, "000830")["name"] == "삼성물산"                # delisted: still found by code
    assert companies.find(db, "현대차")["stock_code"] == "005380"            # everyday name, not 현대차증권
    assert companies.find(db, "현대차증권")["stock_code"] == "001500"
    for bad in ("삼성", "현대", "없는회사", "123456"):
        try:
            companies.find(db, bad)
            raise AssertionError(bad)
        except companies.NotFound:
            pass


# --- radar ------------------------------------------------------------------------------------------------

def test_build_sorts_watchlist_and_market():
    db = fresh_db()
    db.execute("INSERT INTO watchlist (stock_code) VALUES ('000660')")
    rep = radar.build(db, DAY, DAY, min_level=3)
    assert rep["total"] == 5 and rep["corrected"] == 1
    assert rep["counts"] == {"큰 사안": 2, "눈여겨볼 사안": 1, "일상 공시": 1, "기타": 1}
    assert [w["company"] for w in rep["watchlist"]] == ["SK하이닉스"]
    tags = [g["tag"] for g in rep["market"]]
    assert set(tags) == {"rights_offering", "convertible"}
    assert all(it["link"].startswith("https://dart.fss.or.kr/") for g in rep["market"] for it in g["items"])
    json.dumps(rep, ensure_ascii=False)                                    # JSON-safe


def test_watched_company_not_repeated_in_market():
    db = fresh_db()
    db.execute("INSERT INTO watchlist (stock_code) VALUES ('267250')")
    rep = radar.build(db, DAY, DAY, min_level=3)
    assert all(it["company"] != "에이치디현대" for g in rep["market"] for it in g["items"])


def test_render_empty_watchlist_hint():
    out = radar.render(radar.build(fresh_db(), DAY, DAY))
    assert "# 공시 레이더 · 2026-12-01 (화)" in out and "watch add" in out


# --- network layer (stubbed) ------------------------------------------------------------------------------

def test_api_key_never_in_cache_key(monkeypatch=None):
    os.environ["OPENDART_API_KEY"] = "K" * 40
    seen = []

    def fake(url, cache_key, max_age=None, timeout=30):
        seen.append((url, cache_key, max_age))
        return json.dumps({"status": "000", "total_page": 1, "list": [raw("9", "삼성전자", "005930", "배당결정")]})

    real, http.get_text = http.get_text, fake
    try:
        db = fresh_db()
        assert filings.fetch_day(db, DAY - timedelta(days=1)) == 2                 # one row per market (Y, K)
        assert filings.fetch_day(db, DAY - timedelta(days=1)) == 0                 # finished day: not fetched again
    finally:
        http.get_text = real
        del os.environ["OPENDART_API_KEY"]
    assert len(seen) == 2
    for url, key, max_age in seen:
        assert "crtfc_key=" + "K" * 40 in url and "K" * 40 not in key and max_age is None


def test_missing_key_message():
    os.environ.pop("OPENDART_API_KEY", None)
    try:
        config.dart_key()
        raise AssertionError("expected ConfigError")
    except config.ConfigError as e:
        assert "opendart.fss.or.kr" in str(e)


def test_cli_rejects_bad_days(capsys=None):
    assert cli.main(["radar", "--days", "40"]) == 2


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for n, f in fns:
        f()
        print("ok", n)
    print(f"{len(fns)} passed")
