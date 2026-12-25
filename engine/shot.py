"""指定「頁-段」截圖，兩張一列拼成一張：
  uv run python engine/shot.py <影片資料夾> 輸出.png 8-1 12-3 17-1 ...

頁碼和審稿時說的一致（封面是 0-1）。改了某幾頁之後用它檢查，不必重看整份。
"""
import argparse
import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from PIL import Image  # noqa: E402

from browser import Browser, page as storyboard  # noqa: E402


def settled(browser, i):
    """第 i 段淡入結束後的秒數；很短的段落不超過它自己的結尾。"""
    return browser.evaluate(f"Math.min(STARTS[{i}] + .6, (STARTS[{i} + 1] || window.TOTAL) - .01)")


def main():
    ap = argparse.ArgumentParser(description="指定「頁-段」截圖拼成一張")
    ap.add_argument("video", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("wanted", nargs="+", metavar="頁-段", help="例如 8-1 12-3")
    args = ap.parse_args()
    html, out, wanted = storyboard(args.video), args.out, args.wanted
    browser, shots = Browser(), []
    try:
        browser.open(html.as_uri())
        for spec in wanted:
            page, part = map(int, spec.split("-"))
            first = browser.evaluate(f"BEATS.findIndex(b => b.scene === {page})")
            count = browser.evaluate(f"BEATS.filter(b => b.scene === {page}).length")
            if first < 0 or not 1 <= part <= count:
                raise SystemExit(f"沒有「{spec}」這一段（第 {page} 頁共 {count} 段）")
            shots.append(Image.open(io.BytesIO(browser.shot(settled(browser, first + part - 1)))).convert("RGB"))
    finally:
        browser.close()
    sheet = Image.new("RGB", (1920, 542 * ((len(shots) + 1) // 2)), "#333")
    for i, shot in enumerate(shots):
        sheet.paste(shot.resize((956, 538)), ((i % 2) * 964, (i // 2) * 542))
    out.parent.mkdir(parents=True, exist_ok=True)  # 通用方法的範例輸出到 _check\，那個資料夾不一定已經存在
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
