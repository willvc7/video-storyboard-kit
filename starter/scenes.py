"""這支影片的每一幕畫面，加上 SCENES 清單。

封面和片尾用引擎的 standard.cover / standard.ending，不用重寫。中間的頁每次依內容重新設計；
example 只是為了讓 starter 能跑、示範 data-at（出現）和 mark（高亮）怎麼用，請整頁刪掉重寫，不要在它上面改。
零件（機器人、箭頭、對話框、終端機視窗…）在 engine/parts.py，那是積木，不是版面。
"""
import brand
import parts as p
from standard import cover, ending


def example():
    out = p.heading("示範", "整頁重寫", brand.INK)
    out += p.card(300, 300, 400, 260, brand.AI, 3) + p.mark(300, 300, 400, 260, "1")
    out += p.robot(500, 400, brand.AI, .9) + p.T(500, 530, "元件", 32, brand.INK, 700, "middle")
    out += p.G(p.arrow(720, 430, 1100, 430) + p.card(1120, 300, 400, 260, brand.HUMAN, 3)
               + p.person(1320, 410, brand.HUMAN, .9) + p.T(1320, 530, "人", 32, brand.INK, 700, "middle"), at="2")
    return out


# 每一幕＝(畫面函式, 這一幕用到的字幕代號)。封面固定第一幕、代號 cv；片尾固定最後一幕。
SCENES = [
    (cover, ["cv"]),
    (example, ["1", "2"]),
    (ending, ["z1", "z2"]),
]

# 選用：這些代號的旁白照念、時間照算，但不顯示字幕（例如整頁只有一兩句大字，字幕只是重複）。
# NOCAP = {"1"}
