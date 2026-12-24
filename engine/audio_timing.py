"""量配音：每一句音檔的長度，以及每個逗點句號處的停頓，寫到 <影片資料夾>/配音時間.json。

  uv run python engine/audio_timing.py <影片資料夾> [--voice <配音資料夾>]

配音資料夾預設 <影片>/voice，裡面是 代號.wav。接合時每個逗點處插入的是「完全的零」，所以找連續的零就是停頓。
量完重跑 build.py，畫面稿就改照聲音排時間。
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import SR, load  # noqa: E402
from common import read_script, split_clauses  # noqa: E402
from timeline import TIMING  # noqa: E402

MIN_ZERO_RUN = 400            # 約 0.018 秒；一般語音不會有這麼長的整段零


def zero_runs(x):
    d = np.diff(np.concatenate([[0], (x == 0).astype(np.int8), [0]]))
    return [(int(a), int(b)) for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]) if b - a >= MIN_ZERO_RUN]


def measure(x, text):
    """回傳這一句的時間資料；停頓數和分段數對不起來時回傳 None。"""
    clauses = split_clauses(text)
    runs = [r for r in zero_runs(x) if r[0] > 0 and r[1] < len(x)]   # 頭尾本來就可能有零，只看中間的
    if len(runs) != len(clauses) - 1:
        return None
    bounds = [0] + [(a + b) // 2 for a, b in runs] + [len(x)]        # 取停頓正中間當分界
    voiced = []
    for a, b in zip(bounds, bounds[1:]):                             # 每一段去掉前後靜音，字幕對的是聲音真正開始的時間
        seg = np.abs(x[a:b])
        idx = np.where(seg > seg.max() * 0.04)[0]
        voiced.append([(a + int(idx[0])) / SR, (a + int(idx[-1])) / SR])
    return dict(text=text, clauses=clauses, voiced=voiced, duration=len(x) / SR)


def main():
    ap = argparse.ArgumentParser(description="量配音停頓，寫出配音時間.json")
    ap.add_argument("video", type=Path)
    ap.add_argument("--voice", type=Path)
    args = ap.parse_args()
    voice = args.voice or args.video / "voice"
    result, problems = {}, []
    for code, text in read_script(args.video).items():
        wav = voice / f"{code}.wav"
        if not wav.exists():
            problems.append(f"{code}：沒有音檔")
            continue
        info = measure(load(wav), text)
        if info is None:
            problems.append(f"{code}：停頓數和分段數對不起來，字幕稿改過就要重合成")
            continue
        result[code] = info
    if problems:
        print("\n".join(problems))
        raise SystemExit(f"{len(problems)} 句對不起來，先處理這些")
    (args.video / TIMING).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(v["duration"] for v in result.values())
    print(f"{len(result)} 句，聲音總長 {total / 60:.1f} 分鐘，寫入 {args.video / TIMING}")


if __name__ == "__main__":
    main()
