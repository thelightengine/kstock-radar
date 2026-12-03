"""공시 레이더: one day's (or a few days') DART filings, organised so the large ones are easy to see.

Watchlist companies first (every filing), then market-wide filings by level. It gathers and sorts; it never
recommends anything.
"""

from collections import OrderedDict
from datetime import date, timedelta

from . import config, filings

WEEKDAYS = "월화수목금토일"
NOTICE = "공시를 종류별로 모아 보여 드리는 자료입니다. 투자 권유가 아니며, 판단은 직접 하셔야 합니다."
SOURCE = ("출처: 금융감독원 전자공시시스템(DART). 단계는 공시 종류에 따른 분류이며 "
          "주가의 방향이나 좋고 나쁨을 뜻하지 않습니다.")


def _item(r):
    return {"date": r["rcept_dt"], "company": r["corp_name"], "stock_code": r["stock_code"],
            "market": filings.MARKETS.get(r["corp_cls"], r["corp_cls"]), "title": r["report_nm"],
            "tag": r["tag"], "level": r["level"], "level_name": filings.LEVEL_NAMES[r["level"]],
            "meaning": filings.meaning(r["tag"], r["report_nm"]), "corrected": bool(r["corrected"]),
            "filer": r["flr_nm"], "link": filings.link(r["rcept_no"])}


def latest_day(db, start=None, lookback=7):
    """The most recent weekday, from `start` back, that has filings (skips weekends, holidays, early mornings)."""
    day = start or config.today_kst()
    for _ in range(lookback):
        if day.weekday() < 5 and filings.fetch_day(db, day) + _count(db, day, day) > 0:
            return day
        day -= timedelta(days=1)
    return start or config.today_kst()


def _count(db, since, until):
    return db.execute("SELECT count(*) FROM filings WHERE rcept_dt BETWEEN ? AND ?",
                      (since.isoformat(), until.isoformat())).fetchone()[0]


def build(db, since, until, min_level=3):
    """Everything the report shows, as plain data (also what --format json prints)."""
    filings.fetch_range(db, since, until)
    span = (since.isoformat(), until.isoformat())
    rows = db.execute("""SELECT * FROM filings WHERE rcept_dt BETWEEN ? AND ? AND stock_code IS NOT NULL
                         ORDER BY level DESC, rcept_dt DESC, rcept_no DESC""", span).fetchall()
    watched = {r[0] for r in db.execute("SELECT stock_code FROM watchlist")}
    counts = OrderedDict((filings.LEVEL_NAMES[lv], 0) for lv in (3, 2, 1, 0))
    for r in rows:
        counts[filings.LEVEL_NAMES[r["level"]]] += 1
    groups = OrderedDict()
    for r in rows:
        if r["level"] >= min_level and r["stock_code"] not in watched:
            groups.setdefault(r["tag"], []).append(_item(r))
    return {
        "since": since.isoformat(), "until": until.isoformat(),
        "total": len(rows), "counts": counts,
        "corrected": sum(r["corrected"] for r in rows),
        "watchlist_size": len(watched),
        "watchlist": [_item(r) for r in rows if r["stock_code"] in watched],
        "market": [{"tag": tag, "meaning": filings.MEANING.get(tag, ""), "level": items[0]["level"],
                    "level_name": items[0]["level_name"], "items": items}
                   for tag, items in sorted(groups.items(), key=lambda kv: (-kv[1][0]["level"], -len(kv[1])))],
        "min_level": min_level, "notice": NOTICE, "source": SOURCE,
    }


def _day_label(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{iso} ({WEEKDAYS[date(y, m, d).weekday()]})"


def _line(it, with_company=True):
    who = f"**{it['company']}** {it['stock_code']} · " if with_company else ""
    fix = " · 정정" if it["corrected"] else ""
    return f"- {who}{it['title']} ({it['level_name']}{fix}) [원문]({it['link']})"


def render(rep, max_per_group=15):
    span = _day_label(rep["since"]) if rep["since"] == rep["until"] else \
        f"{_day_label(rep['since'])} ~ {_day_label(rep['until'])}"
    if rep["until"] == config.today_kst().isoformat():
        span += f" · {config.now_kst():%H:%M} 기준 (오늘 공시는 계속 올라옵니다)"
    out = [f"# 공시 레이더 · {span}", "", f"> {rep['notice']}", ""]
    c = rep["counts"]
    out.append(f"코스피·코스닥 상장사 공시 **{rep['total']}건**: " +
               " · ".join(f"{k} {v}" for k, v in c.items()) +
               (f" (정정 공시 {rep['corrected']}건 포함)" if rep["corrected"] else ""))
    out.append("")

    out.append(f"## 관심 종목 · {len(rep['watchlist'])}건")
    if not rep["watchlist_size"]:
        out.append("관심 종목이 없습니다. 예: `python3 -m kstock watch add 삼성전자 SK하이닉스`")
    elif not rep["watchlist"]:
        out.append("이 기간에 관심 종목의 공시가 없습니다.")
    else:
        for it in rep["watchlist"]:
            out.append(_line(it))
            if it["meaning"]:
                out.append(f"  - {it['meaning']}")
    out.append("")

    title = "큰 사안" if rep["min_level"] >= 3 else f"{filings.LEVEL_NAMES[rep['min_level']]} 이상"
    shown = sum(len(g["items"]) for g in rep["market"])
    out.append(f"## 시장 전체 · {title} {shown}건")
    if not rep["market"]:
        out.append("해당하는 공시가 없습니다.")
    for g in rep["market"]:
        out.append(f"### {g['meaning'] or g['tag']} · {len(g['items'])}건")
        for it in g["items"][:max_per_group]:
            out.append(_line(it))
        if len(g["items"]) > max_per_group:
            out.append(f"- 외 {len(g['items']) - max_per_group}건 (`--format json`으로 전체 보기)")
        out.append("")
    out += ["---", rep["source"]]
    return "\n".join(out).rstrip() + "\n"


def company_timeline(db, company, days):
    until = config.today_kst()
    since = until - timedelta(days=days)
    filings.fetch_company(db, company["corp_code"], since, until)
    rows = db.execute("""SELECT * FROM filings WHERE corp_code = ? AND rcept_dt BETWEEN ? AND ?
                         ORDER BY rcept_dt DESC, rcept_no DESC""",
                      (company["corp_code"], since.isoformat(), until.isoformat())).fetchall()
    return {"company": company["name"], "stock_code": company["stock_code"], "since": since.isoformat(),
            "until": until.isoformat(), "items": [_item(r) for r in rows], "notice": NOTICE, "source": SOURCE}


def render_timeline(t, min_level=1):
    items = [it for it in t["items"] if it["level"] >= min_level]
    out = [f"# {t['company']} ({t['stock_code']}) 공시 · {t['since']} ~ {t['until']}", "", f"> {t['notice']}", "",
           f"전체 {len(t['items'])}건 중 {filings.LEVEL_NAMES[min_level]} 이상 {len(items)}건", ""]
    day = None
    for it in items:
        if it["date"] != day:
            day = it["date"]
            out += ["", f"### {_day_label(day)}"]
        out.append(_line(it, with_company=False))
        if it["meaning"]:
            out.append(f"  - {it['meaning']}")
    out += ["", "---", t["source"]]
    return "\n".join(out).rstrip() + "\n"
