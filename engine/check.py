"""逐幕檢查並拼成總覽圖：uv run python engine/check.py <影片資料夾> [輸出資料夾，預設 <影片資料夾>/_check]

每一幕取最後一段字幕（東西都出現了）截圖，四幕拼一張，並檢查文字有沒有超出畫面或互相重疊。
它只看文字，看不到圖形互相壓住（例如標誌蓋到專案名），所以拼好的圖一定要自己打開看。
先要用 build.py 組出 storyboard.html。
"""
import argparse
import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from PIL import Image  # noqa: E402

from browser import Browser, page as storyboard  # noqa: E402

PROBE = """(() => {
  const texts = [...document.querySelectorAll('#stage text')].filter(t => {
    for (let n = t; n && n.id !== 'stage'; n = n.parentNode) if (n.getAttribute('opacity') === '0') return false;
    return t.textContent;
  }).map(t => [t.textContent, t.getBoundingClientRect()]);
  const bad = [];
  texts.forEach(([a, p], i) => {
    if (p.left < 0 || p.top < 0 || p.right > 1920 || p.bottom > 1080) bad.push('超出 ' + a);
    texts.slice(i + 1).forEach(([b, q]) => {
      if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 3 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 6)
        bad.push('重疊 ' + a + ' / ' + b);
    });
  });
  return bad.slice(0, 6).join(' | ');
})()"""


def main():
    ap = argparse.ArgumentParser(description="逐幕截圖拼成總覽，並找文字重疊與超出")
    ap.add_argument("video", type=Path)
    ap.add_argument("out", type=Path, nargs="?", help="輸出資料夾，預設 <影片資料夾>/_check")
    args = ap.parse_args()
    html = storyboard(args.video)
    out = args.out or html.parent / "_check"
    out.mkdir(parents=True, exist_ok=True)
    browser, shots, problems = Browser(), [], 0
    try:
        browser.open(html.as_uri())
        total = browser.evaluate("window.TOTAL")
        ends = browser.evaluate("BEATS.map((b, i) => !BEATS[i + 1] || BEATS[i + 1].scene !== b.scene ? "
                                "(STARTS[i + 1] || window.TOTAL) - .2 : null).filter(x => x !== null)")
        for page, t in enumerate(ends):  # 序號就是頁碼，封面是 0
            data = browser.shot(t)
            problem = browser.evaluate(PROBE)
            if problem:
                problems += 1
                print("第", page, "頁", problem)
            shots.append(Image.open(io.BytesIO(data)).convert("RGB"))
    finally:
        browser.close()
    for sheet_no in range((len(shots) + 3) // 4):
        sheet = Image.new("RGB", (1920, 1080), "#333")
        for i, shot in enumerate(shots[sheet_no * 4:sheet_no * 4 + 4]):
            sheet.paste(shot.resize((956, 538)), ((i % 2) * 964, (i // 2) * 542))
        sheet.save(out / f"overview_{sheet_no}.png")
    print(f"{len(shots)} 幕（含封面），約 {total:.0f} 秒，{problems} 頁有文字問題，總覽圖在 {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
