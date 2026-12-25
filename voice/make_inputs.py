"""從影片資料夾的字幕稿做出合成用的句子清單。

  uv run python voice/make_inputs.py <影片資料夾> [--codes a6,z1] [--redo 7] [--out 句子.csv]

--codes 只做列出的句子；--redo 是四版都不滿意、要換亂數重做的句子。兩個可以一起用，清單是兩者合起來；都沒給就是整份。
每句重做過幾次記在 <影片>/重做次數.json，每次用的亂數都不同。

影片資料夾可放 改寫.csv（原字,寫成），給念法不穩的寫法，例如 2 筆 → 兩筆。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from common import read_script, rewrite, split_clauses, write_csv  # noqa: E402


def layout(text):
    """每個分段裡有幾個標點斷點。改寫前後要一樣，配音的停頓才對得上字幕。"""
    return [len(re.findall("[，。！？；]+", clause)) for clause in split_clauses(text)]


def main():
    ap = argparse.ArgumentParser(description="字幕稿 -> 句子.csv")
    ap.add_argument("video", type=Path)
    ap.add_argument("--codes", help="只做這些代號，逗號分隔")
    ap.add_argument("--redo", default="", help="四版都不滿意、要換亂數重做的代號，逗號分隔")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    lines = read_script(args.video)
    redo = [c.strip() for c in args.redo.split(",") if c.strip()]
    want = [c.strip() for c in (args.codes or "").split(",") if c.strip()] + redo or list(lines)
    unknown = set(want) - set(lines)
    if unknown:
        raise SystemExit(f"字幕稿裡沒有這些代號：{sorted(unknown)}")
    moved = [c for c in want if layout(lines[c]) != layout(rewrite(args.video, lines[c]))]
    if moved:
        raise SystemExit(f"改寫.csv 改變了這幾句的分段：{moved}。改寫不要動到標點，太短的句子直接改字幕稿")
    counter = args.video / "重做次數.json"
    times = json.loads(counter.read_text(encoding="utf-8")) if counter.exists() else {}
    for c in set(redo):
        times[c] = times.get(c, 0) + 1
    rows = [[c, rewrite(args.video, lines[c]), times.get(c, "")] for c in lines if c in want]
    out = args.out or args.video / "句子.csv"
    write_csv(out, ["代號", "句子", "重做"], rows)
    if redo:
        counter.write_text(json.dumps(times, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out, len(rows), "句")


if __name__ == "__main__":
    main()
