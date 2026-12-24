"""把配音接到畫面上：算出每一小段字幕從第幾秒開始、停多久，以及每一句音檔該放在第幾秒。

build.py 用它決定每一小段的停留時間（BEATS 的 dur）；export.py、verify.py 用它放音檔。
- 字幕和聲音同時出現：每一小段字幕在那一段聲音開始時換上，只提早 0.05 秒。
- 同一頁的兩句之間停 0.4 秒，換頁停 0.8 秒；換頁時新畫面比聲音早 0.4 秒淡入，同頁換句只早 0.1 秒。
- 封面固定秒數、沒有聲音。最後一句念完再停 2 秒。
"""
import json
from pathlib import Path

GAP_SAME, GAP_SCENE = 0.4, 0.8          # 兩句聲音之間的空白
LEAD_SAME, LEAD_SCENE = 0.10, 0.40      # 一句的第一段字幕比聲音早出現多久
LEAD_PART = 0.05                        # 同一句裡後面各段
MIN_PART = 0.5                          # 每一小段至少停多久；整句太短放不下時平均縮短
TAIL = 2.0
PUNCT = "，。；：、！？ "
TIMING = "配音時間.json"


def load_timing(video):
    path = Path(video) / TIMING
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def char_times(info):
    """每個字（不含標點）念到的時間。同一段聲音裡的字平均分配。"""
    times, pos = {}, 0
    for clause, (a, b) in zip(info["clauses"], info["voiced"]):
        letters = [i for i, ch in enumerate(clause) if ch not in PUNCT]
        for k, i in enumerate(letters):
            times[pos + i] = a + (b - a) * k / len(letters)
        pos += len(clause)
    assert "".join(info["clauses"]) == info["text"], info["text"]
    return times


def plan(beats, timing):
    """回傳 (每個 beat 的開始秒數, 每個 beat 的停留秒數, [(代號, 音檔開始秒數)], 全片秒數)。
    beats 是畫面稿的 BEATS（scene、key、cap、封面的 dur）。"""
    starts = [None] * len(beats)
    audio = []
    i, prev_scene, prev_voice_end, cursor = 0, None, None, 0.0
    while i < len(beats):
        key = beats[i]["key"]
        j = i
        while j < len(beats) and beats[j]["key"] == key:
            j += 1
        if key == "cv":
            starts[i] = cursor
            cursor += beats[i]["dur"]
            prev_scene, prev_voice_end, i = beats[i]["scene"], None, j
            continue
        info = timing[key]
        new_scene = beats[i]["scene"] != prev_scene
        lead = LEAD_SCENE if new_scene else LEAD_SAME
        voice = cursor + lead if prev_voice_end is None else prev_voice_end + (GAP_SCENE if new_scene else GAP_SAME)
        first = voice - lead if prev_voice_end is not None else cursor
        audio.append((key, voice))
        times, text, search = char_times(info), info["text"], 0
        for n, k in enumerate(range(i, j)):
            at = text.index(beats[k]["cap"], search)
            search = at + len(beats[k]["cap"])
            starts[k] = first if n == 0 else max(voice + times[at] - LEAD_PART, starts[k - 1] + MIN_PART)
        prev_voice_end = voice + info["duration"]
        step = min(MIN_PART, (prev_voice_end - first) / (j - i))
        if starts[j - 1] > prev_voice_end - step and j - i > 1:   # 前面各段的最短時間把最後一段擠到句尾之後，往前收
            natural = voice + times[at] - LEAD_PART
            starts[j - 1] = min(starts[j - 1], max(natural, prev_voice_end - step))
            for k in range(j - 2, i, -1):
                starts[k] = min(starts[k], starts[k + 1] - step)
        prev_scene, cursor = beats[i]["scene"], prev_voice_end
        i = j
    total = (prev_voice_end or cursor) + TAIL
    durs = [(starts[n + 1] if n + 1 < len(beats) else total) - s for n, s in enumerate(starts)]
    return starts, durs, audio, total


def srt(beats, starts, durs):
    def stamp(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    rows, n = [], 0
    for b, s, d in zip(beats, starts, durs):
        if not b["cap"]:
            continue
        n += 1
        rows.append(f"{n}\n{stamp(s)} --> {stamp(s + d - 0.05)}\n{b['cap']}\n")
    return "\n".join(rows)
