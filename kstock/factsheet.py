"""기업 팩트시트: one company on one page, from the data The Light Engine computes every night.

The numbers come from the API as they were computed (prices, DART financials, filings, insider reports); this
module only lays them out in Korean. It never ranks companies as picks, predicts, or calls a value good or bad.
Percentiles are shown as "where this value sits" with the API's own note that a rank is size, not quality.
"""

import json
import re

from . import account, companies, http

LIST_MAX_AGE = 12 * 3600

# 한국표준산업분류(KSIC) 10차 중분류. The API groups peers by the first two digits of DART's 업종코드.
KSIC = {
    "01": "농업", "02": "임업", "03": "어업", "05": "석탄·원유·천연가스 광업", "06": "금속 광업",
    "07": "비금속광물 광업", "08": "광업 지원 서비스업", "10": "식료품 제조업", "11": "음료 제조업",
    "12": "담배 제조업", "13": "섬유제품 제조업", "14": "의복·모피제품 제조업", "15": "가죽·가방·신발 제조업",
    "16": "목재·나무제품 제조업", "17": "펄프·종이 제조업", "18": "인쇄·기록매체 복제업",
    "19": "코크스·석유정제품 제조업", "20": "화학물질·화학제품 제조업", "21": "의료용 물질·의약품 제조업",
    "22": "고무·플라스틱제품 제조업", "23": "비금속 광물제품 제조업", "24": "1차 금속 제조업",
    "25": "금속가공제품 제조업", "26": "전자부품·컴퓨터·영상·음향·통신장비 제조업",
    "27": "의료·정밀·광학기기 제조업", "28": "전기장비 제조업", "29": "기타 기계·장비 제조업",
    "30": "자동차·트레일러 제조업", "31": "기타 운송장비 제조업", "32": "가구 제조업", "33": "기타 제품 제조업",
    "34": "산업용 기계·장비 수리업", "35": "전기·가스·증기 공급업", "36": "수도업", "37": "하수·폐수 처리업",
    "38": "폐기물 처리·원료 재생업", "39": "환경 정화·복원업", "41": "종합 건설업", "42": "전문직별 공사업",
    "45": "자동차·부품 판매업", "46": "도매·상품 중개업", "47": "소매업", "49": "육상 운송업",
    "50": "수상 운송업", "51": "항공 운송업", "52": "창고·운송관련 서비스업", "55": "숙박업",
    "56": "음식점·주점업", "58": "출판업", "59": "영상·오디오 제작·배급업", "60": "방송업",
    "61": "우편·통신업", "62": "컴퓨터 프로그래밍·시스템 통합업", "63": "정보서비스업", "64": "금융업",
    "65": "보험·연금업", "66": "금융·보험 관련 서비스업", "68": "부동산업", "70": "연구개발업",
    "71": "전문 서비스업", "72": "건축기술·엔지니어링 서비스업", "73": "기타 전문·과학·기술 서비스업",
    "74": "사업시설 관리·조경 서비스업", "75": "사업 지원 서비스업", "76": "임대업(부동산 제외)",
    "84": "공공행정", "85": "교육 서비스업", "86": "보건업", "87": "사회복지 서비스업",
    "90": "창작·예술·여가 서비스업", "91": "스포츠·오락 서비스업", "94": "협회·단체",
    "95": "개인·소비용품 수리업", "96": "기타 개인 서비스업",
}
MARKETS = {"Y": "코스피", "K": "코스닥", "KOSPI": "코스피", "KOSDAQ": "코스닥"}
FILINGS_SHOWN = 12
INSIDER_SHOWN = 10


# --------------------------------------------------------------------------- lookup

def company_list():
    """[{stock_code, name, market, active}] of every company the API has a fact sheet for (cached 12 hours)."""
    try:
        raw = http.get_bytes(account.base() + "/v1/companies", cache_key="api:/v1/companies", max_age=LIST_MAX_AGE)
    except http.FetchError as e:
        if "HTTP 503" in str(e):
            raise account.ApiError("자료를 준비 중입니다. 잠시 후 다시 시도해 주세요.") from None
        raise
    try:
        doc = json.loads(raw)
        cols = doc["columns"]
    except (ValueError, KeyError):
        http._cache_path("api:/v1/companies").unlink(missing_ok=True)       # e.g. "not ready yet": don't keep it
        raise account.ApiError("자료를 준비 중입니다. 잠시 후 다시 시도해 주세요.") from None
    return [dict(zip(cols, r), active=1) for r in doc["rows"]]


def resolve(query):
    """A 6-character code as given, else the one listed company the name matches."""
    q = (query or "").strip()
    if re.fullmatch(r"[0-9A-Z]{6}", q.upper()):
        return q.upper()
    return companies.match(company_list(), q)["stock_code"]


def fetch(code):
    """The fact sheet JSON. Counts toward the free monthly allowance the first time this month."""
    return account.get(f"/v1/company/{code}")


# --------------------------------------------------------------------------- formatting

def won(v):
    """1234567890000 → '1.2조', 345600000000 → '3,456억', 12_000_000 → '0.1억'."""
    if v is None:
        return "–"
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e12:
        return f"{sign}{a / 1e12:,.1f}조"
    if a >= 1e10:
        return f"{sign}{a / 1e8:,.0f}억"
    return f"{sign}{a / 1e8:,.1f}".removesuffix(".0") + "억"


def pct(v, signed=False):
    if v is None:
        return "–"
    v = 0.0 if v == 0 else v                          # no "-0.0%"
    return f"{v:+.1f}%" if signed else f"{v:.1f}%"


def times(v):
    return "–" if v is None else f"{v:.2f}배" if v < 10 else f"{v:.1f}배"


def where(rank, key):
    """'업종 72 · 시장 65' (percentile from the bottom), or '' when neither exists."""
    r = (rank or {}).get(key) or {}
    parts = [f"업종 {r['industry']:.0f}" if r.get("industry") is not None else None,
             f"시장 {r['market']:.0f}" if r.get("market") is not None else None]
    return " · ".join(p for p in parts if p)


def _row(label, value, rank=None, key=None):
    return f"| {label} | {value} | {where(rank, key) if key else ''} |"


def _yoy(q, acc):
    if q.get(acc + "_note"):
        return q[acc + "_note"]
    return pct(q.get(acc + "_yoy"), signed=True)


# --------------------------------------------------------------------------- render

def render(d):
    rank = d.get("rank") or {}
    p, v, f = d.get("price") or {}, d.get("valuation") or {}, d.get("fundamentals") or {}
    ind = (d.get("industry") or {}).get("ksic")
    market = MARKETS.get(d.get("market"), d.get("market") or "")
    head = f"# {d['name']} {d['stock_code']} · {market}"
    if ind:
        head += f" · {KSIC.get(ind, '업종 ' + ind)}"
    out = [head, "", f"기준: {d.get('asof')} 종가 · 재무 {f.get('period') or '–'} · 자료 정리이며 투자 권유가 아닙니다."]
    if d.get("common_note"):
        out += ["", f"> {d['common_note']} (보통주 {d.get('common_stock')})"]

    out += ["", "## 주가", "", "| 항목 | 값 | 위치 (0–100) |", "|---|---|---|",
            _row("종가", f"{p['close']:,}원" if p.get("close") else "–"),
            _row("시가총액", won(p.get("marcap")), rank, "marcap"),
            _row("1개월 · 3개월 · 1년", " · ".join(pct(p.get(k), True) for k in ("ret_1m", "ret_3m", "ret_1y"))),
            _row("52주 최고 · 최저", f"{p['high_52w']:,} · {p['low_52w']:,}원" if p.get("high_52w") else "–"),
            _row("52주 고점 대비", pct(p.get("from_high"), True)),
            _row("일평균 거래대금(20일)", won(p.get("avg_value_20d")), rank, "avg_value_20d"),
            _row("1년 주식 수 증가율", pct(p.get("dilution_1y"), True))]

    out += ["", f"## 재무 · 최근 1년 ({f.get('period') or '–'} 기준)", "", "| 항목 | 값 | 위치 (0–100) |",
            "|---|---|---|",
            _row("PER", times(v.get("per")), rank, "per"),
            _row("PBR", times(v.get("pbr")), rank, "pbr"),
            _row("매출", won(f.get("ttm_revenue"))),
            _row("영업이익", won(f.get("ttm_op_income"))),
            _row("순이익", won(f.get("ttm_net_income"))),
            _row("영업이익률", pct(f.get("op_margin")), rank, "op_margin"),
            _row("순이익률", pct(f.get("net_margin")), rank, "net_margin"),
            _row("ROE", pct(f.get("roe")), rank, "roe"),
            _row("매출 성장률(누적, 전년 동기 대비)", pct(f.get("rev_growth"), True), rank, "rev_growth"),
            _row("영업이익 성장률", pct(f.get("op_growth"), True), rank, "op_growth"),
            _row("부채비율", pct(f.get("debt_ratio")), rank, "debt_ratio"),
            _row("유동비율", pct(f.get("current_ratio")), rank, "current_ratio"),
            _row("자산 · 부채 · 자본", " · ".join(won(f.get(k)) for k in ("assets", "liabilities", "equity")))]
    peers = (d.get("industry") or {}).get("peers")
    out += ["", f"위치: 같은 업종{f' {peers}곳' if peers else ''}과 시장 전체에서 아래에서부터 몇 번째 백분위인지. "
                "순위는 값의 크기일 뿐 좋고 나쁨이 아닙니다."]

    q = d.get("quarters") or {}
    rows = [r for r in q.get("rows") or [] if any(r.get(k) is not None for k in ("revenue", "op_income"))]
    if rows:
        basis = {"CFS": "연결", "OFS": "별도"}.get(q.get("basis"), q.get("basis"))
        out += ["", f"## 분기 실적 ({basis} 기준, 전년 같은 분기 대비)", "",
                "| 분기 | 매출 | 전년 대비 | 영업이익 | 전년 대비 | 영업이익률 |", "|---|---|---|---|---|---|"]
        for r in rows:
            out.append(f"| {r['label']} | {won(r.get('revenue'))} | {_yoy(r, 'revenue')} | {won(r.get('op_income'))} "
                       f"| {_yoy(r, 'op_income')} | {pct(r.get('op_margin'))} |")

    if d.get("conditions"):
        out += ["", "## 해당하는 조건", ""] + [f"- {c['text']}" for c in d["conditions"]]

    ins = d.get("insider") or []
    out += ["", f"## 임원·주요주주 거래 · 최근 1년 {len(ins)}건", ""]
    out += [f"- {i['date']} · {i['line']} [원문]({i['url']})" for i in ins[:INSIDER_SHOWN]] or ["- 없음"]
    if len(ins) > INSIDER_SHOWN:
        out.append(f"- 외 {len(ins) - INSIDER_SHOWN}건 (--format json 으로 전부 볼 수 있습니다)")

    fil = d.get("filings") or []
    big = [x for x in fil if x.get("level", 0) >= 2] or fil
    which = " 중 큰 사안·눈여겨볼 사안" if big is not fil else ""
    out += ["", f"## 최근 6개월 공시 · {len(fil)}건{which}", ""]
    for x in big[:FILINGS_SHOWN]:
        fix = " (정정)" if x.get("corrected") else ""
        out.append(f"- {x['date']} · {x['title']}{fix} ({x['level_name']}) [원문]({x['url']})")
        if x.get("meaning"):
            out.append(f"  - {x['meaning']}")
    if not fil:
        out.append("- 없음")
    elif len(big) > FILINGS_SHOWN:
        out.append(f"- 외 {len(big) - FILINGS_SHOWN}건")

    terms = d.get("terms") or {}
    shown = [k for k in ("per", "pbr", "roe", "op_margin", "debt_ratio", "current_ratio", "dilution_1y",
                         "avg_value_20d") if k in terms]
    if shown:
        out += ["", "## 용어", ""] + [f"- **{terms[k]['name']}**: {terms[k]['means']}" for k in shown]

    out += ["", "## 출처", ""] + [f"- {s}" for s in (d.get("sources") or {}).values()]
    out += ["", f"_{d.get('notice')}_"]
    return "\n".join(out)
