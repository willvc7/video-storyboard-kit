"""不需要瀏覽器的測試：拆字幕、品牌介面、建置成功與失敗的情況。
需要 Edge 的檢查工具另放在 test_tools.py。
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "engine"))
import build  # noqa: E402
import colors  # noqa: E402
from common import read_script  # noqa: E402

EXAMPLE = KIT / "identity_example"


def run_build(video, identity):
    return subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT / "engine" / "build.py"), str(video), "--identity", str(identity)],
                          capture_output=True, text=True, encoding="utf-8")


def copy_starter(tmp_path):
    video = tmp_path / "video"
    shutil.copytree(KIT / "starter", video, ignore=shutil.ignore_patterns("storyboard.html", "__pycache__", "_check"))
    return video


def test_segments_drop_punctuation_but_keep_question_marks():
    assert build.segments("先檢查，再放行；有問題就停？") == ["先檢查", "再放行", "有問題就停？"]
    assert build.segments("你好！。，") == ["你好"]


def test_script_reads_codes(tmp_path):
    (tmp_path / "字幕稿.md").write_text("# 標題\n1. 第一句\ne3. 第二句，有逗號\n不是字幕的一行\n", encoding="utf-8")
    assert read_script(tmp_path) == {"1": "第一句", "e3": "第二句，有逗號"}


def test_identity_provides_the_interface():
    brand = colors.load_brand(EXAMPLE)
    assert [n for n in build.BRAND_NAMES if not hasattr(brand, n)] == []
    svg = brand.logo()
    assert svg.startswith("<") and "fill=" in svg
    for color in (brand.INK, brand.SUB, brand.LINE, brand.AI, brand.CODE, brand.HUMAN, brand.DATA, brand.BAD, brand.MARK, brand.MAIN):
        assert len(color) == 7 and color.startswith("#")


def test_starter_builds(tmp_path):
    video = copy_starter(tmp_path)
    result = run_build(video, EXAMPLE)
    assert result.returncode == 0, result.stderr
    page = (video / "storyboard.html").read_text(encoding="utf-8")
    assert "your-project-name" in page and "const FINAL" in page
    assert "__" not in page.replace("__proto__", "").split("<script>")[0]  # 範本佔位符都換掉了


def test_build_fails_when_script_and_scenes_disagree(tmp_path):
    video = copy_starter(tmp_path)
    with (video / "字幕稿.md").open("a", encoding="utf-8") as f:
        f.write("\n9. 字幕稿多出來的一句\n")
    result = run_build(video, EXAMPLE)
    assert result.returncode != 0
    assert "對不起來" in result.stderr and "9" in result.stderr


def test_build_fails_when_identity_is_incomplete(tmp_path):
    video = copy_starter(tmp_path)
    identity = tmp_path / "identity"
    identity.mkdir()
    (identity / "brand.py").write_text('INK = "#000000"\n', encoding="utf-8")
    result = run_build(video, identity)
    assert result.returncode != 0
    assert "缺少" in result.stderr


def test_script_rejects_repeated_codes(tmp_path):
    (tmp_path / "字幕稿.md").write_text("1. 第一句\n1. 又一個一\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="重複"):
        read_script(tmp_path)


def test_script_rejects_uppercase_codes(tmp_path):
    (tmp_path / "字幕稿.md").write_text("A1. 大寫代號\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="小寫"):
        read_script(tmp_path)


def test_project_name_with_quotes_is_escaped(tmp_path):
    video = copy_starter(tmp_path)
    (video / "project.py").write_text("NAME = 'a \"b\" <c>'\nSUBTITLE = 's'\nURL = 'u'\n", encoding="utf-8")
    assert run_build(video, KIT / "identity_example").returncode == 0
    page = (video / "storyboard.html").read_text(encoding="utf-8")
    assert "<title>a &quot;b&quot; &lt;c&gt; 畫面稿</title>" in page
    assert r'n.textContent = "a \"b\" <c>"' in page


def build_edited_starter(tmp_path, old, new):
    """複製 starter，把 scenes.py 裡的 old 換成 new 後建置，回傳執行結果。"""
    video = copy_starter(tmp_path)
    scenes = video / "scenes.py"
    text = scenes.read_text(encoding="utf-8")
    assert old in text, old
    scenes.write_text(text.replace(old, new), encoding="utf-8")
    return run_build(video, EXAMPLE)


def test_build_fails_when_a_scene_uses_another_scenes_code(tmp_path):
    result = build_edited_starter(tmp_path, 'at="2"', 'at="z1"')
    assert result.returncode != 0
    assert "不屬於它" in result.stderr and "z1" in result.stderr


def test_build_fails_when_a_scene_forgets_heading(tmp_path):
    result = build_edited_starter(tmp_path, 'p.heading("示範", "整頁重寫", brand.INK)', '""')
    assert result.returncode != 0
    assert "heading" in result.stderr


def test_build_fails_when_a_code_is_listed_twice(tmp_path):
    result = build_edited_starter(tmp_path, '(ending, ["z1", "z2"])', '(ending, ["z1", "z2", "1"])')
    assert result.returncode != 0
    assert "重複" in result.stderr


def test_build_fails_when_identity_has_no_brand_file(tmp_path):
    video = copy_starter(tmp_path)
    result = run_build(video, tmp_path / "nowhere")
    assert result.returncode != 0
    assert "找不到品牌檔" in result.stderr


def test_highlight_color_is_mark_blended_on_white():
    assert colors.on_white("#ffd768") == "#ffedbb"
    assert colors.on_white("#000000", opacity=.5) == "#808080"


def test_contrast_matches_wcag_reference_values():
    assert colors.contrast("#000000") == pytest.approx(21, abs=.01)
    assert colors.contrast("#ffffff") == pytest.approx(1, abs=.01)
    assert colors.contrast("#767676") == pytest.approx(4.54, abs=.02)  # WCAG 常被引用的「剛好達標」灰


def test_darken_to_reaches_target_and_keeps_passing_colors():
    assert colors.contrast(colors.darken_to("#d9731a")) >= 4.5
    assert colors.darken_to("#173f66") == "#173f66"  # 本來就達標的不動


def test_example_identity_passes_text_contrast():
    brand = colors.load_brand(EXAMPLE)
    for name in colors.ROLE_NAMES:
        assert colors.contrast(getattr(brand, name)) >= 4.5, name
