"""Offline tests for sign-in, the allowance messages and the fact sheet. The API is stubbed: no network.

Run: python3 -m pytest -q (or python3 tests/test_factsheet.py).
"""

import contextlib
import io
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KSTOCK_HOME"] = tempfile.mkdtemp(prefix="kstock-test-")

from kstock import __main__ as cli  # noqa: E402
from kstock import account, companies, config, factsheet, http  # noqa: E402

TOKEN = "tle_" + "x" * 40
UPGRADE = "https://thelightengine.github.io/kstock/?account=acc-1"

# Words a fact sheet must never use. (매수/매도 are allowed: insider trades are reported as facts.)
ADVICE = re.compile(r"추천|사세요|파세요|목표가|적정 ?주가|유망|호재|악재|저평가|고평가|급등 예상|수익 보장|좋은 회사")

DOC = {
    "schema": 1, "stock_code": "123450", "name": "가나전자", "market": "KOSDAQ", "corp_code": "00000001",
    "common_stock": None, "common_note": None, "industry": {"ksic": "26", "peers": 212}, "asof": "2026-12-02",
    "price": {"asof": "2026-12-02", "close": 41250, "marcap": 1_234_500_000_000, "shares": 29_927_273,
              "ret_1m": -3.2, "ret_3m": 12.5, "ret_1y": 40.1, "high_52w": 45000, "low_52w": 26100,
              "from_high": -8.3, "avg_value_20d": 8_400_000_000, "dilution_1y": 11.2},
    "valuation": {"per": 18.4, "pbr": 2.1},
    "fundamentals": {"period": "2026 Q3", "ttm_revenue": 512_300_000_000, "ttm_op_income": 61_000_000_000,
                     "ttm_net_income": 67_100_000_000, "assets": 800e9, "liabilities": 300e9, "equity": 500e9,
                     "current_assets": 400e9, "current_liabilities": 200e9, "capital_stock": 15e9,
                     "op_margin": 11.9, "net_margin": 13.1, "roe": 13.4, "debt_ratio": 60.0,
                     "current_ratio": 200.0, "rev_growth": 18.2, "op_growth": None, "loss_quarters": 0,
                     "profit_quarters": 3},
    "quarters": {"basis": "CFS", "rows": [
        {"year": 2026, "q": 3, "label": "26년 3분기", "revenue": 140e9, "revenue_yoy": 21.0, "revenue_note": None,
         "op_income": 18e9, "op_income_yoy": None, "op_income_note": "흑자 전환", "op_margin": 12.9},
        {"year": 2026, "q": 2, "label": "26년 2분기", "revenue": 128e9, "revenue_yoy": 15.5, "revenue_note": None,
         "op_income": 16e9, "op_income_yoy": 33.3, "op_income_note": None, "op_margin": 12.5}]},
    "rank": {"per": {"market": 61.0, "industry": 48.2}, "pbr": {"market": 70.0, "industry": None},
             "debt_ratio": {"market": 30.0, "industry": 35.0}, "marcap": {"market": 91.0, "industry": 88.0}},
    "rank_note": "…", "conditions": [{"key": "dilution", "text": "1년 사이 주식 수가 10% 넘게 늘어남(증자·CB 전환 등)"}],
    "insider": [{"date": "2026-11-20", "kind": "trade", "side": "buy", "who": "등기임원",
                 "line": "등기임원 · 장내매수 3,000주 · 1.2억", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1"}],
    "filings": [
        {"date": "2026-11-28", "title": "주요사항보고서(전환사채권발행결정)", "level": 3, "level_name": "큰 사안",
         "meaning": "나중에 주식으로 바꿀 수 있는 채권 발행", "corrected": False,
         "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=2"},
        {"date": "2026-11-14", "title": "분기보고서 (2026.09)", "level": 1, "level_name": "일상 공시",
         "meaning": "정기 보고서", "corrected": False, "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=3"}],
    "prices": {"columns": ["date", "close", "change_pct", "volume", "amount"], "rows": []},
    "terms": {"per": {"name": "PER (주가수익비율)", "means": "시가총액 ÷ 최근 1년 순이익", "read": "", "care": ""}},
    "sources": {"prices": "금융위원회 주식시세정보", "financials": "금융감독원 OpenDART 주요계정"},
    "notice": "투자 권유가 아닙니다. 공개 자료를 모아 보여 드리며, 판단과 책임은 이용자에게 있습니다.",
}


class FakeApi:
    """Replaces account.call: replies are queued per (method, path)."""

    def __init__(self, replies):
        self.replies = {k: list(v) for k, v in replies.items()}
        self.calls = []

    def __call__(self, method, path, body=None, auth=False, timeout=30):
        self.calls.append((method, path, body, auth and account.token()))
        queue = self.replies[(method, path)]
        return queue.pop(0) if len(queue) > 1 else queue[0]


@contextlib.contextmanager
def api(replies):
    fake, real = FakeApi(replies), account.call
    account.call = fake
    try:
        yield fake
    finally:
        account.call = real


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main(list(argv))
    return code, buf.getvalue()


def signed_in():
    path = config.home() / "account.json"
    path.write_text(json.dumps({"token": TOKEN, "login": "octo", "account_id": "acc-1"}))
    path.chmod(0o600)


def signed_out():
    (config.home() / "account.json").unlink(missing_ok=True)


# --- render ------------------------------------------------------------------------------------------------

def test_render_sections_and_numbers():
    out = factsheet.render(DOC)
    assert out.startswith("# 가나전자 123450 · 코스닥 · 전자부품·컴퓨터·영상·음향·통신장비 제조업")
    for part in ("41,250원", "1.2조", "18.4배", "업종 48 · 시장 61", "5,123억",
                 "흑자 전환", "+21.0%", "26년 3분기", "1년 사이 주식 수가 10% 넘게", "장내매수 3,000주",
                 "전환사채권발행결정", "같은 업종 212곳", "좋고 나쁨이 아닙니다", "## 출처"):
        assert part in out, part
    assert "분기보고서" not in out                    # routine filings drop out when larger ones exist
    assert out.rstrip().endswith("_" + DOC["notice"] + "_")
    assert not ADVICE.search(out)


def test_render_preferred_and_missing_values():
    d = json.loads(json.dumps(DOC))
    d.update(common_stock="123450", common_note="우선주입니다. 보통주 쪽 자료를 보세요.", quarters=None,
             valuation={"per": None, "pbr": None}, filings=[], insider=[], conditions=[])
    out = factsheet.render(d)
    assert "> 우선주입니다" in out and "(보통주 123450)" in out
    assert "| PER | – |" in out and "## 분기 실적" not in out and "공시 · 0건\n\n- 없음" in out


def test_number_formats():
    assert factsheet.won(1_234_500_000_000) == "1.2조"
    assert factsheet.won(345_600_000_000) == "3,456억"
    assert factsheet.won(-8_400_000_000) == "-84억"
    assert factsheet.won(950_000_000) == "9.5억"
    assert factsheet.pct(-0.0, signed=True) == "+0.0%" and factsheet.pct(None) == "–"
    assert factsheet.times(0.243) == "0.24배" and factsheet.times(18.43) == "18.4배"


# --- lookup ------------------------------------------------------------------------------------------------

def test_resolve_by_name_uses_the_api_list():
    listing = {"columns": ["stock_code", "name", "market"],
               "rows": [["005930", "삼성전자", "KOSPI"], ["005935", "삼성전자우", "KOSPI"],
                        ["009150", "삼성전기", "KOSPI"], ["123450", "가나전자", "KOSDAQ"]]}
    real = http.get_bytes
    http.get_bytes = lambda url, cache_key, max_age=None, timeout=30: json.dumps(listing).encode()
    try:
        assert factsheet.resolve("삼성전자") == "005930"
        assert factsheet.resolve("삼전") == "005930"
        assert factsheet.resolve("가나") == "123450"
        assert factsheet.resolve("005935") == "005935"
        try:
            factsheet.resolve("삼성")
            raise AssertionError("expected NotFound")
        except companies.NotFound as e:
            assert "여러 개" in str(e)
    finally:
        http.get_bytes = real


def test_not_ready_listing_is_an_api_error():
    real = http.get_bytes
    http.get_bytes = lambda *a, **k: b'{"error":"not_ready"}'
    try:
        factsheet.company_list()
        raise AssertionError("expected ApiError")
    except account.ApiError as e:
        assert "준비 중" in str(e)
    finally:
        http.get_bytes = real


# --- sign-in -----------------------------------------------------------------------------------------------

def test_login_flow_saves_private_token_and_never_prints_it():
    signed_out()
    with api({("POST", "/v1/auth/device"): [(200, {"device_code": "dev-1", "user_code": "ABCD-1234",
                                                   "verification_uri": "https://github.com/login/device",
                                                   "interval": 5, "expires_in": 900})]}):
        code, out = run("login")
    assert code == 0 and "ABCD-1234" in out and "github.com/login/device" in out and "login --wait" in out
    pending = config.home() / "login-pending.json"
    assert stat.S_IMODE(pending.stat().st_mode) == 0o600

    real_sleep = account.time.sleep
    account.time.sleep = lambda s: None
    try:
        with api({("POST", "/v1/auth/token"): [(202, {"status": "authorization_pending"}),
                                               (202, {"status": "slow_down", "interval": 10}),
                                               (200, {"status": "ok", "token": TOKEN,
                                                      "account": {"id": "acc-1", "login": "octo"}})],
                  ("GET", "/v1/me"): [(200, {"account": {"id": "acc-1", "login": "octo"}, "plan": "free",
                                             "month": "2026-12", "used": {"factsheet": 2},
                                             "limits": {"factsheet": 5}, "upgrade_url": UPGRADE})]}) as fake:
            code, out = run("login", "--wait")
    finally:
        account.time.sleep = real_sleep
    assert code == 0 and "로그인했습니다: octo" in out and "2/5" in out
    assert TOKEN not in out
    assert [c[2] for c in fake.calls[:3]] == [{"device_code": "dev-1"}] * 3
    saved = config.home() / "account.json"
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600 and json.loads(saved.read_text())["token"] == TOKEN
    assert not pending.exists()


def test_login_denied_clears_pending():
    signed_out()
    (config.home() / "login-pending.json").write_text(json.dumps({"device_code": "d", "interval": 1,
                                                                  "expires_at": 9e12}))
    with api({("POST", "/v1/auth/token"): [(400, {"status": "access_denied"})]}):
        code, out = run("login", "--wait")
    assert code == 1 and "취소" in out and not (config.home() / "login-pending.json").exists()


def test_fact_requires_login():
    signed_out()
    code, out = run("fact", "005930")
    assert code == 1 and "로그인" in out


# --- fact sheet and allowance ------------------------------------------------------------------------------

def test_fact_prints_sheet_with_bearer_token():
    signed_in()
    with api({("GET", "/v1/company/123450"): [(200, DOC)]}) as fake:
        code, out = run("fact", "123450")
    assert code == 0 and "# 가나전자 123450" in out
    assert fake.calls == [("GET", "/v1/company/123450", None, TOKEN)]


def test_fact_limit_shows_message_and_upgrade_link_once():
    signed_in()
    msg = "이번 달 무료 기업 팩트시트 5개를 모두 보셨습니다."
    with api({("GET", "/v1/company/123450"): [(402, {"error": "limit", "message": msg, "upgrade_url": UPGRADE})]}):
        code, out = run("fact", "123450")
    assert code == 3 and msg in out and out.count(UPGRADE) == 1


def test_expired_session_is_forgotten():
    signed_in()
    with api({("GET", "/v1/me"): [(401, {"error": "login_required", "message": "로그인이 필요합니다."})]}):
        code, out = run("plan")
    assert code == 1 and "로그인" in out and account.saved() is None


def test_logout_ends_server_session():
    signed_in()
    with api({("POST", "/v1/auth/logout"): [(200, {"status": "ok"})]}) as fake:
        code, out = run("logout")
    assert code == 0 and "octo" in out and account.saved() is None
    assert fake.calls == [("POST", "/v1/auth/logout", None, TOKEN)]


def test_skill_and_messages_carry_no_advice():
    skill = (ROOT / "skills" / "factsheet" / "SKILL.md").read_text()
    assert "투자 권유가 아닌 자료 정리" in skill and "once" in skill
    for text in (cli.__doc__, factsheet.__doc__):
        assert not ADVICE.search(text or "")


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for n, f in fns:
        f()
        print("ok", n)
    print(f"{len(fns)} passed")
