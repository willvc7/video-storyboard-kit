"""交付前檢查輸出的影片。

  uv run python engine/verify.py <影片資料夾> <影片.mp4> [--voice <配音資料夾>]

檢查：長度和排好的時間一致、音量、每一句配音都在該在的時間、定稿紀錄的文字和現在的字幕稿一致。
有任何一項不過就以非零狀態結束。
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
import audio  # noqa: E402
from common import read_script, rewrite  # noqa: E402
from export import planned  # noqa: E402

SR = audio.SR


def load(path):
    return audio.load(path).astype(np.float64)


def match(track, clip, start):
    """在預期位置前後 0.2 秒找這句：回傳 (相似度, 時間誤差秒)。"""
    pad = int(0.2 * SR)
    a = max(0, int(start * SR) - pad)
    window = track[a: a + len(clip) + 2 * pad]
    n = 1 << int(np.ceil(np.log2(len(window) + len(clip))))
    corr = np.fft.irfft(np.fft.rfft(window, n) * np.conj(np.fft.rfft(clip, n)), n)[: 2 * pad + 1]
    k = int(np.argmax(corr))
    part = window[k: k + len(clip)]
    score = float(corr[k] / (np.linalg.norm(clip[: len(part)]) * np.linalg.norm(part) + 1e-12))
    return score, (a + k) / SR - start


def stale_voice(video, voice):
    """字幕稿改了但配音沒重做的代號（需要 assemble.py 寫的紀錄.json）。"""
    path = voice / "紀錄.json"
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    lines = read_script(video)
    keep = re.compile(r"[、：\s]")     # 頓號和冒號不影響合成
    return [c for c, text in lines.items() if c in record and keep.sub("", record[c]["text"]) != keep.sub("", rewrite(video, text))]


def main():
    ap = argparse.ArgumentParser(description="交付前檢查")
    ap.add_argument("video", type=Path)
    ap.add_argument("mp4", type=Path)
    ap.add_argument("--voice", type=Path)
    args = ap.parse_args()
    folder = args.video.resolve()
    voice = args.voice or folder / "voice"
    _, _, _, placed, total = planned(folder)
    failed = []

    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(args.mp4)],
                                  capture_output=True, text=True, check=True).stdout)
    print(f"長度 {length:.2f} 秒（應為 {total:.2f}）")
    if abs(length - total) > 0.1:
        failed.append("長度")

    report = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(args.mp4), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stderr
    loudness = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", report)[-1])
    print(f"音量 {loudness} LUFS")
    if abs(loudness + 16) > 1:
        failed.append("音量")

    track = load(args.mp4)
    results = [(code, *match(track, load(voice / f"{code}.wav"), t)) for code, t in placed]
    bad = [(c, round(s, 3), round(d, 3)) for c, s, d in results if s < 0.9 or abs(d) > 0.05]
    print(f"配音 {len(results)} 句，最低相似度 {min(s for _, s, _ in results):.3f}，最大時間誤差 {max(abs(d) for *_, d in results):.3f} 秒")
    if bad:
        failed.append(f"配音對不上：{bad}")

    stale = stale_voice(folder, voice)
    if stale is None:
        print("沒有定稿紀錄，略過「字幕改了但配音沒重做」的檢查")
    elif stale:
        failed.append(f"字幕改了但配音沒重做：{stale}")

    if not (folder / "輸出" / "縮圖.jpg").exists():
        print("提醒：還沒有縮圖，上傳前跑 engine/thumbnail.py")

    print("通過" if not failed else "沒通過：" + "；".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
