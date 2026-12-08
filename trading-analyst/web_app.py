"""
브라우저에서 쓰는 차트 분석 웹 화면 (추가 설치 없이 파이썬 기본 기능만 사용)

    python web_app.py          → http://127.0.0.1:8877 이 열립니다
"""
from __future__ import annotations

import html
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlparse

import ta_core as ta
import visual

HOST = "127.0.0.1"
# 8765는 회계장부·급여관리 프로그램이 쓰므로 차트 분석은 8877을 씁니다 (환경변수 CHART_PORT로 변경 가능)
PORT = int(__import__("os").environ.get("CHART_PORT", "8877"))
import hashlib
from pathlib import Path

# 코드가 바뀌면 값이 달라집니다. 예전 버전 서버가 켜져 있으면 새 버전으로 바꿔 켜는 데 씁니다
VERSION = hashlib.sha1(b"".join((Path(__file__).parent / f).read_bytes()
                                for f in ("web_app.py", "visual.py", "ta_core.py"))).hexdigest()[:12]
SERVER = None
INTERVALS = ["15m", "1h", "4h", "1d", "1w"]
QUICK = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "KRW-BTC", "NVDA", "TSLA", "AAPL", "005930.KS"]


def form(symbol: str = "BTCUSDT", interval: str = "4h", compact: bool = False) -> str:
    opts = "".join(f'<option value="{i}"{" selected" if i == interval else ""}>{i}</option>' for i in INTERVALS)
    quick = "" if compact else '<div class="quick">' + "".join(
        f'<a href="/report?symbol={quote(q)}&interval={interval}">{q}</a>' for q in QUICK) + "</div>"
    return (f'<form action="/report" class="f{" c" if compact else ""}">'
            f'<input name="symbol" value="{html.escape(symbol)}" placeholder="BTCUSDT, NVDA, KRW-BTC…" required>'
            f'<select name="interval">{opts}</select><button>분석하기</button></form>{quick}')


RISK_KEYS = ("account", "risk", "rr")  # 쿠키에 기억해 두는 값


def num(v) -> float | None:
    """'10,000' 같은 입력을 숫자로. 비어 있으면 None"""
    if v is None:
        return None
    v = str(v).replace(",", "").replace("%", "").strip()
    if not v:
        return None
    x = float(v)
    if not x > 0:
        raise ValueError(f"0보다 큰 숫자를 넣어 주세요: {v}")
    return x


def risk_form(symbol: str, interval: str, p: dict, rr: float) -> str:
    """분석 화면 위쪽: 종목 + 리스크 입력 칸 (한 폼)"""
    opts = "".join(f'<option value="{i}"{" selected" if i == interval else ""}>{i}</option>' for i in INTERVALS)
    auto = p.get("auto", {})

    def field(name, label, value, ph="", w=110, suffix=""):
        v = "" if value is None else (f"{value:g}" if isinstance(value, float) else str(value))
        return (f'<label>{label}<input name="{name}" value="{html.escape(v)}" placeholder="{html.escape(ph)}" '
                f'inputmode="decimal" style="width:{w}px">{suffix}</label>')

    return (f'<form action="/report" class="rf" id="rf" data-symbol="{html.escape(symbol)}">'
            f'<div class="r1"><input name="symbol" value="{html.escape(symbol)}" class="symin" required>'
            f'<select name="interval">{opts}</select><button>분석하기</button></div>'
            f'<div class="r2"><b>💰 리스크</b>'
            + field("account", "계좌", p["account"], "10000", 100)
            + field("risk", "리스크", p["risk_pct"], "1", 60, "%")
            + field("entry", "진입가", None if auto.get("entry") else p["entry"], f"자동 {ta.fmt(p['entry'])}", 105)
            + field("stop", "손절가", None if auto.get("stop") else p["stop"], f"자동 {ta.fmt(p['stop'])}", 105)
            + field("target", "익절가", None if auto.get("target") else p["target"], f"자동 {ta.fmt(p['target'])}", 105)
            + field("rr", "손익비 1:", rr, "2", 50)
            + '<button>다시 계산</button><a href="#" onclick="return clr()">자동으로</a></div></form>'
            '<script>const rf=document.getElementById("rf");'
            'rf.addEventListener("submit",()=>{if(rf.symbol.value.trim().toUpperCase()!==rf.dataset.symbol.toUpperCase())'
            '["entry","stop","target"].forEach(n=>rf[n].value="")});'
            'function clr(){["entry","stop","target"].forEach(n=>rf[n].value="");rf.submit();return false}</script>')


STYLE = """
*{box-sizing:border-box}
body{margin:0;font-family:'Pretendard','Malgun Gothic','Apple SD Gothic Neo',sans-serif;background:#e9f1fa;color:#111418}
.f{display:flex;gap:10px}
.f input{flex:1;font-size:22px;padding:14px 18px;border:2px solid #cfe3f3;border-radius:14px;outline:none}
.f input:focus{border-color:#14a3ee}
.f select,.f button{font-size:20px;padding:0 18px;border-radius:14px;border:2px solid #cfe3f3;background:#fff}
.f button{background:#14a3ee;color:#fff;border:0;font-weight:800;cursor:pointer}
.f.c input{font-size:16px;padding:8px 12px}.f.c select,.f.c button{font-size:15px;padding:0 12px}
.quick{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.quick a{background:#fff;border:2px solid #14a3ee;color:#14a3ee;text-decoration:none;font-weight:800;padding:6px 14px;border-radius:12px}
.home{max-width:760px;margin:80px auto;background:#fff;border-radius:24px;padding:40px;box-shadow:0 10px 40px #0001}
.home h1{font-size:44px;margin:0 0 6px}.home h2{color:#14a3ee;font-size:30px;margin:0 0 28px}
.home p{color:#6b7684}
.bar{position:fixed;left:0;right:0;top:0;z-index:9;background:#ffffffee;backdrop-filter:blur(6px);display:flex;gap:16px;align-items:center;
  padding:10px 20px;box-shadow:0 2px 12px #0001}
.bar a{color:#14a3ee;font-weight:800;text-decoration:none;white-space:nowrap}
.bar form{flex:1;max-width:560px}
.bar:has(.rf){align-items:flex-start;padding:12px 20px}
.rf{flex:1;display:flex;flex-direction:column;gap:8px;max-width:none!important}
.rf .r1,.rf .r2{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.rf input,.rf select{font-size:15px;padding:6px 10px;border:2px solid #cfe3f3;border-radius:10px;background:#fff}
.rf .symin{width:200px}.rf button{font-size:15px;padding:7px 14px;border-radius:10px;border:0;background:#14a3ee;color:#fff;font-weight:800;cursor:pointer}
.rf label{display:flex;align-items:center;gap:4px;font-size:14px;color:#4a5563;font-weight:700}
.rf .r2 b{font-size:15px;margin-right:4px}.rf .r2 a{font-size:14px}
@media print{.bar{display:none!important}}
.err{max-width:760px;margin:60px auto;background:#fff;border-radius:20px;padding:30px;border:2px solid #ef4f5f}
.err pre{white-space:pre-wrap;color:#6b7684;font-size:13px}
.wait{position:fixed;inset:0;background:#e9f1facc;display:none;align-items:center;justify-content:center;font-size:28px;font-weight:800;color:#14a3ee}
"""
WAIT = ('<div class="wait" id="w">분석 중…</div><script>document.querySelectorAll("form,.quick a").forEach(e=>'
        'e.addEventListener(e.tagName=="FORM"?"submit":"click",()=>document.getElementById("w").style.display="flex"))</script>')


def page(body: str, title: str = "AI 차트 분석") -> str:
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{STYLE}</style></head><body>{body}{WAIT}</body></html>')


def home() -> str:
    return page('<div class="home"><h1>AI 차트 분석</h1><h2>종목을 넣으면 카드뉴스로 분석해요</h2>'
                + form() + '<p>코인: BTCUSDT · ETHUSDT (바이낸스), KRW-BTC (업비트) / 주식: NVDA · AAPL · 005930.KS (야후)</p>'
                '<p>💰 분석 결과 화면 맨 위에서 계좌 금액·리스크 %·진입가·손절가를 입력할 수 있어요.</p>'
                '<p>예시 화면이며 투자 권유가 아닙니다.</p></div>')


def analyze(symbol: str, interval: str):
    df, src = ta.fetch(symbol, interval)
    return df, ta.analyze(df, symbol.upper(), ta.normalize_interval(interval), src)


class Handler(BaseHTTPRequestHandler):
    def send(self, body: str, ctype="text/html; charset=utf-8", status=200, headers=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers.items() if isinstance(headers, dict) else headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        symbol = q.get("symbol", "BTCUSDT").strip() or "BTCUSDT"
        interval = q.get("interval", "4h")
        try:
            if u.path == "/__version":
                return self.send(VERSION, "text/plain")
            if u.path == "/__shutdown":
                self.send("bye", "text/plain")
                threading.Thread(target=SERVER.shutdown, daemon=True).start()
                return
            if u.path == "/":
                return self.send(home())
            if u.path == "/report":
                # 계좌·리스크·손익비는 입력값 → 없으면 지난번 값(쿠키) → 없으면 기본값
                ck = SimpleCookie(self.headers.get("Cookie", ""))
                saved = {k: ck[k].value for k in RISK_KEYS if k in ck}
                pick = lambda k: q[k] if k in q else saved.get(k)
                account = num(pick("account")) or 10_000
                risk = num(pick("risk")) or 1.0
                rr = num(pick("rr")) or 2.0
                if risk > 100:
                    raise ValueError("리스크 비율은 100% 이하로 넣어 주세요")
                df, a = analyze(symbol, interval)
                a.plan = ta.make_plan(df, a.price, a.vp.get("resistance"), account, risk,
                                      num(q.get("entry")), num(q.get("stop")), num(q.get("target")), rr)
                rep = visual.render(df, a)
                bar = (f'<style>{STYLE} body{{padding-top:120px!important}}</style><div class="bar"><a href="/">← 처음</a>'
                       f'{risk_form(symbol, a.interval, a.plan, rr)}'
                       f'<a href="/pine?symbol={quote(symbol)}&interval={a.interval}">🔔 알림 스크립트 받기</a>'
                       f'<a href="#" onclick="print();return false">PDF 저장</a></div>{WAIT}')
                hdrs = [("Set-Cookie", f"{k}={v:g}; Path=/; Max-Age=31536000")
                        for k, v in (("account", account), ("risk", risk), ("rr", rr))]
                return self.send(rep.replace("<body>", "<body>" + bar, 1), headers=hdrs)
            if u.path == "/pine":
                df, a = analyze(symbol, interval)
                name = f"alerts_{a.symbol.replace(':', '_')}_{a.interval}.pine"
                return self.send(ta.pine_script(a), "text/plain; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})
            return self.send(page("<div class='err'>페이지가 없습니다. <a href='/'>처음으로</a></div>"), status=404)
        except ValueError as e:
            self.send(page(f"<div class='err'><h2>입력값을 확인해 주세요</h2><p>{html.escape(str(e))}</p>"
                           "<p><a href='javascript:history.back()'>← 돌아가기</a></p></div>"), status=400)
        except Exception as e:  # 화면에 오류를 보여줍니다
            msg = html.escape(f"{type(e).__name__}: {e}")
            self.send(page(f"<div class='err'><h2>분석하지 못했어요</h2><p>{msg}</p>"
                           f"<p>종목 이름(예: BTCUSDT, NVDA, KRW-BTC)과 인터넷 연결을 확인해 주세요.</p>"
                           f"<p><a href='/'>← 처음으로</a></p><pre>{html.escape(traceback.format_exc())}</pre></div>"), status=500)

    def log_message(self, fmt, *args):
        sys.stdout.write("  " + (fmt % args) + "\n")


def _get(url: str) -> str | None:
    try:
        from urllib.request import urlopen
        with urlopen(url, timeout=2) as r:
            return r.read().decode("utf-8", "ignore")
    except Exception:
        return None


def main():
    global SERVER
    srv, port = None, PORT
    while port < PORT + 30 and srv is None:
        url = f"http://{HOST}:{port}"
        try:
            srv = ThreadingHTTPServer((HOST, port), Handler)
            break
        except OSError as e:
            home_html = _get(url + "/") or ""
            if "AI 차트 분석" not in home_html:
                print(f"  포트 {port} 을(를) 다른 프로그램이 쓰고 있어서 다음 포트를 시도해요 ({e.__class__.__name__})")
            else:
                ver = _get(url + "/__version")
                if ver == VERSION:  # 같은 버전이 이미 켜져 있으면 브라우저만 엽니다
                    print(f"  이미 실행 중이에요 → {url}  (브라우저로 열어요)")
                    if "--no-browser" not in sys.argv:
                        webbrowser.open(url)
                    return 0
                if ver is not None:  # 예전 버전이 켜져 있으면 끄고 그 자리에 새로 켭니다
                    print("  예전 버전이 켜져 있어서 끄고 새 버전으로 다시 켜요…")
                    _get(url + "/__shutdown")
                    time.sleep(1.5)
                    continue
                print(f"  {url} 에 아주 예전 버전이 켜져 있어요. 그 검은 창을 닫아 주세요. 지금은 다음 포트로 켤게요.")
        port += 1
    if srv is None:
        print("  사용할 수 있는 포트를 찾지 못했어요.")
        return 1
    SERVER = srv
    print(f"\n  AI 차트 분석 웹 화면이 켜졌어요 → {url}\n  끄려면 이 창을 닫거나 Ctrl+C\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
