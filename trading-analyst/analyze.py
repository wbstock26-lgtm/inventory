"""명령줄 사용: python analyze.py BTCUSDT 4h [--csv 파일] [--pine]"""
import argparse
from pathlib import Path

import ta_core as ta

p = argparse.ArgumentParser()
p.add_argument("symbol")
p.add_argument("interval", nargs="?", default="4h")
p.add_argument("--csv")
p.add_argument("--pine", action="store_true", help="알림용 Pine Script 파일도 저장")
args = p.parse_args()

if args.csv:
    df, src = ta.load_csv(args.csv), f"CSV {Path(args.csv).name}"
else:
    df, src = ta.fetch(args.symbol, args.interval)
a = ta.analyze(df, args.symbol.upper(), ta.normalize_interval(args.interval), src)
print(ta.report(a))
if args.pine:
    out = Path(__file__).parent / "output"
    out.mkdir(exist_ok=True)
    f = out / f"alerts_{a.symbol}_{a.interval}.pine"
    f.write_text(ta.pine_script(a), encoding="utf-8")
    print(f"\nPine Script 저장: {f}")
