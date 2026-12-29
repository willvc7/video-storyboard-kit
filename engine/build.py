"""畫面稿引擎：每一幕是一張 SVG，字幕逐小段顯示，輸出 <影片資料夾>/storyboard.html。

  uv run python engine/build.py <影片資料夾> [--identity <品牌資料夾>]

影片資料夾放這支影片自己的內容：project.py（專案名、說明、網址）、字幕稿.md（旁白）、
scenes.py（每一幕畫面和 SCENES 清單，格式見 starter/scenes.py）。可以直接複製 starter/ 開始。
品牌資料夾提供顏色、標誌、定位句、帳號（介面見 docs/品牌介面.md）。沒指定時依序用
環境變數 STORYBOARD_IDENTITY、中性範例 identity_example/。

影片資料夾裡有 配音時間.json（audio_timing.py 量出來的）時，每一段的停留時間照配音排；沒有就用字數估。

審稿時頁面有「頁-段」頁碼（封面是第 0 頁，不顯示）。網址加 ?final 就是最終版，整份不顯示頁碼。
操作：左右鍵，或點畫面左三分之一／其餘處換段；window.seek(秒)、window.TOTAL 供輸出影片用。
"""
import argparse
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
KIT = ENGINE.parent
sys.dont_write_bytecode = True
sys.path.append(str(KIT / "voice"))
from common import read_script  # noqa: E402

# 品牌檔必須提供的名稱，見 docs/品牌介面.md
BRAND_NAMES = ("INK", "SUB", "LINE", "AI", "CODE", "HUMAN", "DATA", "BAD", "MARK", "MAIN",
               "BACKGROUND", "MONO", "TAGLINE", "HOME", "logo")


class SceneCodes(HTMLParser):
    """照瀏覽器的方式讀出一幕裡所有 data-at、data-on 的值，單引號、沒有引號的寫法也讀得到。"""
    def __init__(self, svg):
        super().__init__()
        self.at, self.on = [], []
        self.feed(svg)
        self.close()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("data-at", "data-on"):
                (self.at if name == "data-at" else self.on).append(value or "")


def check_scene_codes(draws, svgs):
    """每一幕畫面用到的字幕代號（data-at、data-on）必須是這一幕自己的。
    寫錯或用到別幕的代號，淡入和高亮會在錯的時間出現，而且不會有任何錯誤訊息。"""
    problems = []
    for n, ((_, keys), svg) in enumerate(zip(draws, svgs)):
        codes = SceneCodes(svg)
        used = {c for attr in codes.at + codes.on for c in attr.split()}
        if used - set(keys):
            problems.append(f"第 {n} 幕用了不屬於它的代號 {sorted(used - set(keys))}（這一幕的代號是 {keys}）")
        for at in codes.at:
            if at.split() != [at]:     # 網頁把整串當成一個代號，找不到就從頭顯示
                problems.append(f"第 {n} 幕的 data-at=\"{at}\" 只能放一個代號，前後不要有空格；要在幾句之間亮著用 on")
    if problems:
        raise SystemExit("\n".join(problems))


def segments(sentence):
    """旁白拆成字幕小段：依 ，。；：、！ 斷開，標點不留。問號留在句子裡。"""
    return [s.strip() for s in re.split(r"[，。；：、！]+", sentence) if s.strip()]


def default_identity():
    return Path(os.environ.get("STORYBOARD_IDENTITY") or KIT / "identity_example")


PAGE = """<!doctype html>
<html lang="zh-Hant">
<meta charset="utf-8">
<title>__TITLE__</title>
<style>
  *{margin:0;padding:0}
  html,body{width:100%;height:100%;overflow:hidden;background:#cfccc3}
  svg{font-family:"Microsoft JhengHei UI",sans-serif}
  #stage{display:block;width:100vw;height:100vh}
  .tpl{display:none}.tpl.on{display:inline}
  #pager{position:fixed;right:10px;bottom:8px;font:13px sans-serif;color:#555;background:rgba(255,255,255,.8);border-radius:6px;padding:2px 8px}
</style>
<svg id="stage" viewBox="0 0 1920 1080">
  <defs>
    <filter id="soft" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#1d2433" flood-opacity=".10"/></filter>
    __MARKERS__
  </defs>
  <rect width="1920" height="1080" fill="__PAPER__"/>
  __CHROME__
  <g id="wrap"><g id="scene"></g></g>
  <g id="cap"><rect y="956" height="76" rx="14" fill="__INK__"/><text x="960" y="1008" font-size="40" fill="#fff" text-anchor="middle"></text></g>
</svg>
<div id="pager"></div>
<script>
const SCENES = __SCENES__, BEATS = __BEATS__, ORDER = __ORDER__, FADE = .35;
const FINAL = ["", "1"].includes(new URLSearchParams(location.search).get("final"));
const $ = s => document.querySelector(s);
const clamp = v => Math.max(0, Math.min(1, v));
let shown = -1, current = -1, template = 0;
const CONTENT = __CONTENT__, CAPX = __CAPX__, HEADS = __HEADS__;
window.setTemplate = n => {
  template = n;
  document.querySelectorAll(".tpl").forEach((g, i) => g.classList.toggle("on", i === n));
  $("#wrap").setAttribute("transform", CONTENT[n]);
  if (shown >= 0) draw(shown, shown, 1);
};
function fill(scene) {
  const head = HEADS[scene], all = (s, f) => document.querySelectorAll(s).forEach(f);
  all(".tag", n => n.textContent = head.tag);
  all(".top, .foot, .bar", n => n.style.display = head.outro ? "none" : "");
  all(".title", n => n.textContent = head.title);
  all(".accent", n => n.setAttribute("fill", head.color));
}
function label(i) {
  const scene = BEATS[i].scene, part = i - BEATS.findIndex(b => b.scene === scene) + 1;
  fill(scene);
  document.querySelectorAll(".no").forEach(n => {
    n.textContent = `${scene}-${part}`;
    n.style.display = HEADS[scene].cover || FINAL ? "none" : "";  // 封面不放頁碼；最終版（網址加 ?final）整份都不放
  });
  $("#pager").textContent = `← → 換段　共 ${HEADS.length} 頁`;
}

function draw(i, from, progress) {
  label(i);
  const beat = BEATS[i], prev = BEATS[from], k = progress * progress * (3 - 2 * progress);
  const scene = $("#scene"), sameScene = prev && prev.scene === beat.scene;
  if (current !== beat.scene) { current = beat.scene; scene.innerHTML = SCENES[beat.scene]; }
  scene.setAttribute("opacity", sameScene ? 1 : k);
  const now = ORDER.indexOf(beat.key), was = sameScene ? ORDER.indexOf(prev.key) : -1;
  scene.querySelectorAll("[data-at]").forEach(n => {
    const at = ORDER.indexOf(n.dataset.at);
    n.setAttribute("opacity", was >= at ? 1 : now >= at ? k : 0);
  });
  scene.querySelectorAll("[data-on]").forEach(n => {
    const keys = n.dataset.on.split(/\\s+/);
    const a = sameScene && keys.includes(prev.key) ? 1 : 0, b = keys.includes(beat.key) ? 1 : 0;
    n.setAttribute("opacity", a + (b - a) * k);
  });
  $("#cap").style.display = beat.cap && !beat.hide ? "" : "none";  // hide：旁白照念、字幕不顯示（畫面上已有大字）
  const text = $("#cap text");
  text.textContent = beat.cap;
  const w = text.getComputedTextLength() + 72;
  text.setAttribute("x", CAPX[template]);
  $("#cap rect").setAttribute("x", CAPX[template] - w / 2);
  $("#cap rect").setAttribute("width", w);
}

function go(i) {
  i = Math.max(0, Math.min(BEATS.length - 1, i));
  if (i === shown) return;
  const from = shown, start = performance.now();
  shown = i;
  history.replaceState(null, "", "#" + (i + 1));
  const step = time => {
    if (shown !== i) return;
    const p = clamp((time - start) / (FADE * 1000));
    draw(i, from, p);
    if (p < 1) requestAnimationFrame(step);
  };
  draw(i, from, 0);
  requestAnimationFrame(step);
}

const STARTS = [];
window.TOTAL = BEATS.reduce((t, b) => { STARTS.push(t); return t + (b.dur || Math.max(1.8, b.cap.length / 5 + .8)); }, 0);
window.seek = t => {
  let i = 0;
  STARTS.forEach((s, n) => { if (t >= s) i = n; });
  shown = i;
  $("#pager").style.display = "none";
  draw(i, i - 1, clamp((t - STARTS[i]) / FADE));
  return $("#stage").innerHTML;
};

addEventListener("keydown", e => {
  if (["ArrowRight", "PageDown", " "].includes(e.key)) go(shown + 1);
  if (["ArrowLeft", "PageUp"].includes(e.key)) go(shown - 1);
  if (e.key === "Home") go(0);
});
addEventListener("click", e => go(e.clientX < innerWidth / 3 ? shown - 1 : shown + 1));
document.querySelectorAll(".project").forEach(n => n.textContent = __PROJECT__);
document.querySelectorAll(".home").forEach(n => n.textContent = __HOME__);
go((parseInt(location.hash.slice(1)) || 1) - 1);
setTemplate(template);
</script>
</html>
"""


def apply_voice_timing(video, beats, text):
    """有配音時，每一小段停多久照聲音來。字幕稿改過但沒重量配音就停下來。"""
    import timeline

    timing = timeline.load_timing(video)
    if not timing:
        return
    stale = sorted({b["key"] for b in beats if b["key"] != "cv" and timing.get(b["key"], {}).get("text") != text[b["key"]]})
    if stale:
        raise SystemExit(f"配音時間和字幕稿對不上：{stale}。重新合成並跑 audio_timing.py（或刪掉 配音時間.json 先用字數估）")
    _, durs, _, total = timeline.plan(beats, timing)
    for beat, dur in zip(beats, durs):
        beat["dur"] = dur      # 不四捨五入：網頁用它累加出開始時間，句子多時誤差會大到和聲音對不上
    print(f"依配音排時間：全片 {total / 60:.1f} 分鐘，最短一段 {min(durs):.2f} 秒")


def arrow_markers(brand):
    """parts.arrow 用的箭頭，四個顏色各一個。"""
    return "".join(
        f'<marker id="head-{c[1:]}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
        f'<path d="M0 0 L10 5 L0 10 Z" fill="{c}"/></marker>' for c in (brand.SUB, brand.BAD, brand.CODE, brand.AI))


def build(video, identity):
    if not (identity / "brand.py").exists():
        raise SystemExit(f"找不到品牌檔 {identity / 'brand.py'}")
    for folder in (ENGINE, identity, video):  # 影片資料夾優先，其次品牌，最後引擎
        sys.path.insert(0, str(folder))
    import brand

    missing = [n for n in BRAND_NAMES if not hasattr(brand, n)]
    if missing:  # 先檢查，免得後面的模組匯入時才出現看不懂的錯誤
        raise SystemExit(f"品牌檔 {identity} 缺少：{', '.join(missing)}")
    import frame
    import parts
    import project
    import scenes

    text, entries = read_script(video), scenes.SCENES
    listed = [k for _, keys in entries for k in keys]
    repeated = sorted({k for k in listed if listed.count(k) > 1})
    if repeated:  # 同一個代號出現在兩幕，出現與高亮的時間會錯亂
        raise SystemExit(f"SCENES 裡的代號重複：{', '.join(repeated)}")
    in_script, in_scenes = set(text), {k for k in listed if k != "cv"}
    if in_script != in_scenes:
        raise SystemExit(f"字幕稿的代號和畫面對不起來：只在字幕稿 {sorted(in_script - in_scenes)}，只在畫面 {sorted(in_scenes - in_script)}")
    templates = getattr(brand, "TEMPLATES", None) or frame.default_templates(brand)

    built, beats, order = [], [], []
    for n, (draw, keys) in enumerate(entries):
        built.append(draw())
        if len(parts.HEADS) != n + 1:  # 每一幕要呼叫一次 heading()，否則後面所有幕的標題都會錯位
            raise SystemExit(f"第 {n} 幕（{draw.__name__}）沒有呼叫 heading()，或呼叫了不只一次")
        for key in keys:
            order.append(key)
            if key == "cv":
                beats.append(dict(scene=n, key=key, cap="", dur=3))
            else:
                hide = key in getattr(scenes, "NOCAP", ())  # 旁白仍在字幕稿裡、時間照算，只是不顯示字幕
                beats += [dict(scene=n, key=key, cap=part, hide=hide) for part in segments(text[key])]
    check_scene_codes(entries, built)
    apply_voice_timing(video, beats, text)
    page = PAGE.replace("__MARKERS__", arrow_markers(brand)).replace("__PAPER__", brand.BACKGROUND).replace("__INK__", brand.INK)
    page = page.replace("__CHROME__", "".join(f'<g class="tpl">{t["svg"]}</g>' for t in templates))
    page = page.replace("__TITLE__", html.escape(f"{project.NAME} 畫面稿"))
    for name, value in (("SCENES", built), ("BEATS", beats), ("ORDER", order), ("PROJECT", project.NAME), ("HOME", brand.HOME),
                        ("CONTENT", [t["content"] for t in templates]), ("CAPX", [t["capx"] for t in templates]),
                        ("HEADS", parts.HEADS)):
        page = page.replace(f"__{name}__", json.dumps(value, ensure_ascii=False).replace("</", "<\\/"))
    out = video / "storyboard.html"
    out.write_text(page, encoding="utf-8")
    print(f"品牌 {identity}")
    print(out, f"{len(built)} 幕 {len(beats)} 段字幕，最長 {max(len(b['cap']) for b in beats)} 字")
    return out


def main():
    parser = argparse.ArgumentParser(description="組出畫面稿 storyboard.html")
    parser.add_argument("video", type=Path, help="影片資料夾（含 project.py、scenes.py、字幕稿.md）")
    parser.add_argument("--identity", type=Path, help="品牌資料夾（含 brand.py）")
    args = parser.parse_args()
    build(args.video.resolve(), (args.identity or default_identity()).resolve())


if __name__ == "__main__":
    main()
