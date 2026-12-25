"""配音這一段的檢查：分段、排時間，以及從合成片段一路到 mp4 的完整流程（用程式產生的假聲音）。"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT / "engine"), str(KIT / "voice")]

import browser  # noqa: E402
import timeline  # noqa: E402
from common import read_csv, split_clauses, write_csv  # noqa: E402
import vc_audio  # noqa: E402  common 把 voice/src 加進路徑後才找得到


def test_split_clauses_merges_short_pieces():
    assert split_clauses("首先，由研判 Agent 先看一遍，提出哪些告警應該一起查。") == ["首先，由研判 Agent 先看一遍，", "提出哪些告警應該一起查。"]


def test_timeline_places_each_caption_at_its_voice():
    beats = [dict(scene=0, key="cv", cap="", dur=3), dict(scene=1, key="1", cap="甲乙丙丁戊"), dict(scene=1, key="1", cap="己庚辛壬癸")]
    info = dict(text="甲乙丙丁戊，己庚辛壬癸", clauses=["甲乙丙丁戊，", "己庚辛壬癸"], voiced=[[0.1, 1.0], [1.4, 2.4]], duration=2.5)
    starts, durs, audio, total = timeline.plan(beats, {"1": info})
    assert audio == [("1", pytest.approx(3.4))]
    assert starts == [0.0, pytest.approx(3.0), pytest.approx(3.4 + 1.4 - 0.05)]
    assert total == pytest.approx(3.4 + 2.5 + timeline.TAIL) and sum(durs) == pytest.approx(total)


def test_timeline_keeps_order_when_captions_are_short():
    text = "有甲、乙、丙、丁、戊"
    beats = [dict(scene=0, key="cv", cap="", dur=3), *(dict(scene=1, key="1", cap=c) for c in ("有甲", "乙", "丙", "丁", "戊")),
             dict(scene=1, key="2", cap="下一句話在這裡")]
    timing = {"1": dict(text=text, clauses=[text], voiced=[[.05, 1.3]], duration=1.4),
              "2": dict(text="下一句話在這裡", clauses=["下一句話在這裡"], voiced=[[.05, 1.3]], duration=1.4)}
    _, durs, _, _ = timeline.plan(beats, timing)
    assert min(durs) > .2


HAS_TOOLS = browser.EDGE is not None and bool(shutil.which("ffmpeg"))


def py(script, *args):
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / script), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def sentences(video):
    return {r["代號"]: r["重做"] for r in read_csv(video / "句子.csv")}


def test_redo_lists_only_those_lines_and_changes_every_time(tmp_path):
    (tmp_path / "字幕稿.md").write_text("1. 第一句話\n2. 第二句話\n3. 第三句話\n", encoding="utf-8")
    py("voice/make_inputs.py", tmp_path, "--redo", "1")
    assert sentences(tmp_path) == {"1": "1"}
    py("voice/make_inputs.py", tmp_path, "--codes", "2", "--redo", "1")
    assert sentences(tmp_path) == {"1": "2", "2": ""}
    py("voice/make_inputs.py", tmp_path)
    assert sentences(tmp_path) == {"1": "2", "2": "", "3": ""}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="需要 ffmpeg")
def test_silent_clip_is_worse_than_a_cut_tail(tmp_path):
    levels = {}
    for name, source in (("silent", "anullsrc=r=22050:d=1"), ("cut", "sine=f=300:r=22050:d=1"), ("whole", "sine=f=300:r=22050:d=1,apad=pad_dur=0.3")):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, str(tmp_path / f"{name}.wav")], check=True)
        levels[name] = vc_audio.end_level(str(tmp_path / f"{name}.wav"))
    assert levels["silent"] == vc_audio.SILENT
    assert levels["whole"] <= vc_audio.LIMIT < levels["cut"] < levels["silent"]


@pytest.mark.skipif(not HAS_TOOLS, reason="需要 Microsoft Edge 和 ffmpeg")
def test_from_clips_to_video(tmp_path):
    video = tmp_path / "video"
    shutil.copytree(KIT / "starter", video, ignore=shutil.ignore_patterns("storyboard.html", "__pycache__", "_check"))
    script = video / "字幕稿.md"
    script.write_text(script.read_text(encoding="utf-8").replace("這一句出現時元件被標黃", "這一句出現時元件被標黃，另一段接著說明"), encoding="utf-8")
    py("voice/make_inputs.py", video)
    rows = read_csv(video / "句子.csv")
    assert [r["代號"] for r in rows] == ["1", "2", "z1", "z2"]

    # 假的合成成品：每個小段一段掃頻聲，四版頻率不同
    batch = tmp_path / "batch"
    batch.mkdir()
    (batch / "測試.txt").write_text("".join(f"{r['代號']}|{r['句子']}\n" for r in rows), encoding="utf-8")
    for v in (1, 2):
        (batch / "out_測試" / f"版{v}").mkdir(parents=True)
        for n, r in enumerate(rows):
            for j in range(1, len(split_clauses(r["句子"])) + 1):
                source = f"aevalsrc=0.5*sin(2*PI*({200 + 90 * n + 40 * v + 15 * j}+130*t)*t):d=1.6:s=22050"
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-af", "adelay=300,apad=pad_dur=0.4",
                                str(batch / "out_測試" / f"版{v}" / f"{r['代號']}_{j}.wav")], check=True)

    py("voice/assemble.py", "listen", batch, "--video", video)
    table = video / "試聽" / "測試" / "挑版表.csv"
    picks = read_csv(table)
    write_csv(table, list(picks[0]), [[p["代號"], p["試聽檔"], p["字幕"], "版2" if p["代號"] == "z1" else "", "", ""] for p in picks])
    wrong = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / "voice/assemble.py"), "final", str(batch), "--video", str(video)],
                           capture_output=True, text=True, encoding="utf-8")
    assert wrong.returncode != 0 and "要填數字" in wrong.stderr
    assert not list((video / "voice").glob("*.wav"))     # 表填錯時一個檔都不換

    write_csv(table, list(picks[0]), [[p["代號"], p["試聽檔"], p["字幕"], "2" if p["代號"] == "z1" else "", "", ""] for p in picks])
    py("voice/assemble.py", "final", batch, "--video", video)
    assert sorted(p.stem for p in (video / "voice").glob("*.wav")) == ["1", "2", "z1", "z2"]

    table.unlink()                       # 同一批聲音再聽一次：全部沿用，不必再挑
    assert "沿用原版本" in py("voice/assemble.py", "listen", batch, "--video", video)
    assert not table.exists()

    py("engine/audio_timing.py", video)
    py("engine/build.py", video, "--identity", KIT / "identity_example")
    py("engine/export.py", video, "--name", "test")
    assert "通過" in py("engine/verify.py", video, video / "輸出" / "test.mp4")
