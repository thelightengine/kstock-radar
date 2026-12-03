"""Command line: python3 -m kstock <command>.

  setup                      save your OpenDART key (asks for it; never shown or logged)
  setup --check              is everything ready?
  radar                      latest business day's filings (watchlist first, then large market-wide ones)
  radar --date 2026-12-01    one day
  radar --days 7             the last 7 days
  radar --min-level 2        include notable filings, not only large ones
  company 삼성전자 [--days 180] [--min-level 1]
  watch add 삼성전자 000660  |  watch remove 삼성전자  |  watch list
  Add --format json to radar/company for machine-readable output.

  The Light Engine account (fact sheets; no OpenDART key needed):
  login                      start GitHub sign-in: prints a code to enter at github.com/login/device
  login --wait               finish sign-in after the code was entered (waits up to ~10 minutes)
  logout                     sign out on this computer and end the session
  plan                       your plan and this month's free fact sheets used
  fact 삼성전자 [--format json]  기업 팩트시트 (free: 5 companies a month, re-opening one is free)
"""

import argparse
import getpass
import json
import sys
from datetime import date, timedelta

from . import __version__, account, companies, config, factsheet, http, radar, store


def _date(s):
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError("날짜는 YYYY-MM-DD 형식으로 입력하세요") from None


def cmd_setup(args):
    if args.check:
        key = config.env("OPENDART_API_KEY")
        print(f"kstock {__version__} · 데이터 폴더: {config.home()}")
        if not key:
            print("OpenDART 키: 없음\n\n" + config.KEY_HELP)
            return 1
        db = store.connect()
        print("상장사 목록을 받는 중입니다 (처음에는 1분쯤 걸립니다)…", flush=True)
        companies.update(db)
        by = dict(db.execute("SELECT market, count(*) FROM companies WHERE active = 1 GROUP BY market").fetchall())
        print(f"OpenDART 키: 정상 · 코스피 {by.get('Y', 0):,}곳 · 코스닥 {by.get('K', 0):,}곳 확인")
        return 0
    if not sys.stdin.isatty():
        print("이 명령은 터미널에서 직접 실행해야 합니다 (키를 입력받습니다):\n    python3 -m kstock setup")
        return 1
    key = getpass.getpass("OpenDART API 키 (입력 내용은 화면에 보이지 않습니다): ").strip()
    if len(key) != 40:
        print("OpenDART 키는 40자입니다. 다시 확인해 주세요.")
        return 1
    config.save_env("OPENDART_API_KEY", key)
    print(f"저장했습니다: {config.env_file()} (본인만 읽을 수 있음)")
    return cmd_setup(argparse.Namespace(check=True))


def cmd_radar(args, db):
    companies.ensure(db)
    today = config.today_kst()
    if args.days:
        until = today
        since = today - timedelta(days=args.days - 1)
    else:
        until = since = args.date or radar.latest_day(db)
    rep = radar.build(db, since, until, args.min_level)
    print(json.dumps(rep, ensure_ascii=False, indent=1) if args.format == "json" else radar.render(rep))
    return 0


def cmd_company(args, db):
    companies.ensure(db)
    company = companies.find(db, " ".join(args.name))
    t = radar.company_timeline(db, company, args.days)
    print(json.dumps(t, ensure_ascii=False, indent=1) if args.format == "json"
          else radar.render_timeline(t, args.min_level))
    return 0


def cmd_watch(args, db):
    companies.ensure(db)
    if args.action == "list":
        rows = db.execute("""SELECT c.name, w.stock_code FROM watchlist w LEFT JOIN companies c USING (stock_code)
                             ORDER BY c.name""").fetchall()
        print("\n".join(f"{r['name'] or '?'} ({r['stock_code']})" for r in rows) or "관심 종목이 없습니다.")
        return 0
    if not args.names:
        print("회사 이름이나 종목코드를 함께 입력하세요.")
        return 1
    status = 0
    for q in args.names:
        try:
            c = companies.find(db, q)
        except companies.NotFound as e:
            print(e)
            status = 1
            continue
        if args.action == "add":
            db.execute("INSERT OR IGNORE INTO watchlist (stock_code) VALUES (?)", (c["stock_code"],))
            print(f"추가: {c['name']} ({c['stock_code']})")
        else:
            db.execute("DELETE FROM watchlist WHERE stock_code = ?", (c["stock_code"],))
            print(f"삭제: {c['name']} ({c['stock_code']})")
    db.commit()
    return status


def cmd_login(args):
    if args.wait:
        login = account.login_wait()
        if login is None:
            print("아직 GitHub 승인이 확인되지 않았습니다. 코드를 입력했다면 login --wait 를 다시 실행해 주세요.")
            return 1
        print(f"로그인했습니다: {login}")
        return cmd_plan(args)
    acct = account.saved()
    if acct and not args.again:
        print(f"이미 로그인되어 있습니다: {acct['login']} (다른 계정은 logout 후 다시 login)")
        return 0
    uri, code, expires = account.login_start()
    print(f"1. {uri} 를 브라우저에서 여세요.\n2. 코드 {code} 를 입력하고 승인하세요 ({expires // 60}분 안에).\n"
          "   GitHub 화면의 위치가 Tokyo 등으로 보이면, 로그인을 처리하는 Cloudflare 서버 위치입니다.\n"
          "3. 승인한 뒤: python3 -m kstock login --wait")
    return 0


def cmd_logout(args):
    login = account.logout()
    print(f"로그아웃했습니다: {login}" if login else "로그인되어 있지 않습니다.")
    return 0


def cmd_plan(args):
    m = account.me()
    login = m["account"]["login"]
    if m["plan"] == "pro":
        print(f"{login} · Pro · 기업 팩트시트 한도 없음")
        return 0
    used, limit = (m.get("used") or {}).get("factsheet", 0), (m.get("limits") or {}).get("factsheet")
    print(f"{login} · 무료 · 이번 달({m['month']}) 기업 팩트시트 {used}/{limit}개 사용\n"
          f"이미 연 기업은 그달 안에 다시 봐도 세지 않습니다. 매달 1일(한국 시간) 다시 열립니다.\n"
          f"Pro(한도 없음): {m.get('upgrade_url')}")
    return 0


def cmd_fact(args):
    code = factsheet.resolve(" ".join(args.name))
    doc = factsheet.fetch(code)
    print(json.dumps(doc, ensure_ascii=False, indent=1) if args.format == "json" else factsheet.render(doc))
    return 0


def parser():
    p = argparse.ArgumentParser(prog="python3 -m kstock", description="공시 레이더: DART 공시를 모아 정리합니다.")
    p.add_argument("--version", action="version", version=f"kstock {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup", help="OpenDART 키 저장·확인")
    s.add_argument("--check", action="store_true", help="키와 연결 상태만 확인")

    r = sub.add_parser("radar", help="하루(또는 며칠)의 공시 정리")
    when = r.add_mutually_exclusive_group()
    when.add_argument("--date", type=_date, help="YYYY-MM-DD (기본: 가장 최근 영업일)")
    when.add_argument("--days", type=int, help="최근 N일 (최대 31)")
    r.add_argument("--min-level", type=int, default=3, choices=[0, 1, 2, 3],
                   help="시장 전체에서 보여 줄 최소 단계 (3 큰 사안, 2 눈여겨볼 사안 …)")
    r.add_argument("--format", choices=["md", "json"], default="md")

    c = sub.add_parser("company", help="한 회사의 공시 이력")
    c.add_argument("name", nargs="+", help="회사 이름 또는 종목코드")
    c.add_argument("--days", type=int, default=180)
    c.add_argument("--min-level", type=int, default=1, choices=[0, 1, 2, 3])
    c.add_argument("--format", choices=["md", "json"], default="md")

    w = sub.add_parser("watch", help="관심 종목 관리")
    w.add_argument("action", choices=["add", "remove", "list"])
    w.add_argument("names", nargs="*")

    lg = sub.add_parser("login", help="GitHub 계정으로 로그인 (기업 팩트시트용)")
    lg.add_argument("--wait", action="store_true", help="코드를 입력한 뒤 로그인 마무리")
    lg.add_argument("--again", action="store_true", help="로그인되어 있어도 새로 로그인")
    sub.add_parser("logout", help="이 컴퓨터에서 로그아웃")
    sub.add_parser("plan", help="내 플랜과 이번 달 사용량")

    f = sub.add_parser("fact", help="기업 팩트시트: 재무·업종 내 위치·지분 희석·내부자 거래·공시")
    f.add_argument("name", nargs="+", help="회사 이름 또는 종목코드")
    f.add_argument("--format", choices=["md", "json"], default="md")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.cmd == "radar" and args.days is not None and not 1 <= args.days <= 31:
        print("--days 는 1에서 31 사이로 입력하세요.")
        return 2
    try:
        if args.cmd == "setup":
            return cmd_setup(args)
        if args.cmd in ("login", "logout", "plan", "fact"):
            return {"login": cmd_login, "logout": cmd_logout, "plan": cmd_plan, "fact": cmd_fact}[args.cmd](args)
        db = store.connect()
        return {"radar": cmd_radar, "company": cmd_company, "watch": cmd_watch}[args.cmd](args, db)
    except config.ConfigError as e:
        print(e)
        return 1
    except companies.NotFound as e:
        print(e)
        return 1
    except account.LimitReached as e:
        print(f"{e}\nPro로 바꾸기: {e.upgrade_url}" if e.upgrade_url else e)
        return 3
    except (account.LoginRequired, account.ApiError) as e:
        print(e)
        return 1
    except http.FetchError as e:
        print(f"데이터를 받지 못했습니다: {e}\n잠시 후 다시 시도해 주세요.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
