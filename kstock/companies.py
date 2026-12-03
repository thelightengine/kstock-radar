"""Listed companies from DART's own company list (corpCode.xml): stock code, DART code and name.

Lets you name a company the way you say it ("삼성전자") instead of by its code.

corpCode.xml keeps companies that were delisted long ago, still with their stock code (two 삼성물산, for
example). A company counts as active when it filed a periodic report (분기·반기·사업보고서) in the last ~6
months; every listed company must file one each quarter, and the longest gap between deadlines is 14 Nov →
31 Mar. Name lookups prefer active companies; inactive ones are still found by stock code.
"""

import io
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone

from . import config, filings, http

URL = "https://opendart.fss.or.kr/api/corpCode.xml"
MAX_AGE_DAYS = 7


class NotFound(Exception):
    pass


def parse(xml_bytes):
    """corpCode.xml → [{stock_code, corp_code, name}] for companies with a stock code."""
    out = []
    for r in ET.fromstring(xml_bytes).findall("list"):
        code = (r.findtext("stock_code") or "").strip()
        if re.fullmatch(r"[0-9A-Z]{6}", code):
            out.append({"stock_code": code, "corp_code": r.findtext("corp_code").strip(),
                        "name": (r.findtext("corp_name") or "").strip()})
    return out


def update(db):
    key = config.dart_key()
    raw = http.get_bytes(f"{URL}?crtfc_key={key}", cache_key=URL, max_age=3600, timeout=90)
    if not raw.startswith(b"PK"):                       # DART answers errors as XML, not a zip
        msg = re.search(rb"<message>(.*?)</message>", raw)
        raise http.FetchError("OpenDART: " + (msg.group(1).decode("utf-8", "replace") if msg else "응답 오류"))
    z = zipfile.ZipFile(io.BytesIO(raw))
    rows = parse(z.read(z.namelist()[0]))
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.executemany("""INSERT INTO companies (stock_code, corp_code, name, updated_at)
                      VALUES (:stock_code, :corp_code, :name, :stamp)
                      ON CONFLICT(stock_code) DO UPDATE SET corp_code = excluded.corp_code, name = excluded.name,
                          updated_at = excluded.updated_at""", [dict(r, stamp=stamp) for r in rows])
    db.commit()
    mark_active(db)
    return len(rows)


def mark_active(db):
    """Mark companies with a periodic report in the last 184 days, and record their market."""
    today = config.today_kst()
    seen = {}
    for back in (0, 92):                                # list.json without corp_code: at most 3 months a call
        until = today - timedelta(days=back)
        since = until - timedelta(days=91)
        for cls in ("Y", "K", "N"):
            rows = filings._list({"bgn_de": since.strftime("%Y%m%d"), "end_de": until.strftime("%Y%m%d"),
                                  "corp_cls": cls, "pblntf_ty": "A"}, max_age=86400)
            for r in rows:
                code = (r.get("stock_code") or "").strip()
                if code:
                    seen[code] = cls
    db.execute("UPDATE companies SET active = 0")
    db.executemany("UPDATE companies SET active = 1, market = ? WHERE stock_code = ?",
                   [(cls, code) for code, cls in seen.items()])
    db.commit()
    return len(seen)


def ensure(db):
    """Refresh the list when it is missing or older than a week."""
    row = db.execute("SELECT max(updated_at) FROM companies").fetchone()[0]
    if row is None:
        config.dart_key()                               # no key: say so before promising a download
        print("상장사 목록을 처음 받는 중입니다 (1분쯤 걸립니다)…", file=sys.stderr, flush=True)
        return update(db)
    age = datetime.now(timezone.utc) - datetime.strptime(row, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if age > timedelta(days=MAX_AGE_DAYS):
        return update(db)
    return 0


# Everyday names that are not the company's registered name. Kept short: only names people really use.
ALIASES = {"현대차": "현대자동차", "기아차": "기아", "삼전": "삼성전자", "하이닉스": "SK하이닉스",
           "엘지전자": "LG전자", "엘지화학": "LG화학", "네이버": "NAVER", "포스코": "POSCO홀딩스",
           "삼바": "삼성바이오로직스", "엘엔에프": "엘앤에프"}


def _norm(s):
    return re.sub(r"[\s()（）㈜]|주식회사", "", s or "").lower()


def _in_order(want, name):
    """Every character of want appears in name, in order ("현대차" in "현대자동차")."""
    it = iter(name)
    return all(ch in it for ch in want)


def find(db, query):
    """A code or a name → the company row.

    An exact name (or a known everyday name) wins. Otherwise the match must be unique among names that contain
    the query, or whose letters contain it in order; two or more candidates raise NotFound with the list, so
    a short name never silently picks the wrong company.
    """
    q = (query or "").strip()
    if re.fullmatch(r"[0-9A-Z]{6}", q.upper()):
        row = db.execute("SELECT * FROM companies WHERE stock_code = ?", (q.upper(),)).fetchone()
        if row:
            return row
        raise NotFound(f"'{q}' 종목코드를 찾지 못했습니다.")
    return match(db.execute("SELECT * FROM companies").fetchall(), q)


def match(rows, query):
    """The one company in rows (each with name, stock_code, active) that query names, or NotFound."""
    q = (query or "").strip()
    want = _norm(ALIASES.get(q.replace(" ", ""), q))
    exact = [r for r in rows if _norm(r["name"]) == want]
    part = exact or [r for r in rows if want and (want in _norm(r["name"]) or _in_order(want, _norm(r["name"])))]
    live = [r for r in part if r["active"]]
    if len(live) == 1:
        return live[0]
    if len(part) == 1:
        return part[0]
    part = live or part
    if not part:
        raise NotFound(f"'{q}'에 해당하는 상장사를 찾지 못했습니다.")
    part.sort(key=lambda r: (want not in _norm(r["name"]), len(r["name"])))
    names = ", ".join(f"{r['name']}({r['stock_code']})" for r in part[:10])
    more = f" 외 {len(part) - 10}곳" if len(part) > 10 else ""
    raise NotFound(f"'{q}'에 해당하는 회사가 여러 개입니다: {names}{more}. 정확한 이름이나 종목코드로 입력하세요.")
