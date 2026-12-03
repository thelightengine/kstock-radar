---
name: factsheet
description: >-
  기업 팩트시트 (one-page company fact sheet for a KOSPI/KOSDAQ stock): last
  close and market cap, 1M/3M/1Y price change, PER/PBR, trailing-year revenue
  and profit, margins, ROE, debt and current ratios, quarterly results against
  the same quarter a year earlier, where each value sits among same-industry
  companies and the whole market (percentile), share dilution, insider
  (임원·주요주주) trades and the last six months of DART filings, each with its
  source. Also signs in with GitHub and shows the user's plan. Use when the
  user asks "삼성전자 팩트시트", "이 회사 재무 보여 줘", "PER 얼마야", "업종에서 어느
  정도야", "내부자 거래 있었어?", "회사 한 장으로 정리", "company fact sheet",
  "로그인해 줘", "내 플랜 확인", "몇 개 남았어?", or "Pro". It collects and
  organises public data; it never recommends buying or selling.
---

# 기업 팩트시트

One company on one page, from data The Light Engine computes every night from public sources. **A data tool,
not an advisor**: it shows the numbers, where they sit and where they come from. The user draws their own
conclusions.

## Run

```bash
PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python3 -m kstock <command>
```

| User wants | Command |
|---|---|
| A company's fact sheet | `fact 삼성전자` (or a 6-character code: `fact 005930`) |
| Raw data for your own analysis | `fact 삼성전자 --format json` |
| Sign in | `login`, then `login --wait` (see below) |
| Plan and this month's use | `plan` |
| Sign out | `logout` |

No OpenDART key is needed for fact sheets. The numbers are as of the previous business day's close (KRX
closing prices are published the next day), and the sheet says so.

## Signing in (GitHub)

Fact sheets need a free account. If a command says 로그인이 필요합니다:

1. Run `login`. It prints a GitHub address and a short code (like ABCD-1234). Show both to the user, as they are.
2. The user opens the address, enters the code and approves. GitHub may show the request coming from a city
   such as Tokyo: that is the location of the Cloudflare server that handles sign-in, not someone else.
3. Run `login --wait` **with a Bash timeout of 600000 ms**. It returns as soon as GitHub confirms and prints
   the plan. If it says the approval was not seen yet, ask whether they entered the code, then run it again.

The session token is stored in `~/.kstock/account.json` (readable only by the user) and is never printed. Never
ask the user for a GitHub password or token.

## Allowance and Pro

Free accounts can open **5 companies a month** (Korea time; resets on the 1st). Re-opening a company already
opened this month is free. Opening a company counts the moment the sheet is fetched, so:

- Only run `fact` for a company the user actually asked about. Never open companies on your own initiative to
  compare, explore or "be thorough". To compare companies, ask which ones first.
- Use the data already in this conversation for follow-up questions instead of fetching again (fetching
  again is free, but not needed).

If `fact` exits with the monthly limit message, show that message and the Pro link **once**, in one line, and
stop. Do not repeat the link in later answers and do not promote Pro otherwise. The user can still use the
free 공시 레이더 (`company 삼성전자`) for that company's filings.

## How to answer

- Show the command's markdown output as it is. Summarise only if asked, and keep the sources and the notice.
- 위치 (0–100) is the percentile from the bottom within the same industry (KSIC division) and the whole market.
  It says how big the value is compared with others, **not** whether it is good: a high debt ratio sits high
  too. Say so if the user reads a rank as a score.
- When asked what a number means, explain how it is calculated and the usual trap, using the 용어 section or
  `--format json` → `terms` (means / read / care). Point to the original filing for anything important.
- A preferred share (우선주) has no financials of its own; the sheet says which common stock to look at.
- **Never** recommend, predict or judge: no 추천, 매수/매도 의견, 목표가, 적정 주가, 저평가/고평가, 호재/악재,
  "오를 것", "좋은 회사", "안전하다". If asked "사도 돼?", "싸?", "괜찮은 회사야?", say plainly that this tool
  gathers data and does not give investment advice, then offer more facts: the quarterly trend, the industry
  position of a specific number, recent filings, or insider trades with their originals.
- End answers that discuss specific stocks with: 투자 권유가 아닌 자료 정리이며, 판단은 직접 하셔야 합니다.
