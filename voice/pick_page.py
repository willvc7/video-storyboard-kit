"""挑版頁：在瀏覽器點播每一版、選版、改字幕，再把結果寫回 挑版表.csv。

  uv run python voice/pick_page.py <影片>/試聽/<批次>                       重做 挑版頁.html
  uv run python voice/pick_page.py <影片>/試聽/<批次> --apply 結果.txt      把頁面複製出來的結果寫進 挑版表.csv

assemble.py listen 會自動產生這一頁。助手可以先在 挑版表.csv 填建議的「選版」，在「備註」寫要聽哪裡，再重做一次，
頁面就會預選那些版本，並把有備註的句子標成要確認。定稿只讀 挑版表.csv；使用者平常只用這一頁，頁面打不開時才直接填表。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from common import read_csv, read_script, rewrite, write_csv  # noqa: E402

TABLE, TIMES, PAGE = "挑版表.csv", "版本時間.json", "挑版頁.html"
PICK, EDIT, NOTE = "選版(空白=1)", "改字幕(不改就空白)", "備註"

HTML = r"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>旁白挑版</title>
<style>
body{font:17px/1.6 "Microsoft JhengHei",sans-serif;max-width:900px;margin:0 auto;padding:0 20px 80px;color:#1c2430}
header{position:sticky;top:0;background:#fff;padding:14px 0;border-bottom:1px solid #ccd3dc}
h1{font-size:22px;margin:0 0 6px}
.row{padding:12px 8px;border-bottom:1px solid #e3e7ec}.row.on{background:#eaf2fb}
.row small{display:block;color:#a14a00}.row b{display:inline-block;min-width:42px;color:#1b4a7a}
button{font:inherit;font-size:15px;padding:4px 14px;margin:6px 6px 0 0;border:1px solid #9aa7b5;background:#fff;border-radius:6px;cursor:pointer}
button.sel{background:#1b4a7a;color:#fff}
input,textarea{font:inherit;font-size:15px;box-sizing:border-box;width:100%;margin-top:8px;padding:4px 8px;border:1px solid #ccd3dc;border-radius:6px}
textarea{height:120px}body.key .row:not(.noted){display:none}
</style></head><body>
<header><h1>旁白挑版</h1><button id="all">連續播放選定的版本</button><button id="stop">停止</button><button id="key">只看有備註的句子</button><button id="copy">複製結果</button> <span id="msg"></span></header>
<p>深色是選定的版本。點其他版會播放並改選；每一版都不行就點「都不行」。要改字就填在句子下方，那一句會重新合成。</p>
<main></main><textarea id="out" readonly></textarea>
<script>
const DATA = __DATA__, STORE = 'pick:' + __KEY__, audio = new Audio(), $ = id => document.getElementById(id);
let saved = {}; try { saved = JSON.parse(localStorage.getItem(STORE)) || {} } catch {}
let queue = [], run = 0;
const state = d => Object.assign({pick: d.pick, edit: d.edit}, saved[d.code]);
function change(d, part) { saved[d.code] = Object.assign({}, saved[d.code], part); try { localStorage.setItem(STORE, JSON.stringify(saved)) } catch {} draw() }
DATA.forEach((d, i) => {
  const row = document.createElement('div'); row.className = 'row' + (d.note ? ' noted' : ''); row.id = 'row' + i;
  row.innerHTML = '<b></b> <span></span><small></small>';
  row.children[0].textContent = d.code; row.children[1].textContent = d.text; row.children[2].textContent = d.note;
  [...Object.keys(d.spans).map(Number), 0].forEach(v => {
    const b = document.createElement('button'); b.textContent = v ? '版 ' + v : '都不行'; b.dataset.v = v;
    b.onclick = () => { queue = []; change(d, {pick: v}); v ? play(i, v, false) : halt() }; row.append(b) });
  const edit = document.createElement('input'); edit.placeholder = '改字幕（不改就空白）'; edit.value = state(d).edit;
  edit.oninput = () => change(d, {edit: edit.value.trim()}); row.append(edit);
  document.querySelector('main').append(row) });
function draw() {
  DATA.forEach((d, i) => $('row' + i).querySelectorAll('button').forEach(b => b.classList.toggle('sel', +b.dataset.v === state(d).pick)));
  $('out').value = DATA.map(d => { const s = state(d); return d.code + '=' + s.pick + (s.edit ? ' 改：' + s.edit : '') }).join('\n') }
function halt() { run++; audio.pause(); document.querySelectorAll('.on').forEach(e => e.classList.remove('on')) }
async function play(i, v, scroll) {
  halt(); const me = run, d = DATA[i], [start, end] = d.spans[v]; $('row' + i).classList.add('on');
  if (scroll) $('row' + i).scrollIntoView({block: 'center'});
  try {
    if (audio.dataset.file !== d.file) { audio.src = encodeURIComponent(d.file); await new Promise((ok, no) => { audio.onloadedmetadata = ok; audio.onerror = no }); audio.dataset.file = d.file }
    if (me !== run) return;
    audio.currentTime = start; await audio.play()
  } catch { if (me === run) { queue = []; halt(); $('msg').textContent = '播不出 ' + d.file + '，這一頁要和聲音檔放在同一個資料夾' } return }
  const tick = () => { if (me !== run) return; if (audio.currentTime >= end || audio.ended) { halt(); next() } else setTimeout(tick, 20) }; tick() }
function next() {
  if (!queue.length) return;
  const i = queue.shift(), v = state(DATA[i]).pick, me = run;
  v ? setTimeout(() => me === run && play(i, v, true), 350) : next() }
$('all').onclick = () => { halt(); queue = DATA.map((d, i) => i).filter(i => $('row' + i).offsetHeight); next() };
$('stop').onclick = () => { queue = []; halt() };
$('key').onclick = () => { $('key').textContent = document.body.classList.toggle('key') ? '顯示全部' : '只看有備註的句子' };
$('copy').onclick = async () => { try { await navigator.clipboard.writeText($('out').value) } catch { $('out').select(); document.execCommand('copy') } $('msg').textContent = '已複製，貼給助手即可' };
if (!DATA.some(d => d.note)) $('key').hidden = true;
draw();
</script></body></html>
"""


def load(folder):
    """(挑版表的各列, 每句每版在試聽檔裡的起訖秒數)"""
    for name in (TABLE, TIMES):
        if not (folder / name).exists():
            raise SystemExit(f"找不到 {folder / name}，先跑 assemble.py listen")
    return read_csv(folder / TABLE), json.loads((folder / TIMES).read_text(encoding="utf-8"))


def subtitle(video, row):
    """頁面上顯示字幕的寫法。合成用的寫法（改寫.csv）和目前的字幕稿對不上時，照表裡的文字。"""
    try:
        text = read_script(video).get(row["代號"], "")
    except (FileNotFoundError, SystemExit):
        text = ""
    return text if text and rewrite(video, text) == row["字幕"] else row["字幕"]


def build(folder):
    folder = Path(folder).resolve()
    rows, times = load(folder)
    data = []
    for r in rows:
        pick = (r[PICK] or "").strip() or "1"
        spans = times[r["代號"]]
        if pick != "0" and pick not in spans:
            raise SystemExit(f"{TABLE} 的 {r['代號']} 選了「{pick}」，可以選的是 {'、'.join(spans)} 或 0")
        data.append(dict(code=r["代號"], file=r["試聽檔"], text=subtitle(folder.parents[1], r), spans=spans,
                         pick=int(pick), edit=(r[EDIT] or "").strip(), note=(r[NOTE] or "").strip()))
    page = HTML
    for mark, value in (("__KEY__", str(folder)), ("__DATA__", data)):     # 「<」換掉，字幕裡有標籤也不會弄壞頁面
        page = page.replace(mark, json.dumps(value, ensure_ascii=False).replace("<", "\\u003c"))
    (folder / PAGE).write_text(page, encoding="utf-8")
    return folder / PAGE


def parse(text):
    """「o1=3」或「l1=2 改：新的字幕」，每行一句 -> {代號: (選版, 改字幕)}。看不懂就停，不略過。"""
    found = {}
    for n, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*([a-z]?\d+)=(\d+)(?:\s+改：\s*(.*?))?\s*", line)
        if not match:
            raise SystemExit(f"第 {n} 行看不懂：「{line.strip()[:40]}」，要寫成「代號=版本」。還沒有更動挑版表")
        if match[1] in found:
            raise SystemExit(f"{match[1]} 出現兩次，還沒有更動挑版表")
        found[match[1]] = (match[2], match[3] or "")
    return found


def apply(folder, text):
    rows, times = load(folder)
    picks, codes = parse(text), [r["代號"] for r in rows]
    if set(picks) != set(codes):
        raise SystemExit(f"結果和挑版表對不上，少了 {sorted(set(codes) - set(picks))}，多了 {sorted(set(picks) - set(codes))}。還沒有更動挑版表")
    wrong = [c for c in codes if picks[c][0] != "0" and picks[c][0] not in times[c]]
    if wrong:
        raise SystemExit(f"這幾句沒有選到的版本：{'、'.join(wrong)}。還沒有更動挑版表")
    for r in rows:
        r[PICK], r[EDIT] = picks[r["代號"]]
    write_csv(folder / TABLE, list(rows[0]), [list(r.values()) for r in rows])
    print(f"寫入 {len(rows)} 句 -> {folder / TABLE}")


def main():
    ap = argparse.ArgumentParser(description="挑版頁：點播、選版，把結果寫回挑版表")
    ap.add_argument("folder", type=Path, help="<影片>/試聽/<批次>")
    ap.add_argument("--apply", type=Path, dest="result", help="頁面「複製結果」存成的文字檔")
    args = ap.parse_args()
    if args.result:
        apply(args.folder, args.result.read_text(encoding="utf-8-sig"))
    print("挑版頁：", build(args.folder))


if __name__ == "__main__":
    main()
