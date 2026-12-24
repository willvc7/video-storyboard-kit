"""用右鍵從頭翻到尾、再按一次左鍵，確認每一段都到得了、沒有 JS 錯誤，並檢查字幕沒有問號以外的標點。
  uv run python engine/keys.py <影片資料夾>
沒到最後一段、頁面有 JS 錯誤、或有多餘標點時，以非零狀態結束。
"""
import argparse
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
from browser import Browser, page as storyboard  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="用鍵盤從頭翻到尾，檢查每段到得了、沒有錯誤和多餘標點")
    ap.add_argument("video", type=Path)
    html = storyboard(ap.parse_args().video)
    browser = Browser()
    try:
        # 頁面載入前就掛上錯誤記錄，按鍵事件裡的錯誤才收得到
        browser.call("Page.addScriptToEvaluateOnNewDocument",
                     source="window.__errors = []; addEventListener('error', e => __errors.push(e.message));")
        browser.open(html.as_uri())

        def press(key):
            return browser.evaluate(f"dispatchEvent(new KeyboardEvent('keydown', {{key: '{key}'}}))")

        total = browser.evaluate("BEATS.length")
        for _ in range(total - 1):
            press("ArrowRight")
        time.sleep(1)
        last = browser.evaluate("location.hash")
        print("末段", last, browser.evaluate("document.querySelector('.no').textContent"),
              browser.evaluate("document.querySelector('#cap text').textContent"))
        press("ArrowLeft")
        time.sleep(1)
        print("退一段", browser.evaluate("location.hash"))
        odd = browser.evaluate("BEATS.map(b => b.cap).filter(c => /[，。；：、！「」（）,.;:!]/.test(c.replace(/\\d[.]\\d/g, '')))")
        print("含標點的字幕", odd)
        errors = browser.evaluate("window.__errors")
        print("JS 錯誤", errors)
    finally:
        browser.close()
    reached = last == f"#{total}"
    if not reached:
        print(f"沒有走到最後一段：停在 {last}，應該是 #{total}")
    return 1 if odd or errors or not reached else 0


if __name__ == "__main__":
    sys.exit(main())
