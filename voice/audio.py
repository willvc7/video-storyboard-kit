"""聲音後處理：修剪、只放慢、接成整句、降噪、掃怪聲。純函式，不管檔案放哪。"""
import hashlib
import re
import subprocess

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.signal import butter, istft, sosfiltfilt, stft

SR, N = 22050, 1024
TARGET = 4.8      # 每秒幾個字，超過不少才放慢（錄音者的中位數）
PAUSE = {'，': 0.25, '；': 0.35, '。': 0.45, '！': 0.45, '？': 0.45}   # 停頓秒數
FLOOR_DB, OVER = -9, 1.0                                             # 降噪強度「弱」
HP = butter(4, 70, "highpass", fs=SR, output="sos")


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def save(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s16le", str(path)],
                   input=np.clip(x, -1, 1).astype(np.float32).tobytes(), check=True)


def fingerprint(x):
    return hashlib.sha1(np.asarray(x, dtype=np.float32).tobytes()).hexdigest()


def trim(x):
    # 模型輸出的前後常帶一段底噪（比最大聲低約 30 dB），門檻要高過它，否則停頓會變很長
    hop = SR // 100
    rms = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(1))
    loud = (rms > rms.max() * 0.08).astype(int)                              # 約 -22 dB
    on = np.where(np.convolve(loud, np.ones(10, int))[9:] >= 4)[0]           # 從這格往後 10 格
    off = np.where(np.convolve(loud, np.ones(10, int))[: len(loud)] >= 4)[0]  # 從這格往前 10 格
    if len(on) == 0:
        raise ValueError("片段沒有聲音")
    a = max(0, on[0] * hop - int(0.08 * SR))
    b = min(len(x), (off[-1] + 1) * hop + int(0.12 * SR))                    # 多留一點給尾音
    y = x[a:b].copy()
    head, tail = min(int(0.02 * SR), len(y) // 2), min(int(0.06 * SR), len(y) // 2)
    y[:head] *= np.linspace(0, 1, head)
    y[-tail:] *= np.linspace(1, 0, tail)
    return y


def slow_down(y, text):
    count = len(re.findall(r'[\u4e00-\u9fff]', text)) + 2 * len(re.findall(r'[A-Za-z]+', text)) + len(re.findall(r'\d', text))
    rate = count / max(len(y) / SR - 0.20, 0.1)
    tempo = min(1.0, max(0.8, TARGET / rate))   # 只放慢，不加快
    if tempo > 0.92:
        return y
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                          "-filter:a", f"atempo={tempo:.3f}", "-f", "f32le", "-"],
                         input=y.tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def join(clips, clauses):
    """各小段修剪、放慢後接起來，中間插入完全靜音的停頓（排時間時靠它找分界）。"""
    parts = []
    for j, (x, clause) in enumerate(zip(clips, clauses), 1):
        parts.append(slow_down(trim(x), clause))
        if j < len(clauses):
            parts.append(np.zeros(int((PAUSE.get(clause[-1], 0.25) - 0.20) * SR), dtype=np.float32))
    return np.concatenate(parts)


def noise_profile(clips):
    """每個原始片段開頭那段還沒開口的聲音就是純底噪。回傳 (頻譜, 取到幾格)。"""
    frames = []
    for x in clips:
        x = sosfiltfilt(HP, x)
        n = len(x) // N * N
        f = x[:n].reshape(-1, N)
        rms = np.sqrt((f ** 2).mean(1))
        quiet = rms < rms.max() * 10 ** (-26 / 20)
        for k in range(len(f)):
            if not quiet[k]:
                break
            if rms[k] > 1e-5:
                frames.append(f[k])
    if not frames:
        return None, 0
    z = np.fft.rfft(np.array(frames) * np.hanning(N), axis=1) / np.hanning(N).sum()
    return (np.abs(z) ** 2).mean(0), len(frames)


def denoise(x, profile):
    if profile is None:
        return x
    y = sosfiltfilt(HP, x)
    _, _, z = stft(y, SR, nperseg=N, noverlap=N * 3 // 4)
    power = np.abs(z) ** 2
    gmin = 10 ** (FLOOR_DB / 20)
    gain = np.sqrt(np.clip(1 - OVER * profile[:, None] / (power + 1e-12), gmin ** 2, 1))
    gain = uniform_filter(gain, size=(3, 5))
    _, out = istft(z * gain, SR, nperseg=N, noverlap=N * 3 // 4)
    out = out[: len(x)]
    out[x == 0] = 0                                  # 插入的停頓維持全靜音
    return out


def problems(x):
    """回傳這個原始片段的可疑處：尾音被切、說完停一下又多出一段聲音。"""
    hop = SR // 50
    r = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(1))
    found = []
    if 20 * np.log10(r[-2:].max() / r.max() + 1e-9) > -20:
        found.append("尾音可能被切掉")
    merged, i, loud = [], 0, r > r.max() * 10 ** (-24 / 20)
    while i < len(loud):
        if not loud[i]:
            i += 1
            continue
        j = i
        while j < len(loud) and loud[j]:
            j += 1
        if merged and (i - merged[-1][1]) * 0.02 < 0.25:    # 句內自然的小停頓不算
            merged[-1][1] = j
        else:
            merged.append([i, j])
        i = j
    merged = [m for m in merged if (m[1] - m[0]) * 0.02 >= 0.08]
    for prev, cur in zip(merged, merged[1:]):
        gap, dur = (cur[0] - prev[1]) * 0.02, (cur[1] - cur[0]) * 0.02
        if gap >= 0.45 and dur >= 0.25:
            found.append(f"停 {gap:.1f} 秒後又多出 {dur:.1f} 秒聲音")
            break
    return found
