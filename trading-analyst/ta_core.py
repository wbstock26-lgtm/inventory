"""
차트 분석 엔진 (Claude x TradingView)

- 시세 가져오기: Binance(코인 USDT), Upbit(KRW-코인), Yahoo Finance(주식), TradingView 내보내기 CSV
- 지표: 볼린저 밴드, 매물대(Volume Profile), RSI(+다이버전스), 이동평균선, 지지 이탈
- 판단: 상승/하락 방향, 매수 검토 / 관망 / 비중 축소 + 이유
- 손익비 계산, TradingView 알림용 Pine Script 생성

투자 권유가 아닌 분석 보조 도구입니다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (chart-analyst)"}

# ---------------------------------------------------------------------------
# 1. 데이터
# ---------------------------------------------------------------------------
_BINANCE_IV = {"1m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d", "1w"}
_UPBIT_IV = {"1m": "minutes/1", "5m": "minutes/5", "15m": "minutes/15", "30m": "minutes/30",
             "1h": "minutes/60", "4h": "minutes/240", "1d": "days", "1w": "weeks"}
_CRYPTO = {"BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "BNB", "AVAX", "LINK", "DOT", "TRX", "SUI"}


def normalize_interval(iv: str) -> str:
    s = iv.strip().lower().replace("시간", "h").replace("분", "m").replace("일", "d").replace("주", "w")
    s = s.replace(" ", "")
    alias = {"240": "4h", "60": "1h", "d": "1d", "w": "1w", "h": "1h", "4hour": "4h", "daily": "1d"}
    return alias.get(s, s)


def _binance(symbol: str, interval: str, limit: int) -> pd.DataFrame:
    rows: list = []
    end = None
    while len(rows) < limit:
        params = {"symbol": symbol, "interval": interval, "limit": min(1000, limit - len(rows))}
        if end:
            params["endTime"] = end
        r = requests.get("https://api.binance.com/api/v3/klines", params=params, headers=UA, timeout=15)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows = batch + rows
        end = batch[0][0] - 1
        if len(batch) < params["limit"]:
            break
    df = pd.DataFrame(rows, columns=list("tohlcv") + ["ct", "qv", "n", "tb", "tq", "x"])
    df = df[list("tohlcv")].astype(float)
    df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    return df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})


def _upbit(market: str, interval: str, limit: int) -> pd.DataFrame:
    path = _UPBIT_IV.get(interval)
    if not path:
        raise ValueError(f"Upbit는 {interval} 간격을 지원하지 않습니다")
    rows: list = []
    to = None
    while len(rows) < limit:
        params = {"market": market, "count": min(200, limit - len(rows))}
        if to:
            params["to"] = to
        r = requests.get(f"https://api.upbit.com/v1/candles/{path}", params=params, headers=UA, timeout=15)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows += batch
        to = batch[-1]["candle_date_time_utc"]
        if len(batch) < params["count"]:
            break
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df["candle_date_time_utc"], utc=True)
    df = df.rename(columns={"opening_price": "open", "high_price": "high", "low_price": "low",
                            "trade_price": "close", "candle_acc_trade_volume": "volume"})
    return df[["open", "high", "low", "close", "volume"]].astype(float).sort_index()


def _yahoo(symbol: str, interval: str, limit: int) -> pd.DataFrame:
    # Yahoo는 4h가 없어서 1h를 받아 4h로 합칩니다
    y_iv, resample = interval, None
    if interval in ("2h", "4h", "6h", "12h"):
        y_iv, resample = "1h", interval
    rng = {"1m": "7d", "5m": "60d", "15m": "60d", "30m": "60d", "1h": "730d", "1d": "10y", "1w": "10y"}.get(y_iv, "730d")
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                     params={"interval": y_iv.replace("1w", "1wk"), "range": rng}, headers=UA, timeout=15)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close", "volume")},
                      index=pd.to_datetime(res["timestamp"], unit="s", utc=True)).dropna()
    if resample:
        df = df.resample(resample.replace("h", "h"), origin="start_day").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    return df.tail(limit)


def load_csv(path: str) -> pd.DataFrame:
    """TradingView '차트 데이터 내보내기' CSV (time,open,high,low,close,Volume,...)"""
    raw = pd.read_csv(path)
    cols = {c.lower().strip(): c for c in raw.columns}
    need = ["open", "high", "low", "close"]
    if not all(n in cols for n in need):
        raise ValueError(f"CSV에 open/high/low/close 열이 필요합니다 (발견: {list(raw.columns)})")
    df = pd.DataFrame({n: raw[cols[n]].astype(float) for n in need})
    df["volume"] = raw[cols["volume"]].astype(float) if "volume" in cols else 1.0
    t = cols.get("time") or cols.get("date") or cols.get("datetime")
    if t:
        ts = raw[t]
        df.index = (pd.to_datetime(ts, unit="s", utc=True) if np.issubdtype(ts.dtype, np.number)
                    else pd.to_datetime(ts, utc=True))
    return df.dropna()


def _base(symbol: str) -> str:
    s = symbol.upper().split(":")[-1].replace("KRW-", "")
    return s[:-4] if s.endswith("USDT") else s[:-3] if s.endswith("USD") else s


def is_crypto(symbol: str) -> bool:
    s = symbol.upper().split(":")[-1]
    return s.startswith("KRW-") or s.endswith("USDT") or _base(s) in _CRYPTO


def fetch(symbol: str, interval: str = "4h", bars: int = 500) -> tuple[pd.DataFrame, str]:
    """심볼을 보고 거래소를 골라 시세를 가져옵니다. (df, 출처) 반환"""
    iv = normalize_interval(interval)
    s = symbol.strip().upper()
    src = None
    if ":" in s:
        src, s = s.split(":", 1)
    if src in ("UPBIT",) or s.startswith("KRW-"):
        m = s if s.startswith("KRW-") else f"KRW-{s.replace('KRW', '')}"
        return _upbit(m, iv, bars), f"Upbit {m}"
    base = s.replace("USDT", "").replace("USD", "")
    if src in ("BINANCE", "BITSTAMP", "COINBASE", "CRYPTO") or s.endswith("USDT") or (
            s.endswith("USD") and base in _CRYPTO) or s in _CRYPTO:
        pair = f"{base}USDT"
        if iv not in _BINANCE_IV:
            raise ValueError(f"지원하지 않는 간격: {iv}")
        return _binance(pair, iv, bars), f"Binance {pair}"
    return _yahoo(s, iv, bars), f"Yahoo {s}"


# ---------------------------------------------------------------------------
# 2. 지표
# ---------------------------------------------------------------------------
def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def pivots(s: pd.Series, k: int, kind: str) -> list[int]:
    v = s.values
    out = []
    for i in range(k, len(v) - k):
        w = v[i - k:i + k + 1]
        if (kind == "low" and v[i] == w.min()) or (kind == "high" and v[i] == w.max()):
            out.append(i)
    return out


def volume_profile(df: pd.DataFrame, bins: int = 60, pct: float = 75, max_width_pct: float = 8.0) -> dict:
    lo, hi = df["low"].min(), df["high"].max()
    edges = np.linspace(lo, hi, bins + 1)
    vol = np.zeros(bins)
    for l, h, v in zip(df["low"].values, df["high"].values, df["volume"].values):
        a = max(0, np.searchsorted(edges, l, "right") - 1)
        b = min(bins - 1, np.searchsorted(edges, h, "right") - 1)
        vol[a:b + 1] += v / (b - a + 1)
    thr = np.percentile(vol, pct)
    zones, i = [], 0
    while i < bins:
        if vol[i] >= thr:
            j = i
            while j + 1 < bins and vol[j + 1] >= thr:
                j += 1
            # 너무 넓은 구간은 거래량이 가장 몰린 부분만 남깁니다
            step = edges[1] - edges[0]
            w = max(1, int((edges[i] + edges[j + 1]) / 2 * max_width_pct / 100 / step))
            a, b = i, j
            if j - i + 1 > w:
                sums = [vol[k:k + w].sum() for k in range(i, j - w + 2)]
                a = i + int(np.argmax(sums))
                b = a + w - 1
            zones.append({"low": float(edges[a]), "high": float(edges[b + 1]), "volume": float(vol[a:b + 1].sum())})
            i = j + 1
        else:
            i += 1
    poc = int(vol.argmax())
    return {"poc": float((edges[poc] + edges[poc + 1]) / 2), "zones": zones}


def nice(x: float) -> float:
    """가격 크기에 맞춰 보기 좋게 반올림 (58,123 -> 58,100 / 130.82 -> 130.8)"""
    if x <= 0 or not math.isfinite(x):
        return x
    step = 10 ** (math.floor(math.log10(x)) - 2)
    return round(round(x / step) * step, 8)


def fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.0f}"
    if x >= 1:
        return f"{x:,.2f}"
    return f"{x:.6g}"


# ---------------------------------------------------------------------------
# 3. 분석
# ---------------------------------------------------------------------------
@dataclass
class Analysis:
    symbol: str
    interval: str
    source: str
    price: float
    direction: str
    verdict: str
    why: str
    score: int
    period_high: float
    period_low: float
    bb: dict
    rsi: dict
    ma: dict
    vp: dict
    support_break: dict | None
    reasons: list[str] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    plan: dict | None = None


def analyze(df: pd.DataFrame, symbol: str = "", interval: str = "", source: str = "",
            ma_fast: int = 20, ma_slow: int = 50, lookback: int = 300) -> Analysis:
    if len(df) < max(ma_slow, 30) + 5:
        raise ValueError(f"캔들이 부족합니다 ({len(df)}개). 최소 {ma_slow + 5}개 필요")
    df = df.copy()
    c = df["close"]
    price = float(c.iloc[-1])
    win = df.tail(lookback)
    score, reasons, why = 0, [], []

    # 이동평균선
    f, s = c.rolling(ma_fast).mean(), c.rolling(ma_slow).mean()
    fv, sv = float(f.iloc[-1]), float(s.iloc[-1])
    slope = float(s.iloc[-1] - s.iloc[-6])
    above = sum(price > x for x in (fv, sv))
    if above == 2:
        ma_state = "두 선 모두 위"
    elif above == 0:
        ma_state = "두 선 모두 아래"
    else:
        ma_state = "두 선 사이"
    score += (1 if price > fv else -1) + (1 if price > sv else -1) + (1 if fv > sv else -1)
    if fv > sv and slope > 0 and price > sv:
        direction = "상승"
    elif fv < sv and slope < 0 and price < sv:
        direction = "하락"
    else:
        direction = "횡보"
    reasons.append(f"이동평균선 {ma_fast}/{ma_slow}: {fmt(fv)} · {fmt(sv)} → 현재가는 {ma_state}")
    if above == 0:
        why.append("이평선 아래")
    elif above == 2:
        why.append("이평선 위")

    # 볼린저 밴드
    mid = c.rolling(20).mean()
    sd = c.rolling(20).std(ddof=0)
    up, lo = mid + 2 * sd, mid - 2 * sd
    pos = float((price - lo.iloc[-1]) / (up.iloc[-1] - lo.iloc[-1]))
    recent_below = bool((c.tail(10) < lo.tail(10)).iloc[:-1].any())
    recent_above = bool((c.tail(10) > up.tail(10)).iloc[:-1].any())
    if price < lo.iloc[-1]:
        bb_state = "하단 이탈 중"
    elif price > up.iloc[-1]:
        bb_state = "상단 돌파 중"
        score -= 1
    elif recent_below:
        bb_state = "하단 이탈 후 복귀"
        score += 1
    elif recent_above:
        bb_state = "상단 돌파 후 복귀"
        score -= 1
    else:
        bb_state = "밴드 상단권" if pos > 0.7 else "밴드 하단권" if pos < 0.3 else "밴드 중앙"
    width = float((up.iloc[-1] - lo.iloc[-1]) / mid.iloc[-1] * 100)
    reasons.append(f"볼린저 밴드(20,2): {bb_state} (하단 {fmt(lo.iloc[-1])} · 중심 {fmt(mid.iloc[-1])} · 상단 {fmt(up.iloc[-1])}, 폭 {width:.1f}%)")

    # RSI + 다이버전스
    r = rsi(c)
    rv = float(r.iloc[-1])
    rmin = float(r.tail(15).min())
    if rv < 30:
        r_state = "과매도"
    elif rv > 70:
        r_state = "과매수"
        score -= 1
    elif rmin < 30:
        r_state = "과매도에서 중립으로"
        score += 1
    else:
        r_state = "중립"
    div = None
    lows = [i for i in pivots(df["low"].iloc[-120:], 3, "low")]
    highs = [i for i in pivots(df["high"].iloc[-120:], 3, "high")]
    base = len(df) - min(120, len(df))
    if len(lows) >= 2 and lows[-1] + base >= len(df) - 20:
        a, b = lows[-2] + base, lows[-1] + base
        if df["low"].iloc[b] < df["low"].iloc[a] and r.iloc[b] > r.iloc[a]:
            div = "강세 다이버전스"
            score += 2
    if div is None and len(highs) >= 2 and highs[-1] + base >= len(df) - 20:
        a, b = highs[-2] + base, highs[-1] + base
        if df["high"].iloc[b] > df["high"].iloc[a] and r.iloc[b] < r.iloc[a]:
            div = "약세 다이버전스"
            score -= 2
    reasons.append(f"RSI(14): {rv:.2f} {r_state}" + (f" · {div} 발생" if div else ""))

    # 매물대
    vp = volume_profile(win)
    above_z = [z for z in vp["zones"] if z["low"] > price]
    below_z = [z for z in vp["zones"] if z["high"] < price]
    in_z = [z for z in vp["zones"] if z["low"] <= price <= z["high"]]
    res = min(above_z, key=lambda z: z["low"]) if above_z else None
    sup = max(below_z, key=lambda z: z["high"]) if below_z else None
    for z in vp["zones"]:
        z["low"], z["high"] = nice(z["low"]), nice(z["high"])
    vp_txt = []
    if in_z:
        vp_txt.append(f"매물대 안 ({fmt(in_z[0]['low'])}~{fmt(in_z[0]['high'])})")
    if res:
        dist = (res["low"] / price - 1) * 100
        vp_txt.append(f"위쪽 매물대 {fmt(res['low'])}~{fmt(res['high'])} 저항 (+{dist:.1f}%)")
        if dist < 3:
            score -= 1
        why.append("위쪽 매물대")
    if sup:
        vp_txt.append(f"아래 매물대 {fmt(sup['low'])}~{fmt(sup['high'])} 지지")
    reasons.append("매물대: " + (" / ".join(vp_txt) if vp_txt else "뚜렷한 매물대 없음") + f" · POC {fmt(nice(vp['poc']))}")

    # 지지 이탈
    sb = None
    piv = [i for i in pivots(df["low"], 5, "low") if i < len(df) - 15]
    for i in reversed(piv[-8:]):
        lvl = float(df["low"].iloc[i])
        after = c.iloc[i + 1:]
        broke = after[after < lvl]
        if len(broke) and price < lvl:
            sb = {"level": nice(lvl), "bars_ago": int(len(df) - 1 - df.index.get_loc(broke.index[0]))}
            break
    if sb:
        score -= 1
        reasons.append(f"지지 이탈: {fmt(sb['level'])} 지지선을 {sb['bars_ago']}봉 전에 깨고 아래에 있음 → 이제 저항 역할")

    # 기간 고점/저점, 반등
    ph, pl = float(win["high"].max()), float(win["low"].min())
    bounce = (price / pl - 1) * 100
    last_low_idx = int(np.argmin(win["low"].values))
    if bounce > 1 and last_low_idx > len(win) - 30:
        reasons.append(f"저점 {fmt(pl)} 후 반등 중 (+{bounce:.1f}%)")
        why.append("반등 확인 중")

    if score >= 3:
        verdict = "매수 검토"
    elif score <= -3:
        verdict = "비중 축소"
    else:
        verdict = "관망"
    if not why:
        why.append(f"점수 {score:+d}")

    # 알림 레벨
    alerts = [{"price": nice(sv), "kind": "cross", "label": f"이동평균선({ma_slow})", "dynamic": True}]
    if res:
        alerts += [{"price": res["low"], "kind": "up", "label": "매물대 하단"},
                   {"price": res["high"], "kind": "up", "label": "매물대 상단"}]
    if sb:
        alerts.append({"price": sb["level"], "kind": "up", "label": "이탈한 지지선 회복"})
    alerts.append({"price": nice(pl), "kind": "down", "label": "기간 저점"})

    return Analysis(
        symbol=symbol, interval=interval, source=source, price=price, direction=direction,
        verdict=verdict, why=" + ".join(why), score=score, period_high=ph, period_low=pl,
        bb={"state": bb_state, "upper": float(up.iloc[-1]), "mid": float(mid.iloc[-1]),
            "lower": float(lo.iloc[-1]), "width_pct": width},
        rsi={"value": rv, "state": r_state, "divergence": div},
        ma={"fast_len": ma_fast, "slow_len": ma_slow, "fast": fv, "slow": sv, "state": ma_state},
        vp={"poc": vp["poc"], "zones": vp["zones"], "resistance": res, "support": sup},
        support_break=sb, reasons=reasons, alerts=alerts,
        plan=suggest_plan(df, price, res),
    )


# ---------------------------------------------------------------------------
# 4. 손익비
# ---------------------------------------------------------------------------
def risk_reward(entry: float, stop: float, target: float | None = None, rr: float = 2.0,
                account: float = 10_000, risk_pct: float = 1.0) -> dict:
    risk_unit = abs(entry - stop)
    if risk_unit == 0:
        raise ValueError("진입가와 손절가가 같습니다")
    side = "롱" if stop < entry else "숏"
    if target is None:
        target = entry + rr * (entry - stop)
    reward_unit = abs(target - entry)
    risk_amt = account * risk_pct / 100
    size = risk_amt / risk_unit
    return {"side": side, "entry": entry, "stop": stop, "target": target,
            "rr": reward_unit / risk_unit, "size": size, "notional": size * entry,
            "risk_amount": risk_amt, "reward_amount": size * reward_unit,
            "stop_pct": risk_unit / entry * 100, "target_pct": reward_unit / entry * 100,
            "account": account, "risk_pct": risk_pct}


def make_plan(df: pd.DataFrame, price: float, res: dict | None, account: float = 10_000, risk_pct: float = 1.0,
              entry: float | None = None, stop: float | None = None, target: float | None = None,
              rr: float = 2.0) -> dict:
    """손익비 계획. 비워 둔 값은 자동으로 채웁니다.
    자동 진입가 = 현재가, 자동 손절가 = 최근 10봉 저점 - 0.25ATR (진입가에서 최대 2ATR), 자동 익절가 = 손익비 rr"""
    auto = {"entry": entry is None, "stop": stop is None, "target": target is None}
    if entry is None:
        entry = nice(price)
    if stop is None:
        a = float(atr(df).iloc[-1])
        stop = max(float(df["low"].tail(10).min()) - 0.25 * a, entry - 2 * a)
        stop = nice(stop if stop < entry else entry - a)
    p = risk_reward(entry, stop, target, rr, account, risk_pct)
    if auto["target"]:
        p["target"] = nice(p["target"])
        p["rr"] = abs(p["target"] - entry) / abs(entry - stop)
        p["target_pct"] = abs(p["target"] - entry) / entry * 100
        p["reward_amount"] = p["size"] * abs(p["target"] - entry)
    p["whole"] = math.floor(p["size"])
    p["whole_risk"] = p["whole"] * abs(entry - stop)
    p["auto"] = auto
    p["next_resistance"] = res["low"] if res else None
    return p


def suggest_plan(df: pd.DataFrame, price: float, res: dict | None, rr: float = 2.0) -> dict:
    return make_plan(df, price, res, rr=rr)


def plan_text(p: dict, unit: str = "") -> str:
    lines = [
        f"| 항목 | 값 |", "|---|---|",
        f"| 방향 | {p['side']} |",
        f"| 진입가 | {fmt(p['entry'])} |",
        f"| 손절가 | {fmt(p['stop'])} (-{p['stop_pct']:.2f}%) |",
        f"| 익절가 | {fmt(p['target'])} (+{p['target_pct']:.2f}%) |",
        f"| 포지션 크기 | {p['size']:.4g}{unit} (약 {fmt(p['notional'])}) |",
        f"| 거래당 리스크 | {fmt(p['risk_amount'])} (계좌 {fmt(p['account'])}의 {p['risk_pct']:.2f}%) |",
        f"| 손익비 | 1 : {p['rr']:.2f} |",
    ]
    if p.get("next_resistance") and p["side"] == "롱" and p["target"] > p["next_resistance"]:
        lines.append(f"\n⚠️ 익절가가 위쪽 매물대 하단 {fmt(p['next_resistance'])} 보다 높습니다. 그 구간에서 막힐 수 있어요.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 5. 보고서 / Pine Script
# ---------------------------------------------------------------------------
def report(a: Analysis) -> str:
    unit = (" " + _base(a.symbol)) if is_crypto(a.symbol) or a.source.startswith(("Binance", "Upbit")) else "주"
    rows = [
        f"## {a.symbol} · {a.interval} 차트 분석",
        f"_데이터: {a.source}_\n",
        "| 항목 | 상태 |", "|---|---|",
        f"| 전체 방향 | **{a.direction}** |",
        f"| 볼린저 밴드 | {a.bb['state']} |",
        f"| 매물대 | " + (f"{fmt(a.vp['resistance']['low'])}~{fmt(a.vp['resistance']['high'])} 저항" if a.vp['resistance'] else "위쪽 저항 없음") + " |",
        f"| RSI (14) | {a.rsi['value']:.2f} {a.rsi['state']}" + (f" · {a.rsi['divergence']}" if a.rsi['divergence'] else "") + " |",
        f"| 이동평균선 | {fmt(a.ma['fast'])} · {fmt(a.ma['slow'])} ({a.ma['state']}) |",
        f"| 현재가 | {fmt(a.price)} |",
        f"| 기간 고점 / 저점 | {fmt(a.period_high)} / {fmt(a.period_low)} |",
        f"| 판단 | **{a.verdict}** (점수 {a.score:+d}) |",
        f"\n**왜 {a.verdict}인가?** {a.why}\n",
        "### 근거", *[f"- {x}" for x in a.reasons],
        "\n### 손익비 예시 (계좌 10,000 · 리스크 1%)", plan_text(a.plan, unit),
        "\n### 추천 알림 레벨",
        *[f"- {fmt(x['price'])} {'돌파' if x['kind'] == 'up' else '이탈' if x['kind'] == 'down' else '돌파/이탈'} 시 — {x['label']}" for x in a.alerts],
        "\n_예시 분석이며 투자 권유가 아닙니다._",
    ]
    return "\n".join(rows)


def pine_script(a: Analysis, extra: list[dict] | None = None) -> str:
    levels = list(a.alerts) + list(extra or [])
    title = f"Claude 레벨 · {a.symbol} {a.interval}"
    out = [
        "//@version=6",
        f'indicator("{title}", overlay=true, max_lines_count=50)',
        "// Claude가 분석한 레벨 + 볼린저/이평/RSI 신호. 알림 만들기 → 조건: 이 지표 → 'alert() 함수 호출만'",
        f"maF = ta.sma(close, {a.ma['fast_len']})",
        f"maS = ta.sma(close, {a.ma['slow_len']})",
        "[bbM, bbU, bbL] = ta.bb(close, 20, 2)",
        "r = ta.rsi(close, 14)",
        'plot(maF, "이평 빠른선", color=color.yellow)',
        'plot(maS, "이평 느린선", color=color.red, linewidth=2)',
        'pU = plot(bbU, "BB 상단", color=color.new(color.aqua, 40))',
        'pL = plot(bbL, "BB 하단", color=color.new(color.aqua, 40))',
        "fill(pU, pL, color=color.new(color.aqua, 94))",
        "",
        "// --- 동적 신호 ---",
        "bbReentry = close[1] < bbL[1] and close > bbL",
        "rsiExitOS = ta.crossover(r, 30)",
        "maCrossUp = ta.crossover(close, maS)",
        "maCrossDn = ta.crossunder(close, maS)",
        'plotshape(bbReentry, "BB 하단 복귀", shape.triangleup, location.belowbar, color.aqua, size=size.tiny)',
        f'if bbReentry\n    alert("{a.symbol} 볼린저 하단 이탈 후 복귀", alert.freq_once_per_bar_close)',
        f'if rsiExitOS\n    alert("{a.symbol} RSI 과매도(30) 탈출", alert.freq_once_per_bar_close)',
        f'if maCrossUp\n    alert("{a.symbol} 이동평균선({a.ma["slow_len"]}) 위로 돌파", alert.freq_once_per_bar_close)',
        f'if maCrossDn\n    alert("{a.symbol} 이동평균선({a.ma["slow_len"]}) 아래로 이탈", alert.freq_once_per_bar_close)',
        'alertcondition(bbReentry, "BB 하단 복귀", "볼린저 하단 이탈 후 복귀")',
        'alertcondition(rsiExitOS, "RSI 과매도 탈출", "RSI 30 상향 돌파")',
        "",
        "// --- Claude 가격 레벨 ---",
    ]
    for i, lv in enumerate(levels):
        if lv.get("dynamic"):  # 이동평균선은 위의 동적 알림(maCrossUp/Dn)이 따라갑니다
            continue
        p = float(lv["price"])
        name = f"L{i}"
        col = "color.lime" if lv["kind"] == "up" else "color.red" if lv["kind"] == "down" else "color.orange"
        out.append(f'{name} = {p!r}')
        out.append(f'hline({p!r}, "{lv["label"]} {fmt(p)}", color={col}, linestyle=hline.style_dashed)')
        if lv["kind"] in ("up", "cross"):
            out.append(f'if ta.crossover(close, {name})\n    alert("{a.symbol} {fmt(p)} 돌파 ({lv["label"]})", alert.freq_once_per_bar)')
            out.append(f'alertcondition(ta.crossover(close, {name}), "{fmt(p)} 돌파", "{a.symbol} {fmt(p)} 돌파 ({lv["label"]})")')
        if lv["kind"] in ("down", "cross"):
            out.append(f'if ta.crossunder(close, {name})\n    alert("{a.symbol} {fmt(p)} 이탈 ({lv["label"]})", alert.freq_once_per_bar)')
            out.append(f'alertcondition(ta.crossunder(close, {name}), "{fmt(p)} 이탈", "{a.symbol} {fmt(p)} 이탈 ({lv["label"]})")')
    res = a.vp.get("resistance")
    if res:
        out += [f'zU = hline({float(res["high"])!r}, "매물대 상단", color=color.new(color.blue, 60))',
                f'zL = hline({float(res["low"])!r}, "매물대 하단", color=color.new(color.blue, 60))',
                "fill(zU, zL, color=color.new(color.blue, 85))"]
    return "\n".join(out) + "\n"
