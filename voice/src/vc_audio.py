# 片段檢查：模型有時最後一個字沒念完就停，量結尾音量來抓；整段沒有聲音也要重念。
import subprocess

import numpy as np

LIMIT = -20   # 最後 0.04 秒的音量比全段最大聲低不到 20 dB，就當作尾音被切掉
SILENT = float('inf')   # 整段沒有聲音：一定大於 LIMIT，也比任何有聲音的結果差

# 重念時依序嘗試 (亂數加多少, 忽略幾次「結束」)，念完整就停
ATTEMPTS = [(0, 0), (0, 6), (0, 15), (100, 0), (100, 10), (200, 10)]


def end_level(path):
    """結尾比全段最大聲低幾 dB（負數）；沒有聲音回傳 SILENT。"""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '22050', '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    rms = np.sqrt((x[: len(x) // 441 * 441].reshape(-1, 441) ** 2).mean(1))
    if len(rms) == 0 or rms.max() < 1e-4:
        return SILENT
    return 20 * np.log10(rms[-2:].max() / rms.max() + 1e-9)
