# 공시 레이더 · kstock-radar

**코스피·코스닥 상장사의 DART 공시를 매일 모아, 종류별로 정리해 보여 주는 Claude Code 플러그인입니다.**

하루 수백 건 올라오는 공시 중 유상증자, 전환사채, 합병, 최대주주 변경, 거래정지 같은 큰 사안을 먼저 보여 주고,
공시마다 그것이 어떤 종류인지 한 줄로 설명하며 원문 링크를 붙입니다. 관심 종목의 공시는 맨 위에 모입니다.

> **자료를 모아 보여 드리는 도구이며, 투자 권유가 아닙니다.** 무엇을 사고팔지 추천하지 않고, 주가를 예측하지 않습니다.
> 공시를 빠짐없이 모아 더 넓게 볼 수 있게 도울 뿐이며, 판단은 직접 하셔야 합니다.

## 이렇게 물어보세요

Claude Code에서 평소처럼 말하면 됩니다.

- "오늘 공시 정리해 줘"
- "지난 일주일 유상증자·전환사채 공시한 회사 보여 줘"
- "에코프로 최근 6개월 공시"
- "삼성전자, SK하이닉스 관심 종목에 추가해 줘"

```
# 공시 레이더 · 2026-12-02 (수)

코스피·코스닥 상장사 공시 412건: 큰 사안 21 · 눈여겨볼 사안 160 · 일상 공시 131 · 기타 100

## 관심 종목 · 1건
- 삼성전자 005930 · 임원ㆍ주요주주특정증권등소유상황보고서 (일상 공시) [원문]
  - 임원·주요주주가 자기 회사 주식을 사거나 판 내역 보고

## 시장 전체 · 큰 사안 21건
### 나중에 주식으로 바꿀 수 있는 채권(CB·BW·EB) 발행. 전환되면 주식 수가 늘어남 · 4건
- ○○○ 123456 · 주요사항보고서(전환사채권발행결정) (큰 사안) [원문]
...
```

(위 숫자와 회사는 예시입니다.)

## 기업 팩트시트 (무료 계정: 매달 5개 기업)

"삼성전자 팩트시트 보여 줘"라고 하면 한 회사를 한 장으로 정리합니다. 전 영업일 종가, 시가총액, 1개월·3개월·1년 주가 변화,
PER·PBR, 최근 1년 매출·이익, 이익률, ROE, 부채비율, 분기 실적(전년 같은 분기 대비), 같은 업종과 시장 전체에서
각 값이 몇 번째 백분위인지, 1년 주식 수 증가(희석), 임원·주요주주 거래, 최근 6개월 공시를 출처와 함께 보여 줍니다.

- 자료는 The Light Engine이 매일 밤 공개 자료(OpenDART, 공공데이터포털 주식시세)로 미리 계산해 둡니다.
  OpenDART 키가 없어도 됩니다.
- GitHub 계정으로 로그인합니다. Claude에게 "로그인해 줘"라고 하면 코드를 보여 주고, github.com/login/device 에 입력하면 됩니다.
  로그인 정보는 내 컴퓨터의 `~/.kstock/account.json`에만 저장됩니다(본인만 읽기 가능).
- 무료 계정은 매달(한국 시간) 5개 기업까지 열 수 있고, 이미 연 기업은 그달 안에 다시 봐도 세지 않습니다.
  한도 없이 쓰려면 [Pro](https://thelightengine.github.io/kstock/)가 있습니다.
- 백분위는 값의 크기일 뿐 좋고 나쁨이 아닙니다. 부채비율이 높아도 백분위는 높게 나옵니다.

## 설치

1. Claude Code에서:
   ```
   /plugin marketplace add thelightengine/kstock-radar
   /plugin install kstock-radar@thelightengine
   ```
2. **OpenDART API 키 (무료)**: [opendart.fss.or.kr](https://opendart.fss.or.kr)에서 회원가입 → 인증키 신청/관리 → 인증키 신청. 바로 발급됩니다.
3. 키 저장: Claude에게 "공시 레이더 설정해 줘"라고 하면 터미널에 붙여 넣을 명령을 알려 줍니다.
   키는 채팅이 아니라 **본인 터미널에서** 입력하며, 내 컴퓨터의 `~/.kstock/.env`에만 저장됩니다(본인만 읽기 가능).

필요한 것: macOS 또는 Linux, Python 3.9 이상(macOS 기본 포함). 추가로 설치할 패키지는 없습니다.

## 단계는 이렇게 나눕니다

공시의 **종류**에 따른 분류입니다. 좋고 나쁨이나 주가 방향을 뜻하지 않습니다.

| 단계 | 예 |
|---|---|
| 3 · 큰 사안 | 유상증자, 전환사채(CB·BW·EB), 감자, 합병·분할, 최대주주 변경, 횡령·배임, 거래정지·관리종목·상장폐지 |
| 2 · 눈여겨볼 사안 | 공급계약, 실적, 자기주식 취득·처분, 무상증자, 배당, 5% 지분 변동, 소송, 조회공시, 밸류업 계획 |
| 1 · 일상 공시 | 정기 보고서, 임원 주식 보고, IR, 주주총회, 채무보증 |
| 0 · 기타 | 그 밖의 공시 |

종속회사(자회사)의 사안을 모회사가 알린 공시는 최대 2단계로 두고, 설명에 자회사 사안임을 밝힙니다.

## 데이터와 개인정보

- 출처: 금융감독원 전자공시시스템(DART) [OpenDART API](https://opendart.fss.or.kr). 본인 키로 직접 받습니다. 이 플러그인은 데이터를 따로 배포하지 않습니다.
- 모든 자료는 내 컴퓨터의 `~/.kstock/`에만 저장됩니다. 외부 서버로 보내는 것은 없습니다.
- OpenDART 하루 호출 한도(키당 20,000회) 안에서 동작하도록 받은 자료를 저장해 다시 씁니다.
- 삭제: `/plugin uninstall kstock-radar@thelightengine` 후 `~/.kstock` 폴더를 지우면 됩니다.

## 직접 실행하기

```bash
cd <플러그인 폴더> && python3 -m kstock radar            # 최근 영업일
python3 -m kstock radar --days 7 --min-level 2          # 최근 7일, 눈여겨볼 사안 이상
python3 -m kstock company 삼성전자 --days 180
python3 -m kstock watch add 삼성전자 SK하이닉스
python3 -m kstock radar --format json                   # 다른 분석에 쓸 JSON
python3 -m kstock login                                 # GitHub 로그인 시작 (코드 표시), 승인 후 login --wait
python3 -m kstock fact 삼성전자                          # 기업 팩트시트
python3 -m kstock plan                                  # 내 플랜과 이번 달 사용량
```

테스트: `python3 tests/test_kstock.py`, `python3 tests/test_factsheet.py` (인터넷·키 없이 동작)

---

## English

**kstock-radar** is a Claude Code plugin that gathers each day's DART filings for every KOSPI/KOSDAQ company and
sorts them by type of event (new shares, convertible bonds, mergers, control changes, trading halts, contracts,
earnings, buybacks, 5% stakes …), each with a one-line plain-Korean description and a link to the original.
Your watchlist comes first.

It is a data tool, not investment advice: it never recommends buying or selling and never predicts prices.
You need a free OpenDART API key. Everything stays on your machine in `~/.kstock/`. Python 3.9+, standard
library only.

```
/plugin marketplace add thelightengine/kstock-radar
/plugin install kstock-radar@thelightengine
```

MIT License · © 2026 The Light Engine
