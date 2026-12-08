"""
분석 결과를 카드뉴스(슬라이드) 스타일 HTML로 그립니다. 외부 라이브러리 없이 SVG로 그려요.

    import visual
    html = visual.render(df, analysis)   # 문자열
    visual.save(df, analysis, "output/report.html")
"""
from __future__ import annotations

import html as _h
from pathlib import Path

import numpy as np
import pandas as pd

import ta_core as ta

BLUE = "#14a3ee"
INK = "#111418"
UP, DN = "#26c6a0", "#ef4f5f"
FONT = "'Pretendard','Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',sans-serif"


def text_w(text: str, size: float) -> float:
    """대략적인 글자 폭 (한글은 넓게)"""
    return sum(size * (0.98 if ord(ch) > 0x1100 else 0.36 if ch in " ,.·~:" else 0.6) for ch in text)


def esc(s) -> str:
    return _h.escape(str(s))


# ---------------------------------------------------------------------------
# 아이콘 (단순 선 아이콘)
# ---------------------------------------------------------------------------
ICONS = {
    "eye": '<path d="M4 24s8-12 20-12 20 12 20 12-8 12-20 12S4 24 4 24z"/><circle cx="24" cy="24" r="6"/>',
    "brain": '<path d="M18 8a6 6 0 0 0-6 6 6 6 0 0 0-4 10 6 6 0 0 0 4 10 6 6 0 0 0 12 2V12a6 6 0 0 0-6-4zM30 8a6 6 0 0 1 6 6 6 6 0 0 1 4 10 6 6 0 0 1-4 10 6 6 0 0 1-12 2"/>',
    "check": '<circle cx="24" cy="24" r="18"/><path d="M15 24l6 6 12-13"/>',
    "search": '<circle cx="21" cy="21" r="12"/><path d="M30 30l11 11"/>',
    "target": '<circle cx="24" cy="24" r="16"/><circle cx="24" cy="24" r="8"/><circle cx="24" cy="24" r="1.5"/>',
    "bell": '<path d="M12 34h24l-3-5V21a9 9 0 0 0-18 0v8zM20 38a4 4 0 0 0 8 0"/>',
    "calc": '<rect x="10" y="6" width="28" height="36" rx="4"/><path d="M16 14h16M16 22h3M23 22h3M30 22h2M16 29h3M23 29h3M30 29h2M16 36h3M23 36h3M30 36h2"/>',
    "shield": '<path d="M24 5l15 6v11c0 10-7 17-15 20-8-3-15-10-15-20V11z"/><path d="M18 30l12-12M18 19h1M29 29h1"/>',
    "rocket": '<path d="M28 8c6 0 12 2 12 2s2 6 2 12L28 36l-10-10zM18 26l-8 2 6-8h6M28 36l-2 8 8-6v-6M12 40l6-6"/>',
    "book": '<path d="M6 10h14a4 4 0 0 1 4 4v26a4 4 0 0 0-4-4H6zM42 10H28a4 4 0 0 0-4 4v26a4 4 0 0 1 4-4h14z"/>',
}


def icon(name: str, size: int = 52, color: str = BLUE) -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 48 48" fill="none" stroke="{color}" '
            f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def flow(steps: list[tuple[str, str]]) -> str:
    parts = []
    for i, (ic, label) in enumerate(steps):
        if i:
            parts.append('<div class="arrow">→</div>')
        parts.append(f'<div class="step">{icon(ic)}<b>{esc(label)}</b></div>')
    return f'<div class="flow">{"".join(parts)}</div>'


# ---------------------------------------------------------------------------
# 차트 SVG
# ---------------------------------------------------------------------------
class Chart:
    def __init__(self, df: pd.DataFrame, w: int, h: int, bars: int = 150, pad=(16, 90, 48, 20),
                 extra_prices: list[float] | None = None):
        self.d = df.tail(bars)
        self.full = df
        self.w, self.h = w, h
        self.l, self.r, self.t, self.b = pad
        lo, hi = float(self.d["low"].min()), float(self.d["high"].max())
        for p in extra_prices or []:
            lo, hi = min(lo, p), max(hi, p)
        m = (hi - lo) * 0.06
        self.lo, self.hi = lo - m, hi + m
        self.n = len(self.d)
        self.parts: list[str] = []
        self.over: list[str] = []

    def x(self, i: float) -> float:
        return self.l + (i + 0.5) * (self.w - self.l - self.r) / self.n

    def y(self, p: float) -> float:
        return self.t + (self.hi - p) / (self.hi - self.lo) * (self.h - self.t - self.b)

    def idx(self, ts) -> int:
        return int(self.d.index.get_loc(ts))

    def grid(self):
        step = _nice_step((self.hi - self.lo) / 6)
        v = np.ceil(self.lo / step) * step
        while v < self.hi:
            y = self.y(v)
            self.parts.append(f'<line x1="{self.l}" x2="{self.w - self.r + 6}" y1="{y:.1f}" y2="{y:.1f}" stroke="#ffffff10"/>'
                              f'<text x="{self.w - self.r + 12}" y="{y + 5:.1f}" class="ax">{ta.fmt(v)}</text>')
            v += step
        self.parts.append(f'<line x1="{self.w - self.r + 4}" x2="{self.w - self.r + 4}" y1="{self.t}" y2="{self.h - self.b}" stroke="#ffffff30"/>')

    def candles(self):
        cw = max(1.2, (self.w - self.l - self.r) / self.n * 0.62)
        for i, (o, hh, ll, c) in enumerate(self.d[["open", "high", "low", "close"]].values):
            col = UP if c >= o else DN
            x = self.x(i)
            y1, y2 = self.y(max(o, c)), self.y(min(o, c))
            self.parts.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{self.y(hh):.1f}" y2="{self.y(ll):.1f}" stroke="{col}" stroke-width="1"/>'
                              f'<rect x="{x - cw / 2:.1f}" y="{y1:.1f}" width="{cw:.1f}" height="{max(1, y2 - y1):.1f}" fill="{col}"/>')

    def line(self, s: pd.Series, color: str, width: float = 2.5, dash: str = ""):
        s = s.reindex(self.d.index)
        pts = [f"{self.x(i):.1f},{self.y(v):.1f}" for i, v in enumerate(s.values) if np.isfinite(v)]
        if pts:
            self.parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="{width}" '
                              f'stroke-linejoin="round" {f"stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>')

    def band(self, upper: pd.Series, lower: pd.Series, color: str):
        u, lo = upper.reindex(self.d.index), lower.reindex(self.d.index)
        ok = [i for i in range(self.n) if np.isfinite(u.iloc[i]) and np.isfinite(lo.iloc[i])]
        if not ok:
            return
        top = [f"{self.x(i):.1f},{self.y(u.iloc[i]):.1f}" for i in ok]
        bot = [f"{self.x(i):.1f},{self.y(lo.iloc[i]):.1f}" for i in reversed(ok)]
        self.parts.append(f'<polygon points="{" ".join(top + bot)}" fill="{color}" fill-opacity="0.07"/>')
        self.line(upper, color, 1.3)
        self.line(lower, color, 1.3)

    def zone(self, lo: float, hi: float, color: str = BLUE):
        y1, y2 = self.y(hi), self.y(lo)
        self.parts.append(f'<rect x="{self.l}" y="{y1:.1f}" width="{self.w - self.l - self.r}" height="{y2 - y1:.1f}" '
                          f'fill="{color}" fill-opacity="0.22" stroke="{color}" stroke-opacity="0.6"/>')

    def hline(self, p: float, color: str, label: str | None = None, dash="7 6", label_y: float | None = None):
        y = self.y(p)
        ly = label_y if label_y is not None else y - 8
        self.parts.append(f'<line x1="{self.l}" x2="{self.w - self.r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{color}" stroke-width="1.6" stroke-dasharray="{dash}"/>')
        if label:
            tw = text_w(label, 24) + 16
            self.over.append(f'<rect x="{self.l}" y="{ly - 24:.1f}" width="{tw:.0f}" height="32" rx="6" fill="#ffffffe0"/>'
                             f'<text x="{self.l + 8}" y="{ly:.1f}" class="hl" fill="{color}">{esc(label)}</text>')

    def price_tag(self, p: float):
        y = self.y(p)
        self.parts.append(f'<line x1="{self.l}" x2="{self.w - self.r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{UP}" stroke-dasharray="2 4"/>')
        self.over.append(f'<rect x="{self.w - self.r + 2}" y="{y - 15:.1f}" width="{self.r - 4}" height="30" rx="4" fill="#1fb57d" stroke="#bff5dc"/>'
                         f'<text x="{self.w - self.r / 2}" y="{y + 6:.1f}" text-anchor="middle" class="tag">{ta.fmt(p)}</text>')

    def callout(self, i: float, p: float, text: str, dx: float, dy: float, dark: bool = False):
        px, py = self.x(i), self.y(p)
        tw = 28 + text_w(text, 24)
        bx = min(max(px + dx - tw / 2, 8), self.w - self.r - tw - 6)
        by = min(max(py + dy - 20, 52), self.h - 46)
        cx, cy = bx + tw / 2, by + 20
        fill, txt = ("#ffffff", INK) if dark else (BLUE, "#fff")
        self.over.append(
            f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="{BLUE if not dark else "#e8f6ff"}" stroke-width="2"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#fff" stroke="{BLUE}" stroke-width="2.5"/>'
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{tw:.1f}" height="40" rx="7" fill="{fill}" stroke="#bfe8ff" stroke-width="1.5"/>'
            f'<text x="{cx:.1f}" y="{by + 27:.1f}" text-anchor="middle" class="co" fill="{txt}">{esc(text)}</text>')

    def svg(self, title: str = "") -> str:
        t = f'<text x="22" y="34" class="ct">{esc(title)}</text>' if title else ""
        return (f'<svg viewBox="0 0 {self.w} {self.h}" width="100%" xmlns="http://www.w3.org/2000/svg">{t}'
                + "".join(self.parts) + "".join(self.over) + "</svg>")


def rsi_svg(df: pd.DataFrame, w: int, h: int, bars: int, r_pad: int, value: float, label: str | None,
            mark_low: bool = False) -> str:
    r = ta.rsi(df["close"]).tail(bars)
    n = len(r)
    l, t, b = 16, 14, 14

    def x(i):
        return l + (i + 0.5) * (w - l - r_pad) / n

    def y(v):
        return t + (100 - v) / 100 * (h - t - b)

    out = [f'<rect x="{l}" y="{y(70):.1f}" width="{w - l - r_pad}" height="{y(30) - y(70):.1f}" fill="{BLUE}" fill-opacity="0.08"/>']
    for lv in (70, 30):
        out.append(f'<line x1="{l}" x2="{w - r_pad}" y1="{y(lv):.1f}" y2="{y(lv):.1f}" stroke="#ffffff40" stroke-dasharray="3 4"/>')
    for lv in (80, 60, 40, 20):
        out.append(f'<text x="{w - r_pad + 12}" y="{y(lv) + 5:.1f}" class="ax">{lv}.00</text>')
    out.append(f'<line x1="{w - r_pad + 4}" x2="{w - r_pad + 4}" y1="{t}" y2="{h - b}" stroke="#ffffff30"/>')
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(r.values) if np.isfinite(v))
    out.append(f'<polyline points="{pts}" fill="none" stroke="#2f6bff" stroke-width="2"/>')
    if label:
        i = n - 1
        if mark_low:
            i = int(np.nanargmin(r.values[-30:])) + n - 30
        px, py = x(i), y(r.values[i])
        tw = 28 + text_w(label, 24)
        bx = min(px - tw + 30, w - r_pad - tw - 4)
        out.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{bx + tw / 2:.1f}" y2="{t + 34}" stroke="{BLUE}" stroke-width="2"/>'
                   f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#fff" stroke="{BLUE}" stroke-width="2.5"/>'
                   f'<rect x="{bx:.1f}" y="{t - 4}" width="{tw}" height="38" rx="7" fill="#fff"/>'
                   f'<text x="{bx + tw / 2:.1f}" y="{t + 22}" text-anchor="middle" class="co" fill="{INK}">{esc(label)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg">{"".join(out)}</svg>'


def _nice_step(raw: float) -> float:
    e = 10 ** np.floor(np.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * e:
            return m * e
    return 10 * e


# ---------------------------------------------------------------------------
# 슬라이드
# ---------------------------------------------------------------------------
def _ind(df: pd.DataFrame, a: ta.Analysis):
    c = df["close"]
    mid = c.rolling(20).mean()
    sd = c.rolling(20).std(ddof=0)
    return {"maF": c.rolling(a.ma["fast_len"]).mean(), "maS": c.rolling(a.ma["slow_len"]).mean(),
            "bbU": mid + 2 * sd, "bbL": mid - 2 * sd}


def _base_chart(df, a, w, h, bars=150, bb=False, extra=None, zone=None) -> Chart:
    ind = _ind(df, a)
    ch = Chart(df, w, h, bars, extra_prices=extra)
    ch.grid()
    if zone:
        ch.zone(zone["low"], zone["high"])
    if bb:
        ch.band(ind["bbU"], ind["bbL"], "#4fb3ff")
    ch.candles()
    ch.line(ind["maF"], "#f4d03f", 1.8)
    ch.line(ind["maS"], "#ff4b3a", 3.2)
    return ch


def _key_points(ch: Chart, a: ta.Analysis):
    d = ch.d
    hi_i = int(np.argmax(d["high"].values))
    lo_i = int(np.argmax(-d["low"].values))
    return hi_i, float(d["high"].iloc[hi_i]), lo_i, float(d["low"].iloc[lo_i])


def header(page: int, total: int, title: str, sub: str, chip_row: str = "") -> str:
    fs = min(84, int(960 / max(text_w(title, 1) * 1.02, 1)))
    return (f'<div class="top"><span class="badge">{page}/{total}</span><span class="logo">{icon("brain", 44, "#ff6a2b")}'
            f'<i>AI 차트 분석</i></span></div><h1 style="font-size:{fs}px">{esc(title)}</h1><h2>{esc(sub)}</h2>{chip_row}')


def footer(note: str = "예시 화면이며 투자 권유가 아닙니다") -> str:
    return f'<div class="foot">{esc(note)}</div>'


def slide_cover(df, a, total):
    ch = _base_chart(df, a, 1000, 590)
    hi_i, hi_p, lo_i, lo_p = _key_points(ch, a)
    ch.price_tag(a.price)
    ch.callout(hi_i, hi_p, f"고점 {ta.fmt(hi_p)}", 120, -10)
    if a.support_break:
        bi = max(0, ch.n - 1 - a.support_break["bars_ago"])
        ch.callout(bi, a.support_break["level"], "지지 이탈", -130, 20)
    if lo_i < ch.n - 1:
        ch.callout(lo_i, lo_p, f"저점 {ta.fmt(lo_p)} 후 반등", -170, 40)
    chips = "".join(f'<span class="chip">{t}</span>' for t in ("볼린저 밴드", "매물대", "RSI", "이동평균선"))
    return (header(1, total, f"{a.symbol} {a.interval} 차트를", "AI가 분석했습니다", f'<div class="rule"></div><div class="chips">{chips}</div>')
            + f'<div class="dark">{ch.svg(f"{a.symbol} · {a.interval} · {a.source}")}</div>'
            + flow([("eye", "스캔"), ("brain", "분석"), ("check", "판단")]) + footer())


def slide_chart(df, a, total):
    res = a.vp.get("resistance")
    ch = _base_chart(df, a, 1000, 470, bb=True, extra=[res["high"]] if res else None, zone=res)
    if res:
        zi = int(ch.n * 0.35)
        ch.callout(zi, (res["low"] + res["high"]) / 2, f"매물대 {ta.fmt(res['low'])}~{ta.fmt(res['high'])}", 0, 90, dark=True)
    ch.callout(ch.n - 1, a.price, f"현재가 {ta.fmt(a.price)}", -200, 40, dark=True)
    ind = _ind(df, a)
    bi = int(ch.n * 0.12)
    ch.callout(bi, float(ind["bbU"].reindex(ch.d.index).iloc[bi]), "볼린저 밴드", 70, -60, dark=True)
    mi = int(ch.n * 0.8)
    ch.callout(mi, float(ind["maS"].reindex(ch.d.index).iloc[mi]), "이동평균선", 40, -70, dark=True)
    rs = rsi_svg(df, 1000, 190, 150, 90, a.rsi["value"], f"RSI {a.rsi['value']:.2f}")
    return (header(2, total, "질문하면", "차트를 해석합니다")
            + f'<div class="dark">{ch.svg(f"{a.symbol} · {a.interval}")}<div class="sep"></div>{rs}</div>'
            + flow([("target", "스캔"), ("book", "읽기"), ("brain", "이해")]) + footer())


def slide_analysis(df, a, total):
    ch = _base_chart(df, a, 560, 560, bars=110)
    ch.price_tag(a.price)
    rs = rsi_svg(df, 560, 150, 110, 90, a.rsi["value"], None)
    res = a.vp.get("resistance")
    dcol = {"상승": ("#e8fff5", "#12a36b", "check"), "하락": ("#fff0f1", "#ef3b4f", "search"),
            "횡보": ("#f1f5fa", "#5b6b7f", "target")}[a.direction]
    rows = [
        ("볼린저 밴드", a.bb["state"]),
        ("매물대", f"{ta.fmt(res['low'])}~{ta.fmt(res['high'])}" if res else "위쪽 저항 없음"),
        ("RSI (14)", f"{a.rsi['value']:.2f} {a.rsi['state']}"),
        ("이동평균선", f"{ta.fmt(a.ma['slow'])} {'위' if a.price > a.ma['slow'] else '아래'}"),
        ("현재가", ta.fmt(a.price)),
    ]
    vcol = {"매수 검토": "#12a36b", "비중 축소": "#ef3b4f"}.get(a.verdict, BLUE)
    table = "".join(f'<div class="row"><span>{esc(k)}</span><b>{esc(v)}</b></div>' for k, v in rows)
    panel = (f'<div class="panel"><div class="ph">{icon("brain", 40, "#ff6a2b")}<b>AI 분석</b></div>'
             f'<div class="dir" style="background:{dcol[0]}"><span>전체 방향</span><em style="background:{dcol[1]}">{a.direction}</em></div>'
             f'{table}<div class="row"><span>판단</span><b style="color:{vcol};font-size:30px">{esc(a.verdict)}</b></div>'
             f'<div class="why"><b>왜 {esc(a.verdict)}인가?</b><p>{esc(a.why)}</p></div></div>')
    return (header(3, total, "이유를 설명합니다", "신호만 던지지 않습니다")
            + f'<div class="split"><div class="dark">{ch.svg(f"{a.symbol} · {a.interval}")}<div class="sep"></div>{rs}</div>{panel}</div>'
            + flow([("search", "분석"), ("brain", "추론"), ("check", "판단")]) + footer())


def slide_risk(df, a, total):
    p = a.plan
    ch = Chart(df, 540, 700, 70, pad=(10, 10, 20, 20), extra_prices=[p["stop"], p["target"]])
    ch.candles()
    # 라벨이 겹치지 않게 위에서부터 36px 이상 띄웁니다
    order = sorted([("t", p["target"]), ("e", p["entry"]), ("s", p["stop"])], key=lambda kv: -kv[1])
    ys, last = {}, -1e9
    for k, v in order:
        ys[k] = max(ch.y(v) - 8, last + 36)
        last = ys[k]
    ch.hline(p["target"], "#18b26b", f"익절가 {ta.fmt(p['target'])}", label_y=ys["t"])
    ch.hline(p["entry"], BLUE, f"진입가 {ta.fmt(p['entry'])}", label_y=ys["e"])
    ch.hline(p["stop"], DN, f"손절가 {ta.fmt(p['stop'])}", label_y=ys["s"])
    crypto = ta.is_crypto(a.symbol)
    unit = ta._base(a.symbol) if crypto else "주"
    auto = p.get("auto", {})
    tagged = lambda k, v: f"{v} (자동)" if auto.get(k) else v
    rows = [("target", "진입가", tagged("entry", ta.fmt(p["entry"])), BLUE),
            ("shield", "손절가", tagged("stop", ta.fmt(p["stop"])), DN),
            ("target", "익절가", tagged("target", ta.fmt(p["target"])), "#18b26b"),
            ("calc", f"포지션 크기<small>약 {ta.fmt(p['notional'])}어치</small>", f"{p['size']:.4g} {unit}", BLUE)]
    if not crypto:
        note = f"손절 시 손실 {ta.fmt(p['whole_risk'])}" if p["whole"] else "이 리스크로는 1주도 살 수 없어요"
        rows.append(("calc", f"실제 주문 (정수)<small>{note}</small>", f"{p['whole']} 주", BLUE))
    rows += [("shield", f"거래당 리스크<small>(계좌 {ta.fmt(p['account'])})</small>", ta.fmt(p["risk_amount"]), "#8a4dff"),
             ("calc", "리스크 비율", f"{p['risk_pct']:.2f}%", "#ff8a1f")]
    table = "".join(f'<div class="row">{icon(ic, 34, col)}<span>{k}</span><b style="color:{col}">{esc(v)}</b></div>'
                    for ic, k, v, col in rows)
    custom = not all(auto.values()) or p["account"] != 10_000 or p["risk_pct"] != 1.0
    rr_txt = f"{p['rr']:.0f}" if abs(p["rr"] - round(p["rr"])) < 0.05 else f"{p['rr']:.2f}"
    panel = (f'<div class="panel"><div class="ph">{icon("calc", 40)}<b>{"리스크 계산" if custom else "리스크 계산 예시"}</b></div>{table}'
             f'<div class="rr"><span>손익비</span><b>1 : {rr_txt}</b></div></div>')
    return (header(4, total, "손익비를 계산합니다", "매매의 이유를 만들어요")
            + f'<div class="split"><div class="light">{ch.svg()}</div>{panel}</div>'
            + flow([("calc", "계산"), ("shield", "보호"), ("rocket", "실행")]) + footer("계산 예시이며 투자 권유가 아닙니다"))


def slide_alerts(df, a, total):
    cards = []
    order = ["이동평균선", "매물대 하단", "매물대 상단", "기간 저점"]
    picked = sorted(a.alerts, key=lambda x: next((i for i, o in enumerate(order) if x["label"].startswith(o)), 9))[:4]
    for x in picked:
        verb = "이탈 시" if x["kind"] == "down" else "돌파 시"
        cards.append(f'<div class="al">{icon("bell", 56)}<div><b>{ta.fmt(x["price"])} {verb}</b><span>{esc(x["label"])}</span></div>'
                     f'<i>● 활성</i></div>')
    first = next((x for x in picked if x["kind"] != "down"), picked[0])
    return (header(5, total, "말 한마디로 알림 설정", "감시는 24시간 자동으로")
            + f'<div class="sym">{esc(a.symbol)} · TradingView</div>'
            + '<div class="bubble me">매물대랑 이평선에 알림 걸어줘</div>'
            + f'<div class="bubble ai">{icon("brain", 34, "#ff6a2b")}가격 알림 {len(cards)}개를 설정했어요</div>'
            + f'<div class="alerts">{"".join(cards)}</div>'
            + f'<div class="push">{icon("bell", 48, INK)}<div><b>TradingView 알림</b><span>{esc(a.symbol)} {ta.fmt(first["price"])} 돌파</span></div><i>now</i></div>'
            + '<div class="slogan">알림은 AI가, 감시는 트레이딩뷰가</div>'
            + flow([("brain", "요청"), ("bell", "알림 설정"), ("check", "푸시 알림")]) + footer("가격 조건 알림 기준 · 예시 화면"))


def slide_summary(df, a, total):
    ind = _ind(df, a)
    res = a.vp.get("resistance")

    def mini(bb=False, zone=False, ma=False):
        ch = Chart(df, 600, 250, 120, pad=(8, 80, 14, 14))
        ch.grid()
        if bb:
            ch.line(ind["bbU"], "#4fb3ff", 2)
            ch.line(ind["bbL"], "#4fb3ff", 2)
        if zone and res:
            ch.zone(res["low"], res["high"])
        ch.candles()
        if ma:
            ch.line(ind["maF"], "#f4d03f", 2.2)
            ch.line(ind["maS"], "#ff4b3a", 3.4)
        return ch.svg()

    rsi_box = rsi_svg(df, 600, 250, 120, 80, a.rsi["value"], None)
    cards = [
        ("볼린저 밴드", mini(bb=True), a.bb["state"]),
        ("매물대", mini(zone=True), f"{ta.fmt(res['low'])}~{ta.fmt(res['high'])} 저항" if res else "뚜렷한 저항 없음"),
        ("RSI", f'<div class="rv">{a.rsi["value"]:.2f}</div>{rsi_box}', a.rsi["state"]),
        ("이동평균선", mini(ma=True), f"{ta.fmt(a.ma['fast'])} · {ta.fmt(a.ma['slow'])} {a.ma['state'].replace('두 선 모두 ', '')}"),
    ]
    html = "".join(f'<div class="mc"><div class="mh">{icon("search", 34)}<b>{esc(t)}</b></div><div class="dark sm">{svg}</div>'
                   f'<div class="cap">{esc(cap)}</div></div>' for t, svg, cap in cards)
    return (header(6, total, "나만의 애널리스트가 됩니다", "차트를 뜯어보세요")
            + f'<div class="grid4">{html}<div class="hub">{icon("brain", 64, "#ff6a2b")}<b>AI 애널리스트</b>'
              f'<span>판단: {esc(a.verdict)}</span></div></div>'
            + flow([("brain", "학습"), ("search", "분석"), ("rocket", "성장")]) + footer())


CSS = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#cfd8e3;font-family:{FONT};color:{INK};display:flex;flex-direction:column;align-items:center;gap:40px;padding:40px 0}}
.slide{{width:1080px;height:1350px;background:linear-gradient(180deg,#f4f8fc,#e9f1fa);border-radius:8px;padding:48px 40px 30px;position:relative;
  display:flex;flex-direction:column;overflow:hidden;box-shadow:0 10px 40px #0002}}
.top{{display:flex;justify-content:space-between;align-items:center}}
.badge{{background:{BLUE};color:#fff;font-weight:800;font-size:30px;padding:6px 18px;border-radius:12px}}
.logo{{display:flex;align-items:center;gap:10px;background:#fff;border-radius:22px;padding:14px 22px;box-shadow:0 6px 20px #0001}}
.logo i{{font-style:normal;font-weight:800;font-size:26px}}
h1{{font-size:84px;font-weight:900;letter-spacing:-3px;margin-top:22px;line-height:1.1}}
h2{{font-size:80px;font-weight:900;letter-spacing:-3px;color:{BLUE};line-height:1.15;margin-bottom:26px}}
.rule{{width:160px;height:5px;background:{BLUE};margin:0 0 24px}}
.chips{{display:flex;gap:18px;margin-bottom:28px}}
.chip{{border:3px solid {BLUE};color:{BLUE};font-weight:800;font-size:32px;padding:8px 36px;border-radius:20px;background:#fff}}
.dark{{background:#0b0e13;border-radius:22px;padding:4px 0}}
.light{{background:transparent}}
.sep{{height:1px;background:#ffffff26;margin:0 0 4px}}
svg text{{font-family:{FONT}}}
.ax{{fill:#e6ebf2;font-size:18px}} .ct{{fill:#fff;font-size:26px;font-weight:800}}
.co{{font-size:24px;font-weight:800}} .tag{{fill:#fff;font-size:20px;font-weight:800}} .hl{{font-size:24px;font-weight:800}}
.flow{{margin-top:auto;background:#fff;border-radius:22px;box-shadow:0 8px 30px #0001;display:flex;justify-content:space-around;align-items:center;padding:22px 30px}}
.step{{display:flex;flex-direction:column;align-items:center;gap:6px}} .step b{{font-size:34px;font-weight:900}}
.arrow{{color:{BLUE};font-size:44px;font-weight:300}}
.foot{{text-align:center;color:#6b7684;font-size:20px;margin-top:16px}}
.split{{display:flex;gap:22px;align-items:stretch}} .split>.dark,.split>.light{{flex:0 0 560px}}
.panel{{flex:1;background:#fff;border-radius:22px;padding:22px 20px;box-shadow:0 8px 30px #0001;display:flex;flex-direction:column;gap:4px}}
.ph{{display:flex;align-items:center;gap:10px;margin-bottom:10px}} .ph b{{font-size:34px;font-weight:900}}
.dir{{display:flex;justify-content:space-between;align-items:center;border-radius:12px;padding:12px 16px;margin-bottom:6px}}
.dir span{{font-size:24px;font-weight:800}} .dir em{{font-style:normal;color:#fff;font-weight:800;font-size:22px;padding:4px 14px;border-radius:8px}}
.row{{display:flex;align-items:center;gap:10px;border-bottom:1px solid #edf1f5;padding:12px 4px}}
.row span{{font-size:22px;font-weight:800;flex:1}} .row span small{{display:block;font-size:16px;font-weight:500;color:#6b7684}}
.row b{{font-size:24px;font-weight:700}}
.why{{background:#e8f5fd;border:1px solid #bfe3f8;border-radius:14px;padding:16px;margin-top:12px}}
.why b{{color:{BLUE};font-size:26px}} .why p{{font-size:22px;margin-top:6px;line-height:1.45}}
.rr{{display:flex;justify-content:space-between;background:#dff1fd;border-radius:14px;padding:22px 20px;margin-top:auto}}
.rr span{{font-size:28px;font-weight:900}} .rr b{{color:{BLUE};font-size:36px;font-weight:900}}
.sym{{color:{BLUE};font-weight:800;font-size:28px;margin:-14px 0 14px}}
.bubble{{font-size:30px;font-weight:800;border-radius:22px;padding:16px 28px;display:flex;gap:12px;align-items:center;width:fit-content}}
.bubble.me{{background:#e3e8ee;align-self:flex-end}} .bubble.ai{{background:#fff;margin:16px 0 18px;box-shadow:0 6px 20px #0001}}
.alerts{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.al{{background:#fff;border-radius:18px;padding:22px;display:flex;gap:16px;align-items:center;position:relative;box-shadow:0 6px 20px #0001}}
.al b{{display:block;font-size:34px;font-weight:900}} .al span{{color:#6b7684;font-size:22px}}
.al i{{position:absolute;right:18px;top:12px;color:#18b26b;font-style:normal;font-weight:800;font-size:20px}}
.push{{background:#eef6fd;border-radius:20px;padding:18px 24px;display:flex;gap:18px;align-items:center;margin-top:20px;position:relative;box-shadow:0 6px 20px #0001}}
.push b{{display:block;font-size:30px}} .push span{{font-size:28px}} .push i{{position:absolute;right:24px;top:16px;color:#6b7684;font-style:normal;font-size:22px}}
.slogan{{text-align:center;color:{BLUE};font-weight:900;font-size:40px;margin:22px 0 8px}}
.grid4{{display:grid;grid-template-columns:1fr 1fr;gap:20px;position:relative}}
.mc{{background:#fff;border-radius:22px;padding:16px;box-shadow:0 6px 20px #0001}}
.mh{{display:flex;gap:10px;align-items:center;margin-bottom:10px}} .mc:nth-child(even) .mh{{justify-content:flex-end}} .mh b{{font-size:32px;font-weight:900}}
.dark.sm{{border-radius:14px;position:relative}} .rv{{position:absolute;left:16px;top:8px;color:{BLUE};font-size:36px;font-weight:900}}
.cap{{text-align:center;color:{BLUE};font-weight:800;font-size:26px;margin-top:10px}}
.hub{{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:190px;height:190px;border-radius:50%;background:#fff;
  box-shadow:0 0 0 14px #ffffffa0,0 10px 40px #0002;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px}}
.hub b{{font-size:22px;font-weight:900}} .hub span{{color:{BLUE};font-size:20px;font-weight:800}}
@media print{{body{{background:#fff;padding:0;gap:0}} .slide{{box-shadow:none;page-break-after:always}}}}
"""


def render(df: pd.DataFrame, a: ta.Analysis) -> str:
    fns = [slide_cover, slide_chart, slide_analysis, slide_risk, slide_alerts, slide_summary]
    total = len(fns)
    slides = "".join(f'<section class="slide">{fn(df, a, total)}</section>' for fn in fns)
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{esc(a.symbol)} {esc(a.interval)} 분석</title>'
            f'<style>{CSS}</style></head><body>{slides}</body></html>')


def save(df: pd.DataFrame, a: ta.Analysis, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render(df, a), encoding="utf-8")
    return p
