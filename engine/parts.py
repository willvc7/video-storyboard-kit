"""SVG 零件庫：畫圖用的積木，不是版面範本。

每一頁要怎麼構圖由那一頁要講的事決定（見 docs/通用方法.md 的「畫面設計」）。
這裡只提供：文字、框、箭頭、圖示、訊息框、終端機視窗、截圖裁切、高亮與淡入的包裝。
座標都是 1920×1080 畫布；內容區大約 x 96–1824、y 186–900，下方 956 起是字幕。
"""
import base64
import html
import re
from pathlib import Path

# 場景檔習慣從 parts 一起取用顏色，所以本檔沒用到的也保留匯入
from brand import AI, BAD, CODE, DATA, HUMAN, INK, LINE, MARK, MONO, SUB  # noqa: F401

HEADS = []  # 每一幕的段落名、標題、顏色；位置由版型決定


def heading(tag, title, color):
    """每一幕開頭呼叫一次，登記段落名和標題。回傳空字串，方便 out = heading(...)。"""
    HEADS.append(dict(tag=tag, title=title, color=color))
    return ""


# ---------- 基本零件 ----------
def T(x, y, text, size=28, color=INK, weight=400, anchor="start", mono=False):
    family = f" {MONO}" if mono else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}"{family}>'
            f"{html.escape(text)}</text>")


def R(x, y, w, h, fill="#fff", stroke="none", rx=18, sw=2, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'


def card(x, y, w, h, color=LINE, sw=2):
    return R(x, y, w, h, stroke=color, sw=sw, extra='filter="url(#soft)"')


def G(body, at=None, on=None):
    """at＝這句字幕（只能一個代號）出現時淡入並留著；on＝只在這幾句（空格分隔）亮著，其他時候淡出。"""
    attrs = (f' data-at="{at}"' if at else "") + (f' data-on="{" ".join(on.split())}"' if on else "")
    return f"<g{attrs}>{body}</g>"


def mark(x, y, w, h, on, rx=18):
    """黃色高亮，只在指定的句子淡入淡出，不閃。"""
    return G(R(x, y, w, h, fill=MARK, rx=rx, extra='fill-opacity=".45"'), on=on)


def arrow(x1, y1, x2, y2, color=SUB, width=3, dash=False):
    """color 只能是 SUB、BAD、CODE、AI（build.py 只替這四色定義了箭頭）。"""
    if color not in (SUB, BAD, CODE, AI):
        raise SystemExit(f"arrow() 的顏色只能是 SUB、BAD、CODE、AI，收到 {color}")
    d = ' stroke-dasharray="10 8"' if dash else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{d} '
            f'marker-end="url(#head-{color[1:]})"/>')


def chip(x, y, text, color, size=26, at=None):
    w = sum(size if ord(c) > 127 else size * .58 for c in text) + 40
    body = R(x, y, w, size + 24, fill=color, rx=(size + 24) / 2) + T(x + w / 2, y + size + 6, text, size, "#fff", 700, "middle")
    return G(body, at=at) if at else body


# ---------- 圖示 ----------
def robot(cx, cy, color, s=1.0):
    return (f'<g transform="translate({cx} {cy}) scale({s})">'
            f'<line x1="0" y1="-78" x2="0" y2="-58" stroke="{color}" stroke-width="6"/><circle cx="0" cy="-86" r="10" fill="{color}"/>'
            f'<rect x="-70" y="-60" width="140" height="104" rx="34" fill="{color}"/>'
            f'<rect x="-52" y="-42" width="104" height="68" rx="22" fill="#fff"/>'
            f'<circle cx="-22" cy="-12" r="11" fill="{color}"/><circle cx="22" cy="-12" r="11" fill="{color}"/>'
            f'<path d="M-20 10 Q0 22 20 10" stroke="{color}" stroke-width="5" fill="none" stroke-linecap="round"/>'
            f'<rect x="-84" y="-28" width="12" height="40" rx="6" fill="{color}"/><rect x="72" y="-28" width="12" height="40" rx="6" fill="{color}"/>'
            f'<rect x="-46" y="52" width="92" height="46" rx="18" fill="{color}" opacity=".55"/></g>')


def person(cx, cy, color, s=1.0):
    return (f'<g transform="translate({cx} {cy}) scale({s})"><circle cx="0" cy="-30" r="30" fill="{color}"/>'
            f'<path d="M-52 52 Q-52 6 0 6 Q52 6 52 52 Z" fill="{color}"/></g>')


def shield(cx, cy, color, s=1.0, sign="check"):
    inner = ("M-20 -4 L-6 12 L22 -20" if sign == "check" else "M-18 -18 L18 18 M18 -18 L-18 18")
    return (f'<g transform="translate({cx} {cy}) scale({s})"><path d="M0 -52 L46 -34 V6 C46 32 26 48 0 58 C-26 48 -46 32 -46 6 V-34 Z" '
            f'fill="{color}"/><path d="{inner}" stroke="#fff" stroke-width="10" fill="none" stroke-linecap="round"/></g>')


def database(cx, cy, color, s=1.0):
    return (f'<g transform="translate({cx} {cy}) scale({s})" fill="{color}"><path d="M-40 -30 V30 C-40 46 40 46 40 30 V-30 Z"/>'
            f'<ellipse cx="0" cy="-30" rx="40" ry="15" fill="{color}" stroke="#fff" stroke-width="4"/>'
            f'<path d="M-40 0 C-40 16 40 16 40 0" stroke="#fff" stroke-width="4" fill="none"/></g>')


def server(cx, cy, color, s=1.0):
    rows = "".join(f'<rect x="-40" y="{y}" width="80" height="26" rx="6"/><circle cx="24" cy="{y + 13}" r="5" fill="#fff"/>'
                   for y in (-43, -13, 17))
    return f'<g transform="translate({cx} {cy}) scale({s})" fill="{color}">{rows}</g>'


def sheet_icon(cx, cy, color, s=1.0):
    return (f'<g transform="translate({cx} {cy}) scale({s})"><rect x="-38" y="-46" width="76" height="92" rx="8" fill="{color}"/>'
            f'<path d="M-22 -18 H22 M-22 2 H22 M-22 22 H22 M-2 -28 V32" stroke="#fff" stroke-width="5"/></g>')


def bell(x, y, s=1.0):
    """告警標記：紅圓加驚嘆號。"""
    return (f'<g transform="translate({x} {y}) scale({s})"><circle r="40" fill="{BAD}"/>'
            + T(0, 17, "!", 50, "#fff", 700, "middle") + "</g>")


# ---------- 組合零件 ----------
def bubble(x, y, w, h, color, tail_x):
    """對話框，尾巴朝下指向 tail_x。裡面的文字自己加。"""
    return (f'<path d="M{tail_x - 26} {y + h - 2} L{tail_x} {y + h + 44} L{tail_x + 26} {y + h - 2} Z" fill="#fff" stroke="{color}" stroke-width="3"/>'
            + card(x, y, w, h, color, 3) + f'<rect x="{tail_x - 23}" y="{y + h - 5}" width="46" height="7" fill="#fff"/>')


def window(x, y, w, h, title):
    """深色終端機視窗外框（內容高 h）。裡面放截圖或文字。"""
    out = R(x, y, w, h + 56, fill="#0c0c0c", rx=16, extra='filter="url(#soft)"') + R(x, y, w, 56, fill="#2b2f38", rx=16)
    out += R(x, y + 40, w, 16, fill="#2b2f38", rx=0)
    for i, color in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        out += f'<circle cx="{x + 30 + i * 30}" cy="{y + 28}" r="9" fill="{color}"/>'
    return out + T(x + w / 2, y + 36, title, 22, "#cbd2e0", anchor="middle")


# ---------- 截圖 ----------
def image(path):
    return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()


def png_size(path):
    data = Path(path).read_bytes()[16:24]
    return int.from_bytes(data[:4], "big"), int.from_bytes(data[4:], "big")


def crop(x, y, w, path, size, box):
    """把截圖 path（原尺寸 size）的 box=(x, y, 寬, 高) 範圍，放到畫布 (x, y)，寬 w。"""
    (iw, ih), (bx, by, bw, bh) = size, box
    return (f'<svg x="{x}" y="{y}" width="{w}" height="{w * bh / bw}" viewBox="{bx} {by} {bw} {bh}">'
            f'<image href="{image(path)}" width="{iw}" height="{ih}"/></svg>')


# ---------- 文字斷行 ----------
def wrap(text, width):
    """依字寬斷行；英數字詞不拆開，標點不放行首。width 以全形字為單位。
    同一種欄位的每一列都用同一個 width，避免有一列突然換行。"""
    atoms = re.findall(r"[A-Za-z0-9_./>-]+|.", text)
    merged = []
    for a in atoms:
        if merged and a in "，。、；：）」…":
            merged[-1] += a
        else:
            merged.append(a)
    def size(s):
        return sum(1 if ord(c) > 127 else .55 for c in s)

    lines = [""]
    for a in merged:
        if lines[-1] and size(lines[-1] + a) > width:
            lines.append("")
        lines[-1] += a
    return [s.strip() for s in lines if s.strip()]


def para(x, y, text, width, size=26, color=None, weight=400, gap=1.5):
    return "".join(T(x, y + n * size * gap, line, size, color or INK, weight) for n, line in enumerate(wrap(text, width)))
