# Claude × TradingView 차트 애널리스트

Claude에게 말로 물어보면 차트를 분석하고, 판단 이유를 설명하고, 손익비를 계산하고,
TradingView 알림까지 만들어 주는 MCP 도구입니다.

| 할 수 있는 것 | 도구 |
|---|---|
| 볼린저 밴드 · 매물대 · RSI(다이버전스) · 이동평균선 · 지지 이탈 분석 | `analyze_chart` |
| 전체 방향(상승/하락/횡보) + 판단(매수 검토/관망/비중 축소) + **이유** | `analyze_chart` |
| 진입가·손절가·익절가, 포지션 크기, 손익비 | `risk_reward` |
| 핵심 가격에 알림 거는 Pine Script 생성 (감시는 TradingView가 24시간) | `create_tradingview_alerts` |
| 분석 결과를 **카드뉴스 6장**(차트·분석표·손익비·알림·요약)으로 디자인 | `create_visual_report` |

> **알림은 Claude가 만들고, 감시는 TradingView가 합니다.**
> TradingView는 외부 프로그램이 차트·알림을 직접 조작하는 공개 API를 제공하지 않습니다.
> 그래서 이 도구는 거래소 공개 시세로 직접 분석하고, 알림은 Pine Script로 만들어 TradingView에 한 번 붙여넣는 방식입니다.

## 0. 가장 쉬운 방법: 웹 화면 (더블클릭)

`trading-analyst` 폴더의 **`start_web.bat`** 을 더블클릭하세요.

- 처음 한 번은 필요한 프로그램을 자동으로 설치해요 (1~2분)
- 브라우저에 `http://127.0.0.1:8877` 가 열리고, 종목과 봉 간격을 고르면 카드뉴스 분석이 나와요
- 위쪽 **💰 리스크** 칸에 계좌 금액, 리스크 %, 진입가·손절가·익절가, 손익비를 넣고 **다시 계산**을 누르면 포지션 크기가 바뀌어요. 비워 둔 가격은 자동으로 정하고, 계좌·리스크·손익비는 다음에도 기억해요
- 위쪽 메뉴에서 **알림 스크립트 받기**(TradingView용 Pine Script)와 **PDF 저장**을 할 수 있어요
- **바탕화면 바로 가기**: `make_shortcut.bat` 을 한 번 더블클릭하면 바탕화면에 [AI 차트 분석] 아이콘이 생겨요
- 검은 창을 닫으면 웹 화면도 꺼져요. 내 PC 안에서만 열리는 화면이라 다른 사람은 접속할 수 없어요

## 1. 설치 (Windows)

```bat
cd trading-analyst
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

시험해 보기:

```bat
.venv\Scripts\python analyze.py BTCUSDT 4h --pine
.venv\Scripts\python analyze.py NVDA 4h
.venv\Scripts\python analyze.py KRW-BTC 1d
.venv\Scripts\python analyze.py BTCUSDT 4h --html   # 카드뉴스 리포트를 브라우저로 열기
```

## 2. Claude Desktop에 연결

Claude Desktop → 설정 → 개발자 → 구성 편집 (`%APPDATA%\Claude\claude_desktop_config.json`) 에 추가:

```json
{
  "mcpServers": {
    "tradingview-analyst": {
      "command": "C:\\경로\\inventory\\trading-analyst\\.venv\\Scripts\\python.exe",
      "args": ["C:\\경로\\inventory\\trading-analyst\\mcp_server.py"]
    }
  }
}
```

Claude Desktop을 완전히 종료했다가 다시 켜면 도구 목록에 `tradingview-analyst`가 보입니다.

Claude Code를 쓴다면:

```bat
claude mcp add tradingview-analyst -- C:\경로\trading-analyst\.venv\Scripts\python.exe C:\경로\trading-analyst\mcp_server.py
```

## 3. 이렇게 물어보세요

- "BTC 4시간봉 분석해줘"
- "NVDA 4시간봉에서 상승 신호 찾고 매매 근거 정리해줘"
- "왜 관망이야? 이유 설명해줘"
- "진입 47,700, 손절 46,000, 익절 51,100이면 손익비랑 포지션 크기 계산해줘 (계좌 1만 달러, 리스크 1%)"
- "매물대랑 이평선에 알림 걸어줘" → Pine Script가 `output/` 폴더에 저장됩니다
- "BTC 4시간봉 카드뉴스로 만들어줘" → 슬라이드 6장짜리 HTML 리포트가 브라우저로 열립니다

프롬프트 목록의 **trading_check** 를 고르면 분석 → 판단 → 손익비 → 알림을 한 번에 진행합니다.

## 4. TradingView에 알림 등록 (1분, 한 번만)

1. TradingView 차트 아래 **Pine 편집기** 열기 → Claude가 준 코드 전체 붙여넣기 → **차트에 추가**
2. 차트에 이평선·볼린저 밴드·매물대·알림 가격선이 그려집니다
3. **알림 만들기**(Alt+A) → 조건: `Claude 레벨 · …` → **alert() 함수 호출만** → 생성
4. 앱 푸시를 켜 두면 "BTCUSDT 58,000 돌파 (매물대 하단)" 같은 알림이 휴대폰으로 옵니다

레벨이 바뀌면 Claude에게 다시 "알림 갱신해줘"라고 한 뒤 같은 지표의 코드를 교체하면 됩니다.

## 지원 심볼

| 입력 예 | 데이터 |
|---|---|
| `BTCUSDT`, `BTCUSD`, `ETH`, `binance:SOLUSDT` | Binance 공개 시세 |
| `KRW-BTC`, `upbit:ETH` | Upbit 공개 시세 |
| `NVDA`, `AAPL`, `005930.KS`, `^GSPC` | Yahoo Finance (4h는 1h를 합쳐서 계산) |
| TradingView에서 내보낸 CSV | `csv_path` 인자 (차트 ⋯ → 차트 데이터 내보내기) |

간격: `15m`, `1h`, `4h`, `1d`, `1w` (한글 `4시간`도 인식)

## 분석 기준

- **이동평균선**: 단순이평 20 / 50. 현재가가 두 선 위·사이·아래인지, 정배열/역배열
- **볼린저 밴드**: 20, 2σ. 하단 이탈 후 복귀 / 상단 돌파 후 복귀 / 밴드 위치
- **RSI(14)**: 과매도·과매수·중립, 최근 과매도 탈출, 강세·약세 다이버전스
- **매물대**: 최근 300봉 거래량을 가격대별로 나눈 Volume Profile. 현재가 위 가장 가까운 거래 밀집 구간을 저항, 아래를 지지로 표시
- **지지 이탈**: 직전 스윙 저점을 종가로 깨고 아래에 머무는지
- **판단**: 위 항목을 점수로 합산(+3 이상 매수 검토, −3 이하 비중 축소, 그 사이 관망)하고, 이유를 함께 적습니다
- **손익비 예시**: 최근 10봉 저점 − 0.25 ATR (최대 2 ATR) 을 손절, 1:2 익절, 계좌의 1% 리스크

> 분석 보조 도구이며 투자 권유가 아닙니다. 판단과 책임은 본인에게 있습니다.
