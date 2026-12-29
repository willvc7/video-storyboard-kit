"""影片平台的縮圖：把 scenes.py 的 thumbnail() 畫成 <影片>/輸出/縮圖.jpg（1280×720）。

  uv run python engine/thumbnail.py <影片資料夾> [--identity <品牌資料夾>]

thumbnail() 回傳 1920×1080 的 SVG，可以用 standard.thumbnail(大字, 右邊的圖)。
另存 _check/縮圖_實際大小.png：影片列表裡大約就是這麼小，看得懂才算過。
會停下來的情況：字太小、文字超出畫面、文字落在右下角（平台會在那裡疊影片長度）、檔案超過 2 MB。
"""
import argparse
import base64
import io
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from PIL import Image  # noqa: E402

from browser import Browser  # noqa: E402
from build import ENGINE, arrow_markers, default_identity  # noqa: E402

MIN_TEXT = 52                      # 縮到 320 寬時約 9 像素，再小就看不清楚
BADGE = (1600, 940)                # 右下角從這裡開始留空
MAX_BYTES = 2_000_000
NAME = "縮圖.jpg"

PAGE = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<style>*{margin:0}body{overflow:hidden}svg{display:block;font-family:"Microsoft JhengHei UI",sans-serif}</style>
<svg width="1920" height="1080" viewBox="0 0 1920 1080"><defs>
<filter id="soft" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#1d2433" flood-opacity=".10"/></filter>
__MARKERS__</defs><rect width="1920" height="1080" fill="__PAPER__"/>__BODY__</svg></html>"""

TEXTS = """[...document.querySelectorAll('svg text')].map(n => { const b = n.getBoundingClientRect(), m = n.getScreenCTM();
  return {text: n.textContent, size: parseFloat(getComputedStyle(n).fontSize) * Math.hypot(m.b, m.d), box: [b.left, b.top, b.right, b.bottom]} })"""


def problems(texts):
    found = []
    for t in texts:
        left, top, right, bottom = t["box"]
        if t["size"] < MIN_TEXT:
            found.append(f"「{t['text']}」字太小（{t['size']:.0f}，至少 {MIN_TEXT}）")
        if left < 0 or top < 0 or right > 1920 or bottom > 1080:
            found.append(f"「{t['text']}」超出畫面")
        if right > BADGE[0] and bottom > BADGE[1]:
            found.append(f"「{t['text']}」會被右下角的影片長度蓋住")
    return found


def render(body, brand):
    """回傳 (1920×1080 的圖, 每段文字的大小和位置)。"""
    page = PAGE.replace("__MARKERS__", arrow_markers(brand)).replace("__PAPER__", brand.BACKGROUND).replace("__BODY__", body)
    with tempfile.TemporaryDirectory(prefix="thumbnail_") as folder:
        path = Path(folder) / "page.html"
        path.write_text(page, encoding="utf-8")
        browser = Browser()
        try:
            browser.open(path.as_uri(), ready="document.fonts.status === 'loaded'")
            shot = base64.b64decode(browser.call("Page.captureScreenshot", format="png")["data"])
            return Image.open(io.BytesIO(shot)).convert("RGB"), browser.evaluate(TEXTS)
        finally:
            browser.close()


def main():
    ap = argparse.ArgumentParser(description="畫出影片平台的縮圖")
    ap.add_argument("video", type=Path)
    ap.add_argument("--identity", type=Path)
    args = ap.parse_args()
    video, identity = args.video.resolve(), (args.identity or default_identity()).resolve()
    for folder in (ENGINE, identity, video):       # 和 build.py 相同：影片資料夾優先，其次品牌，最後引擎
        sys.path.insert(0, str(folder))
    import brand
    import scenes

    if not hasattr(scenes, "thumbnail"):
        raise SystemExit("scenes.py 還沒有 thumbnail()，寫法見 starter/scenes.py")
    image, texts = render(scenes.thumbnail(), brand)
    small = Image.new("RGB", (540, 200), "#fff")
    small.paste(image.resize((320, 180), Image.LANCZOS), (10, 10))
    small.paste(image.resize((168, 94), Image.LANCZOS), (350, 10))
    preview = video / "_check" / "縮圖_實際大小.png"
    preview.parent.mkdir(exist_ok=True)
    small.save(preview)
    found = problems(texts)
    if found:
        raise SystemExit("縮圖沒有輸出：\n" + "\n".join(found))
    out = video / "輸出" / NAME
    out.parent.mkdir(exist_ok=True)
    data = io.BytesIO()
    image.resize((1280, 720), Image.LANCZOS).save(data, "JPEG", quality=93, subsampling=0)
    if data.tell() > MAX_BYTES:
        raise SystemExit(f"縮圖 {data.tell() / 1e6:.1f} MB，超過 2 MB")
    out.write_bytes(data.getvalue())
    print(out, f"{data.tell() / 1000:.0f} KB")
    print("實際大小預覽", preview)


if __name__ == "__main__":
    main()
