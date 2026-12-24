"""用本機 Edge（headless）開 storyboard.html、跳到指定秒數、截圖。

b = Browser()；b.call(CDP 指令, **參數)；b.evaluate(JS 運算式)；b.shot(秒) 回傳 JPEG bytes；b.close()
輸出影片用 export.py。
"""
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

EDGE = next((p for p in (
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / r"Microsoft\Edge\Application\msedge.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / r"Microsoft\Edge\Application\msedge.exe",
) if p.exists()), None)


def page(video):
    """影片資料夾的 storyboard.html；還沒建置就直接說。"""
    path = Path(video).resolve() / "storyboard.html"
    if not path.exists():
        raise SystemExit(f"找不到 {path}，先跑 build.py")
    return path


class Browser:
    def __init__(self):
        if EDGE is None:
            raise SystemExit("找不到 Microsoft Edge，請先安裝")
        self.profile = Path(tempfile.mkdtemp(prefix="edge_"))
        self.process = subprocess.Popen(
            [str(EDGE), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}", "--no-first-run",
             "--disable-extensions", "--hide-scrollbars", "--force-device-scale-factor=1", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = self.profile / "DevToolsActivePort"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        pages = []
        for _ in range(100):
            time.sleep(0.2)
            if port_file.exists():
                port = port_file.read_text().split()[0]
                pages = [t for t in json.load(opener.open(f"http://127.0.0.1:{port}/json")) if t["type"] == "page"]
                if pages:
                    break
        if not pages:
            self.close()
            raise RuntimeError("Edge 在 20 秒內沒有準備好")
        try:
            self.ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], suppress_origin=True, timeout=60)
            self.number = 0
            self.call("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
            self.call("Page.enable")
        except Exception:
            self.close()
            raise

    def open(self, url, ready="typeof window.seek === 'function'", timeout=30):
        """開網頁並等到 ready 這個 JS 條件成立（預設是畫面稿的 seek 可用），機器忙時不會因為固定等待太短而出錯。"""
        self.call("Page.navigate", url=url)
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(.3)
            try:
                if self.evaluate(f"document.readyState === 'complete' && ({ready})"):
                    return
            except RuntimeError:
                pass  # 頁面還在切換，執行環境暫時不存在
        raise TimeoutError(f"{url} 在 {timeout} 秒內沒有準備好")

    def call(self, method, **params):
        self.number += 1
        self.ws.send(json.dumps(dict(id=self.number, method=method, params=params)))
        while True:
            reply = json.loads(self.ws.recv())
            if reply.get("id") == self.number:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def shot(self, t):
        self.evaluate(f"seek({t:.4f})")
        return base64.b64decode(self.call("Page.captureScreenshot", format="jpeg", quality=95)["data"])

    def close(self):
        try:
            self.call("Browser.close")
            self.process.wait(10)
        except Exception:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True)
        time.sleep(1)
        shutil.rmtree(self.profile, ignore_errors=True)
