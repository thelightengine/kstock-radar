---
name: dart-radar
description: >-
  공시 레이더 (DART filing radar for Korean stocks). Gathers the day's DART
  filings for every KOSPI/KOSDAQ company, sorts them by the kind of event
  (new shares, CBs, mergers, control changes, trading halts, contracts,
  earnings, buybacks, 5% stakes ...) with a one-line plain-Korean description
  of each type and a link to the original document. Watchlist companies come
  first. Also shows one company's filing history. Use when the user asks
  "오늘 공시", "공시 정리", "공시 레이더", "삼성전자 공시", "이 회사 최근 공시",
  "유상증자 한 회사", "관심 종목 공시", "what did Korean companies file today",
  "DART filings", or wants to add/remove 관심 종목. It collects and organises
  public data; it never recommends buying or selling.
---

# 공시 레이더

Collects DART filings and organises them so the user sees more of the picture. **This is a data tool, not an
advisor**: it shows what was filed and what that type of filing is, with the source. The user draws their own
conclusions.

## Run

Always run through the plugin's package (Python 3.9+, standard library only):

```bash
PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python3 -m kstock <command>
```

| User wants | Command |
|---|---|
| Today's (latest business day's) filings | `radar` |
| A specific day | `radar --date 2026-12-01` |
| The last N days (1–31) | `radar --days 7` |
| Include notable filings market-wide, not only large ones | `radar --min-level 2` |
| One company's history | `company 삼성전자 --days 180` (`--min-level 2` to skip routine filings) |
| Watchlist | `watch add 삼성전자 SK하이닉스`, `watch remove 삼성전자`, `watch list` |
| Data for your own analysis | add `--format json` to `radar` or `company` |
| Check setup | `setup --check` |

Levels sort filings by the **type of event**: 3 큰 사안 (capital structure, control, legal, listing),
2 눈여겨볼 사안, 1 일상 공시, 0 기타. They are not predictions and do not say whether something is good or bad.

The first run downloads the company list (about a minute). Today's report is partial until the day ends; it
says so in its title.

## First-time setup (the API key)

If a command prints that the OpenDART key is missing:

1. Tell the user to get a free key at https://opendart.fss.or.kr (회원가입 → 인증키 신청/관리 → 인증키 신청).
   It is issued right away.
2. The user saves it **in their own terminal**, not in this chat. Resolve the real path first
   (`echo "${CLAUDE_PLUGIN_ROOT}"`) and give them the exact line to paste:
   `cd "<that path>" && python3 -m kstock setup`
   It asks for the key without showing it and stores it in `~/.kstock/.env` (readable only by them).
3. Then run `setup --check` yourself to confirm.

Never ask the user to paste the key into the chat, and never print it. If they paste it anyway, do not repeat
it back; point them to the terminal step.

## How to answer

- Show the command's markdown output as it is. Summarise only if asked, and keep the sources (원문 links).
- When asked what a filing means, explain the filing type in plain Korean and point to the original document.
  For a subsidiary's filing (종속회사), make clear the event is the subsidiary's.
- When an ambiguous name returns several companies, show the list and ask which one.
- **Never** recommend, predict or judge: no 추천, 매수/매도 의견, 목표가, 호재/악재, "오를 것", "좋은 신호".
  If the user asks "사도 돼?" or "이거 좋은 거야?", say plainly that this tool gathers data and does not
  give investment advice, then offer more facts: the company's other recent filings, the original
  document, or the same type of filing at other companies.
- End answers that discuss specific stocks with: 투자 권유가 아닌 자료 정리이며, 판단은 직접 하셔야 합니다.
