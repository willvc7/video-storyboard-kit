"""用 Edge 實際開畫面稿的檢查：沒有 Edge 的機器自動略過。"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "engine"))

import browser  # noqa: E402

pytestmark = pytest.mark.skipif(browser.EDGE is None, reason="需要 Microsoft Edge")


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    video = tmp_path_factory.mktemp("video") / "starter"
    shutil.copytree(KIT / "starter", video, ignore=shutil.ignore_patterns("storyboard.html", "__pycache__", "_check"))
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / "engine" / "build.py"), str(video), "--identity", str(KIT / "identity_example")],
                   check=True, capture_output=True)
    return video


def run_tool(name, *args):
    return subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / "engine" / name), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def test_keys_reaches_last_beat_without_stray_punctuation(video):
    result = run_tool("keys.py", video)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "含標點的字幕 []" in result.stdout


def test_check_finds_no_text_problems_and_writes_overview(video):
    result = run_tool("check.py", video)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (video / "_check" / "overview_0.png").exists()


def test_shot_writes_requested_pages(video):
    out = video / "pick.png"
    result = run_tool("shot.py", video, out, "0-1", "1-1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert out.stat().st_size > 10_000


def test_check_finds_overlap_that_only_shows_early(tmp_path):
    video = tmp_path / "video"
    shutil.copytree(KIT / "starter", video)
    scenes = video / "scenes.py"
    text = scenes.read_text(encoding="utf-8")
    early = 'p.G(p.T(900, 700, "早段文字甲") + p.T(900, 700, "早段文字乙"), on="1") + p.robot'
    assert text.count("p.robot") == 1
    scenes.write_text(text.replace("p.robot", early), encoding="utf-8")
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / "engine" / "build.py"), str(video), "--identity", str(KIT / "identity_example")],
                   check=True, capture_output=True)
    result = run_tool("check.py", video)
    assert result.returncode != 0 and "1-1" in result.stdout and "早段文字甲" in result.stdout


def test_shot_stays_inside_a_short_segment(video):
    import shot
    b = browser.Browser()
    try:
        b.open(video.joinpath("storyboard.html").as_uri())
        b.evaluate("(BEATS[1].dur = .5, STARTS[2] = STARTS[1] + .5, 0)")
        b.evaluate(f"(seek({shot.settled(b, 1)}), 0)")
        assert b.evaluate("document.querySelector('.no').textContent") == "1-1"
    finally:
        b.close()


def test_tools_say_so_when_not_built(tmp_path):
    for name, extra in (("check.py", []), ("keys.py", []), ("shot.py", [tmp_path / "x.png", "0-1"])):
        result = run_tool(name, tmp_path, *extra)
        assert result.returncode != 0 and "先跑 build.py" in result.stderr


def test_final_mode_hides_page_numbers(video):
    from browser import Browser
    b = Browser()
    try:
        results = []
        for query in ("", "?final"):
            b.open(video.joinpath("storyboard.html").as_uri() + query)
            b.evaluate("window.seek(5)")
            results.append(b.evaluate("document.querySelector('.no').style.display"))
    finally:
        b.close()
    assert results == ["", "none"]
