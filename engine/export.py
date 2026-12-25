"""把 storyboard.html 加上配音輸出成 mp4。

  uv run python engine/export.py <影片資料夾> [--voice <配音資料夾>] [--out <資料夾>] [--name 檔名] [--seconds N] [--srt]

- 畫面：用本機 Edge 開 storyboard.html?final（不顯示頁碼），逐格截圖。只有淡入淡出那 0.35 秒需要逐格，
  其餘時間畫面不動，同一張圖重複使用。
- 聲音：每一句配音依 timeline.py 排好的時間放進去，全片音量統一到 -16 LUFS。
- 字幕已經燒進畫面；.srt 預設不輸出，給別的用途才加 --srt。已存在的影片不覆蓋。
"""
import argparse
import base64
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import timeline  # noqa: E402
from browser import Browser, page as storyboard  # noqa: E402

FPS, FADE = 30, 0.35


def run(cmd, cwd=None):
    return subprocess.run(cmd, check=True, capture_output=True, cwd=cwd)


def read_beats(html):
    browser = Browser()
    try:
        browser.open(html.as_uri())
        return browser.evaluate("BEATS"), browser.evaluate("STARTS")
    finally:
        browser.close()


def planned(video):
    """讀畫面稿和配音時間，確認兩邊一致。回傳 (beats, starts, durs, audio, total)。"""
    timing = timeline.load_timing(video)
    if not timing:
        raise SystemExit("沒有配音時間.json，先跑 audio_timing.py 再跑 build.py")
    beats, starts = read_beats(storyboard(video))
    t_starts, durs, audio, total = timeline.plan(beats, timing)
    if len(starts) != len(t_starts) or any(abs(a - b) >= 0.01 for a, b in zip(starts, t_starts)):
        raise SystemExit("畫面稿的時間和配音時間不一致，請先重跑 build.py")
    return beats, starts, durs, audio, total


def render_frames(html, starts, total, tmp):
    """回傳 [(圖檔, 幾格)]。瀏覽器中途斷線（機器忙、記憶體不足）就重開一個接著拍，已拍的不重來。"""
    browser = None

    def shot(t):
        nonlocal browser
        for _ in range(3):
            try:
                if browser is None:
                    browser = Browser()
                    browser.open(html.as_uri() + "?final")
                browser.evaluate(f"(seek({t:.4f}), 0)")
                return base64.b64decode(browser.call("Page.captureScreenshot", format="png")["data"])
            except Exception as error:
                print(f"  瀏覽器中斷（{type(error).__name__}），重開後接著拍", flush=True)
                if browser is not None:
                    browser.close()
                browser = None
        raise SystemExit("瀏覽器連續三次失敗，先關掉其他吃資源的程式再重跑")

    try:
        frames, static, n_total = [], {}, int(total * FPS)
        for n in range(n_total):
            t = n / FPS
            i = max(k for k, s in enumerate(starts) if t >= s - 1e-9)
            if t - starts[i] >= FADE:                       # 淡入結束，這一段畫面不再變
                if i not in static:
                    path = tmp / f"s{i:04d}.png"
                    path.write_bytes(shot(starts[i] + FADE))
                    static[i] = path
                frames.append(static[i])
            else:
                path = tmp / f"f{n:06d}.png"
                path.write_bytes(shot(t))
                frames.append(path)
            if n % 900 == 0:
                print(f"  畫面 {n}/{n_total} 格", flush=True)
    finally:
        if browser is not None:
            browser.close()
    runs = []
    for p in frames:
        if runs and runs[-1][0] == p:
            runs[-1][1] += 1
        else:
            runs.append([p, 1])
    return runs


def mix_audio(voice, audio, total, out):
    """每句配音延遲到它的開始時間，混成一條。在配音資料夾裡執行，只寫檔名：Windows 命令列有長度上限。
    試輸出太短、還沒輪到任何一句時，做成等長的靜音。"""
    if not audio:
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", str(out)])
        return
    cmd, filt = ["ffmpeg", "-v", "error", "-y"], []
    for n, (code, t) in enumerate(audio):
        cmd += ["-i", f"{code}.wav"]
        filt.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=mono,adelay={round(t * 1000)}[a{n}]")
    mix = "".join(f"[a{n}]" for n in range(len(audio))) + f"amix=inputs={len(audio)}:normalize=0:duration=longest,apad=whole_dur={total:.3f}[m]"
    run(cmd + ["-filter_complex", ";".join(filt) + ";" + mix, "-map", "[m]", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", str(out)], cwd=voice)


def loudness_filter(wav):
    """量過再套，結果比單趟 loudnorm 穩定。沒有聲音時量不到音量，原樣輸出。"""
    target = "I=-16:TP=-1.5:LRA=11"
    first = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stderr
    m = json.loads(re.findall(r"\{[^{}]*\}", first)[-1])
    if not math.isfinite(float(m["input_i"])):
        return "anull"
    return (f"loudnorm={target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
            f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")


def default_name(video):
    project = video / "project.py"
    found = re.search(r'^NAME\s*=\s*["\']([^"\']+)', project.read_text(encoding="utf-8"), re.M) if project.exists() else None
    return found.group(1) if found else video.name


def main():
    ap = argparse.ArgumentParser(description="畫面稿加配音輸出成 mp4")
    ap.add_argument("video", type=Path)
    ap.add_argument("--voice", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--name")
    ap.add_argument("--seconds", type=float, help="只輸出前幾秒（試輸出用）")
    ap.add_argument("--srt", action="store_true")
    args = ap.parse_args()
    if args.seconds is not None and not (math.isfinite(args.seconds) and args.seconds >= 1):
        ap.error("--seconds 至少 1 秒")
    folder = args.video.resolve()
    voice, out, name = args.voice or folder / "voice", args.out or folder / "輸出", args.name or default_name(folder)

    beats, starts, durs, audio, total = planned(folder)
    limit = min(args.seconds or total, total)
    suffix = f"_試{limit:g}秒" if args.seconds else ""
    out.mkdir(parents=True, exist_ok=True)
    video = out / f"{name}{suffix}.mp4"
    if video.exists():
        raise SystemExit(f"{video} 已存在，不覆蓋。換 --name 或先移走")

    tmp = Path(tempfile.mkdtemp(prefix="export_"))
    try:
        print(f"全片 {total:.1f} 秒，輸出 {limit:.1f} 秒")
        runs = render_frames(folder / "storyboard.html", starts, limit, tmp)
        listing = tmp / "frames.txt"
        with listing.open("w", encoding="utf-8") as f:
            for path, count in runs:
                f.write(f"file '{path.as_posix()}'\nduration {count / FPS:.6f}\n")
            f.write(f"file '{runs[-1][0].as_posix()}'\n")
        mixed = tmp / "voice.wav"
        print("混音…", flush=True)
        mix_audio(voice, [a for a in audio if a[1] < limit], limit, mixed)
        print("編碼…", flush=True)
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(mixed),
             "-vf", f"fps={FPS},format=yuv420p", "-af", loudness_filter(mixed) + ",aresample=48000",
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", "-t", f"{limit:.3f}", str(video)])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if args.srt:
        shown = sum(s < limit for s in starts)
        video.with_suffix(".srt").write_text(timeline.srt(beats[:shown], starts, durs), encoding="utf-8")
    print("完成", video, f"{video.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
