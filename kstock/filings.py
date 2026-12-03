"""DART filings by KOSPI/KOSDAQ companies, sorted by what kind of event each one reports.

CLASSES: (tag, level, patterns, meaning). The level sorts filings by the type of event, so the large ones are
easy to find among the routine paperwork. It is not a prediction and says nothing about price direction:
  3 large    capital structure, control, legal or listing matters (new shares, CBs, mergers, halts ...)
  2 notable  contracts, earnings, buybacks, 5% stakes, insider plans, lawsuits, exchange inquiries ...
  1 routine  periodic reports, insider trade reports, IR, governance, guarantees
  0 other    everything else
`meaning` is a one-line plain-Korean description of what the filing type is.
Patterns match DART's report_nm with spaces removed.
"""

import json
import re
from datetime import timedelta
from urllib.parse import urlencode

from . import config, http

API = "https://opendart.fss.or.kr/api/list.json"
VIEWER = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
MARKETS = {"Y": "코스피", "K": "코스닥"}

LEVEL_NAMES = {3: "큰 사안", 2: "눈여겨볼 사안", 1: "일상 공시", 0: "기타"}

CLASSES = [
    ("share_split", 1, ["액면병합", "액면분할", "주식의병합", "주식분할", "주식의병합,분할"],
     "주식을 합치거나 쪼갬(액면병합·분할). 회사 가치는 그대로이고 주식 수와 주가 단위만 바뀜"),
    ("offering_followup", 2, ["발행결과", "청약결과", "최종발행가액", "유상증자참여"],
     "이미 발표된 증자·사채 발행의 후속 결과(청약률, 최종 가격, 참여자)"),
    ("cb_reset", 2, ["전환가액의조정", "행사가액의조정", "교환가액의조정"],
     "CB·BW의 전환 가격 조정. 전환 가격이 낮아지면 나중에 생길 수 있는 주식 수가 늘어남"),
    ("trading_risk", 3, ["상장폐지", "관리종목", "매매거래정지", "거래정지", "감사의견", "불성실공시법인", "투자주의환기"],
     "상장·거래와 관련된 사안(거래정지, 관리종목, 상장폐지 심사, 감사의견 등)"),
    ("embezzlement", 3, ["횡령", "배임"], "경영진·직원의 횡령·배임 혐의 발생 또는 진행 상황"),
    ("control_change", 3, ["최대주주변경"], "회사의 최대주주가 바뀜"),
    ("rights_offering", 3, ["유상증자"], "새 주식을 발행해 자금을 모음. 주식 수가 늘어 기존 주주 지분율이 낮아짐(희석)"),
    ("convertible", 3, ["전환사채권발행", "신주인수권부사채권발행", "교환사채권발행"],
     "나중에 주식으로 바꿀 수 있는 채권(CB·BW·EB) 발행. 전환되면 주식 수가 늘어남"),
    ("capital_reduction", 3, ["감자결정"], "자본금을 줄임(감자). 주식 수가 줄어듦"),
    ("restructuring", 3, ["합병", "분할결정", "영업양도", "영업양수", "주식교환", "주식이전"],
     "합병·분할·영업양수도 등 회사 구조 변경"),
    ("supply_contract", 2, ["단일판매ㆍ공급계약", "단일판매·공급계약", "공급계약체결"],
     "판매·공급 계약 체결(매출액 대비 일정 규모 이상이면 공시 의무)"),
    ("earnings", 2, ["영업(잠정)실적", "잠정실적", "손익구조", "매출액또는손익구조"],
     "실적 발표, 또는 매출·이익이 일정 비율 이상 바뀌었다는 공시"),
    ("buyback", 2, ["자기주식취득", "자기주식소각", "자기주식취득신탁", "주식소각결정"],
     "회사가 자기 주식을 사들이거나 소각함"),
    ("treasury_sale", 2, ["자기주식처분"], "회사가 보유한 자기 주식을 처분함"),
    ("bonus_issue", 2, ["무상증자"], "대가 없이 주식을 나눠 줌. 회사 가치는 그대로이고 주식 수만 늘어남"),
    ("dividend", 2, ["배당"], "배당(이익을 주주에게 현금 등으로 나눠 줌) 결정"),
    ("stake_5pct", 2, ["주식등의대량보유상황보고서"], "누군가 지분 5% 이상을 보유하게 되었거나 그 지분이 바뀜"),
    ("major_holder", 2, ["최대주주등소유주식변동"], "최대주주 쪽의 보유 주식 수가 바뀜"),
    ("investment", 2, ["타법인주식및출자증권취득", "유형자산취득", "신규시설투자"], "다른 회사 지분이나 설비에 투자"),
    ("divestment", 2, ["타법인주식및출자증권처분", "유형자산처분"], "보유 지분이나 설비를 처분함"),
    ("lawsuit", 2, ["소송등의제기", "소송등의판결"], "소송 제기 또는 판결"),
    ("inquiry", 2, ["조회공시", "풍문또는보도"], "거래소의 조회공시 요구(주가 급변·풍문 관련) 또는 회사의 답변"),
    ("material_event", 2, ["투자판단관련주요경영사항", "주요사항보고서"], "투자 판단과 관련된 주요 경영 사항"),
    ("insider_plan", 2, ["거래계획보고서"], "임원·주요주주가 앞으로 주식을 사거나 팔 계획을 미리 신고함"),
    ("valueup", 2, ["기업가치제고계획"], "기업가치 제고 계획(밸류업): 주주환원·수익성 목표 발표"),
    ("borrowing", 2, ["단기차입금증가", "장기차입금증가"], "회사의 차입금이 일정 규모 이상 늘어남"),
    ("insider_trade", 1, ["임원ㆍ주요주주특정증권등소유상황보고서", "임원·주요주주특정증권등"],
     "임원·주요주주가 자기 회사 주식을 사거나 판 내역 보고"),
    ("periodic_report", 1, ["사업보고서", "반기보고서", "분기보고서"], "정기 보고서(연간·반기·분기 실적과 사업 내용)"),
    ("ir", 1, ["기업설명회"], "기업설명회(IR) 개최 안내"),
    ("governance", 1, ["주주총회", "사외이사", "대표이사변경", "정관"], "주주총회·이사회·대표이사 등 지배구조 사항"),
    ("guarantee", 1, ["채무보증", "담보제공", "금전대여"], "다른 회사(주로 계열사)를 위한 채무보증·담보 제공·자금 대여"),
    ("earnings_notice", 1, ["결산실적공시예고"], "실적 발표 예정일 안내"),
    ("stock_options", 1, ["주식매수선택권"], "임직원에게 스톡옵션 부여"),
    ("fund_raising", 1, ["증권신고서", "투자설명서", "증권발행실적보고서"], "증권 발행 절차 서류(증자·사채 관련)"),
]

MEANING = {tag: meaning for tag, _, _, meaning in CLASSES}
MEANING["other"] = ""
SUBSIDIARY = "종속회사(자회사)의 사안을 모회사가 알린 공시입니다. 설명은 그 자회사 기준입니다: "


def meaning(tag, report_nm):
    """Plain-Korean description of a filing; a subsidiary's event says so first."""
    m = MEANING.get(tag, "")
    if m and "종속회사" in re.sub(r"\s", "", report_nm or ""):
        return SUBSIDIARY + m
    return m


def classify(report_nm):
    """report_nm → (tag, level, corrected)."""
    n = re.sub(r"\s", "", report_nm or "")
    corrected = int(bool(re.match(r"\[(기재|첨부|발행조건)정정\]", n)))
    for tag, level, pats, _ in CLASSES:
        if any(p in n for p in pats):
            if "종속회사" in n:                       # a subsidiary's event, reported by the parent
                level = min(level, 2)
            if tag == "trading_risk" and "해제" in n:   # a halt or designation being lifted
                level = 2
            return tag, level, corrected
    return "other", 0, corrected


def to_row(r):
    tag, level, corrected = classify(r["report_nm"])
    d = r["rcept_dt"]
    return {"rcept_no": r["rcept_no"], "rcept_dt": f"{d[:4]}-{d[4:6]}-{d[6:]}",
            "corp_code": r.get("corp_code"), "stock_code": (r.get("stock_code") or "").strip() or None,
            "corp_name": r["corp_name"], "corp_cls": r.get("corp_cls"), "report_nm": re.sub(r"\s+", " ", r["report_nm"]).strip(),
            "flr_nm": r.get("flr_nm"), "rm": r.get("rm"), "tag": tag, "level": level, "corrected": corrected}


def _list(params, max_age):
    """All pages of list.json for params → raw rows."""
    key = config.dart_key()
    rows, page, total = [], 1, 1
    while page <= total:
        p = dict(params, page_count=100, page_no=page)
        d = json.loads(http.get_text(f"{API}?{urlencode(dict(p, crtfc_key=key))}",
                                     cache_key=f"{API}?{urlencode(p)}", max_age=max_age))
        status = d.get("status")
        if status == "013":                             # no data
            return rows
        if status != "000":
            raise http.FetchError(f"OpenDART {status}: {d.get('message')}")
        rows += d.get("list", [])
        total = int(d.get("total_page") or 1)
        page += 1
    return rows


def _max_age(day):
    """A finished day's list is final: cache it forever. Today's keeps changing: refresh after 5 minutes."""
    return None if day < config.today_kst() else 300


def save(db, rows):
    db.executemany("""INSERT INTO filings (rcept_no, rcept_dt, corp_code, stock_code, corp_name, corp_cls, report_nm,
                          flr_nm, rm, tag, level, corrected)
                      VALUES (:rcept_no, :rcept_dt, :corp_code, :stock_code, :corp_name, :corp_cls, :report_nm,
                          :flr_nm, :rm, :tag, :level, :corrected)
                      ON CONFLICT(rcept_no) DO UPDATE SET report_nm = excluded.report_nm, tag = excluded.tag,
                          level = excluded.level, corrected = excluded.corrected, rm = excluded.rm""", rows)
    db.commit()


def fetch_day(db, day):
    """Store every KOSPI/KOSDAQ filing of one day. Skips days already stored in full."""
    done = db.execute("SELECT complete FROM fetched_days WHERE day = ?", (day.isoformat(),)).fetchone()
    if done and done["complete"]:
        return 0
    ymd = day.strftime("%Y%m%d")
    rows = []
    for cls in ("Y", "K"):
        rows += [to_row(r) for r in _list({"bgn_de": ymd, "end_de": ymd, "corp_cls": cls}, _max_age(day))]
    save(db, rows)
    db.execute("INSERT OR REPLACE INTO fetched_days (day, complete) VALUES (?, ?)",
               (day.isoformat(), int(day < config.today_kst())))
    db.commit()
    return len(rows)


def fetch_range(db, since, until):
    """Every weekday from since to until (inclusive). DART also posts a few filings on weekends: those are
    picked up by company lookups, not by the daily sweep."""
    n, day = 0, since
    while day <= until:
        if day.weekday() < 5:
            n += fetch_day(db, day)
        day += timedelta(days=1)
    return n


def fetch_company(db, corp_code, since, until):
    """Every filing of one company in a period (any day of the week)."""
    rows = [to_row(r) for r in _list({"corp_code": corp_code, "bgn_de": since.strftime("%Y%m%d"),
                                      "end_de": until.strftime("%Y%m%d")}, _max_age(until))]
    save(db, rows)
    return len(rows)


def link(rcept_no):
    return VIEWER + rcept_no
