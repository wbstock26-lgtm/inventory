"""
Claude Desktop / Claude Code 에서 쓰는 MCP 서버.
Claude에게 "BTC 4시간봉 분석해줘" 라고 말하면 아래 도구를 호출합니다.
"""
from __future__ import annotations

import os
from pathlib import Path

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

import ta_core as ta

OUT = Path(os.environ.get("TA_OUTPUT_DIR", Path(__file__).parent / "output"))
mcp = _Server("tradingview-analyst")


def _load(symbol: str, interval: str, bars: int, csv_path: str | None):
    if csv_path:
        df = ta.load_csv(csv_path)
        return df, f"CSV {Path(csv_path).name}"
    return ta.fetch(symbol, interval, bars)


@mcp.tool()
def analyze_chart(symbol: str, interval: str = "4h", bars: int = 500, csv_path: str | None = None) -> str:
    """차트를 분석합니다: 볼린저 밴드, 매물대, RSI(다이버전스), 이동평균선, 지지 이탈,
    전체 방향과 판단(매수 검토/관망/비중 축소)과 이유, 손익비 예시, 추천 알림 레벨.

    symbol: BTCUSDT, ETHUSD, KRW-BTC(업비트), NVDA, AAPL, 005930.KS 등.
    interval: 15m, 1h, 4h, 1d, 1w.
    csv_path: TradingView에서 내보낸 CSV 파일 경로 (있으면 symbol 대신 이 데이터를 사용).
    """
    df, src = _load(symbol, interval, bars, csv_path)
    a = ta.analyze(df, symbol.upper(), ta.normalize_interval(interval), src)
    return ta.report(a)


@mcp.tool()
def risk_reward(entry: float, stop: float, target: float | None = None, rr: float = 2.0,
                account: float = 10000, risk_pct: float = 1.0) -> str:
    """손익비와 포지션 크기를 계산합니다. target이 없으면 rr(기본 1:2)로 익절가를 정합니다.
    account: 계좌 크기, risk_pct: 거래당 감당할 손실 비율(%)."""
    return ta.plan_text(ta.risk_reward(entry, stop, target, rr, account, risk_pct))


@mcp.tool()
def create_tradingview_alerts(symbol: str, interval: str = "4h", extra_levels: list[float] | None = None,
                              csv_path: str | None = None) -> str:
    """분석 결과의 핵심 가격(이동평균선, 매물대 상·하단, 기간 저점 등)에 알림을 거는
    TradingView Pine Script를 만들어 파일로 저장하고 내용을 돌려줍니다.
    extra_levels: 사용자가 추가로 원하는 가격 (돌파 알림)."""
    df, src = _load(symbol, interval, 500, csv_path)
    a = ta.analyze(df, symbol.upper(), ta.normalize_interval(interval), src)
    extra = [{"price": p, "kind": "cross", "label": "사용자 지정"} for p in (extra_levels or [])]
    code = ta.pine_script(a, extra)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"alerts_{symbol.upper().replace(':', '_')}_{a.interval}.pine"
    f.write_text(code, encoding="utf-8")
    levels = "\n".join(f"- {ta.fmt(x['price'])} — {x['label']}" for x in a.alerts + extra)
    return (f"가격 알림 {len(a.alerts) + len(extra)}개를 담은 스크립트를 만들었어요 → {f}\n\n{levels}\n\n"
            "TradingView에서: Pine 편집기에 붙여넣기 → 차트에 추가 → 알림 만들기(Alt+A) → 조건: 이 지표, "
            "'alert() 함수 호출만' 선택 → 생성. 이후 감시는 TradingView 서버가 24시간 합니다.\n\n"
            f"```pinescript\n{code}```")


@mcp.tool()
def create_visual_report(symbol: str, interval: str = "4h", csv_path: str | None = None,
                         open_browser: bool = True) -> str:
    """분석 결과를 카드뉴스(슬라이드 6장) 스타일 HTML 리포트로 만들어 저장하고 브라우저로 엽니다.
    차트·매물대·RSI 콜아웃, AI 분석표와 이유, 손익비 카드, 알림 카드, 지표 요약이 들어갑니다."""
    import webbrowser

    import visual
    df, src = _load(symbol, interval, 500, csv_path)
    a = ta.analyze(df, symbol.upper(), ta.normalize_interval(interval), src)
    f = visual.save(df, a, OUT / f"report_{symbol.upper().replace(':', '_')}_{a.interval}.html")
    if open_browser:
        webbrowser.open(f.resolve().as_uri())
    return (f"카드뉴스 리포트를 만들었어요 → {f}\n"
            f"판단: {a.verdict} ({a.direction}) · 이유: {a.why}\n"
            "브라우저에서 각 카드를 캡처하거나 Ctrl+P → PDF로 저장할 수 있어요.")


@mcp.prompt()
def trading_check(symbol: str = "BTCUSDT", interval: str = "4h") -> str:
    """차트 점검 → 판단 → 손익비 → 알림까지 한 번에"""
    return (f"{symbol} {interval} 차트를 analyze_chart로 분석하고, 상승 신호가 있는지 찾아 매매 근거를 정리해줘. "
            "판단의 이유를 설명하고, 손익비 예시를 보여준 뒤, 핵심 레벨에 create_tradingview_alerts로 알림을 만들어줘. "
            "투자 권유가 아니라는 점은 한 줄로만 적어줘.")


if __name__ == "__main__":
    mcp.run()
