"""輸入有問題時要停下來說清楚，不能默默做出錯的結果。不需要 Edge 和 ffmpeg。"""
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(KIT / "engine"), str(KIT / "voice")]

import assemble  # noqa: E402
import build  # noqa: E402
import common  # noqa: E402
import export  # noqa: E402
import timeline  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def make_batch(folder, codes=("1", "2")):
    """兩句各兩版的批次；內容是空白 wav，只用來測檔案和表格的檢查。"""
    for v in (1, 2):
        for code in codes:
            path = folder / "out_測試" / f"版{v}" / f"{code}_1.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 22050, 0, "NONE", ""))
                f.writeframes(b"\0\0" * 2205)
    (folder / "測試.txt").write_text("1|這是第一句話\n2|這是第二句話\n", encoding="utf-8")
    return folder


def test_voice_timing_does_not_drift_over_many_lines(tmp_path):
    codes = [str(n) for n in range(1, 301)]
    timing = {c: dict(text="一二三四五", clauses=["一二三四五"], voiced=[[.1, 1.5]], duration=1.6004) for c in codes}
    (tmp_path / timeline.TIMING).write_text(json.dumps(timing, ensure_ascii=False), encoding="utf-8")
    beats = [dict(scene=0, key="cv", cap="", dur=3), *(dict(scene=1, key=c, cap="一二三四五") for c in codes)]
    starts, *_ = timeline.plan(beats, timing)
    build.apply_voice_timing(tmp_path, beats, dict.fromkeys(codes, "一二三四五"))
    assert sum(b["dur"] for b in beats[:-1]) == pytest.approx(starts[-1], abs=1e-6)   # 網頁就是這樣累加的


@pytest.mark.parametrize("svg", ['<g data-at="1 2"></g>', '<g data-at=""></g>', "<g data-at='1 2'></g>", '<g data-at=" 1"></g>'])
def test_data_at_takes_exactly_one_code(svg):
    with pytest.raises(SystemExit, match="data-at"):
        build.check_scene_codes([(None, ["1", "2"])], [svg])


@pytest.mark.parametrize("svg", ["<g data-at='9'></g>", "<g data-at=9></g>", "<g data-on='1 9'/>", '<g data-on = "9"></g>'])
def test_scene_codes_are_found_however_the_attribute_is_written(svg):
    with pytest.raises(SystemExit, match="不屬於它的代號"):
        build.check_scene_codes([(None, ["1", "2"])], [svg])


def test_scene_codes_accept_correct_svg_and_ignore_comments():
    build.check_scene_codes([(None, ["1", "2"])], ["<!-- <g data-at=\"9\"></g> --><g data-at='1'></g><g data-on=\"1\n2\"/>"])


@pytest.mark.parametrize("line", ["2.第二句", "2．第二句", "2、第二句", " 2. 第二句", "ab2. 第二句", "2.", "2.  "])
def test_script_names_the_line_with_a_malformed_code(tmp_path, line):
    (tmp_path / "字幕稿.md").write_text(f"1. 第一句\n{line}\n3. 第三句\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="第 2 行"):
        common.read_script(tmp_path)


def test_script_still_allows_headings_and_notes(tmp_path):
    (tmp_path / "字幕稿.md").write_text("# 1. 標題\n1. 第一句\n3.5 秒內出現\n10:30 開會\n2 筆告警\n- 2.備註\n", encoding="utf-8")
    assert common.read_script(tmp_path) == {"1": "第一句"}


def test_arrow_rejects_colors_without_a_head(tmp_path):
    video = tmp_path / "video"
    shutil.copytree(KIT / "starter", video)
    scenes = video / "scenes.py"
    scenes.write_text(scenes.read_text(encoding="utf-8").replace("p.arrow(720, 430, 1100, 430)", "p.arrow(720, 430, 1100, 430, brand.HUMAN)"),
                      encoding="utf-8")
    result = run("engine/build.py", video, "--identity", KIT / "identity_example")
    assert result.returncode != 0 and "arrow" in result.stderr


def test_rewrite_rejects_an_empty_source_word(tmp_path):
    (tmp_path / "改寫.csv").write_text("原字,寫成\n2 筆,兩筆\n,\n,兩\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="第 4 列"):
        common.rewrite(tmp_path, "共有三筆")


def test_rewrite_ignores_blank_rows(tmp_path):
    (tmp_path / "改寫.csv").write_text("原字,寫成\n2 筆,兩筆\n,\n", encoding="utf-8")
    assert common.rewrite(tmp_path, "共有 2 筆") == "共有 兩筆"


def test_rewrite_must_not_change_the_clauses(tmp_path):
    (tmp_path / "字幕稿.md").write_text("1. 有 A1，先看一下結果\n", encoding="utf-8")
    (tmp_path / "改寫.csv").write_text("原字,寫成\nA1,甲乙丙丁\n", encoding="utf-8")
    result = run("voice/make_inputs.py", tmp_path)
    assert result.returncode != 0 and "分段" in result.stderr
    assert not (tmp_path / "句子.csv").exists()


def test_final_stops_when_a_column_is_missing(tmp_path):
    batch = assemble.Batch(make_batch(tmp_path / "batch"))
    table = tmp_path / "表.csv"
    header = [h if h != "選版(空白=1)" else "選版" for h in assemble.PICK_HEADER]
    common.write_csv(table, header, [["1", "", "", "2", "", ""], ["2", "", "", "2", "", ""]])
    with pytest.raises(SystemExit, match="缺少欄位"):
        assemble.final(batch, tmp_path, None, table)


def test_final_stops_when_a_line_is_picked_twice(tmp_path):
    batch = assemble.Batch(make_batch(tmp_path / "batch"))
    table = tmp_path / "表.csv"
    common.write_csv(table, assemble.PICK_HEADER, [["1", "", "", "1", "", ""], ["2", "", "", "", "", ""], ["1", "", "", "2", "", ""]])
    with pytest.raises(SystemExit, match="重複.*1"):
        assemble.final(batch, tmp_path, None, table)


def test_line_is_not_reused_when_its_final_wav_is_gone(tmp_path, monkeypatch):
    batch = assemble.Batch(make_batch(tmp_path / "batch"))
    monkeypatch.setattr(batch, "source_mark", lambda code: "same")
    voice = tmp_path / "voice"
    record = {"1": dict(text=batch.items["1"], version=1, source="same")}
    assert not assemble.unchanged(batch, voice, record, "1")
    voice.mkdir()
    (voice / "1.wav").write_bytes(b"x")
    assert assemble.unchanged(batch, voice, record, "1")


def test_batch_names_the_lines_without_clips(tmp_path):
    with pytest.raises(SystemExit, match="2"):
        assemble.Batch(make_batch(tmp_path / "batch", codes=("1",)))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="需要 ffmpeg")
def test_silent_versions_are_never_used(tmp_path):
    batch = assemble.Batch(make_batch(tmp_path / "batch"))     # make_batch 的片段都沒有聲音
    with pytest.raises(SystemExit, match="1 每一版都沒有聲音"):
        assemble.listen(batch, tmp_path, None)


def test_mix_command_fits_windows_limit_for_long_videos(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(export, "run", lambda cmd, **_: commands.append(cmd))
    voice = tmp_path / ("很長的資料夾名稱" * 8)
    export.mix_audio(voice, [(f"a{n}", n * 4.8) for n in range(300)], 1500, tmp_path / "out.wav")
    assert len(subprocess.list2cmdline(commands[0])) < 32767


@pytest.mark.parametrize("seconds", ["0", "-3", "0.01", "nan", "inf"])
def test_export_rejects_useless_seconds(tmp_path, seconds):
    result = run("engine/export.py", tmp_path, "--seconds", seconds)
    assert result.returncode != 0 and "--seconds 至少" in result.stderr


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="需要 ffmpeg")
def test_preview_that_ends_before_the_voice_is_silent(tmp_path):
    mixed, out = tmp_path / "mixed.wav", tmp_path / "out.wav"
    export.mix_audio(tmp_path, [], 1.5, mixed)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(mixed), "-af", export.loudness_filter(mixed), str(out)], check=True)
    with wave.open(str(mixed), "rb") as f:
        assert f.getnframes() / f.getframerate() == pytest.approx(1.5, abs=.01)
    assert out.exists()


def test_notebook_matches_its_sources(tmp_path):
    shutil.copy(KIT / "voice" / "build_notebook.py", tmp_path)
    shutil.copytree(KIT / "voice" / "src", tmp_path / "src")
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(tmp_path / "build_notebook.py")], check=True, capture_output=True)
    name = "taiwan_mandarin_voiceover.ipynb"
    built, kept = ((p / name).read_text(encoding="utf-8") for p in (tmp_path, KIT / "voice"))
    assert json.loads(built) == json.loads(kept), "改了 voice/src/ 或 build_notebook.py，要重跑 build_notebook.py"
