"""封面與片尾：每支影片共用，只換專案名、說明、網址。兩頁都沒有頁首和頁尾；封面沒有頁碼，片尾只在審稿版有。

標誌用 brand.logo()，畫在 200×200 的範圍內、水平中心在 x=100；這裡放大 2.4 倍置中。
"""
import brand
import parts as p
import project

LOGO = f'<g transform="translate(720 150) scale(2.4)">{brand.logo(bg=brand.BACKGROUND)}</g>'


def cover():
    """第 0 頁，沒有字幕、停 3 秒。字幕代號固定是 cv。"""
    out = p.heading("封面", project.NAME, brand.INK)
    p.HEADS[-1].update(outro=True, cover=True)
    return out + LOGO + (p.T(960, 640, project.NAME, 76, brand.INK, 700, "middle", mono=True)
                         + p.T(960, 760, project.SUBTITLE, 48, brand.SUB, 400, "middle"))


def ending(url_at="z2"):
    """最後一頁：標誌、定位句、完整網址。網址在 url_at 這句字幕時淡入。"""
    out = p.heading("結語", "", brand.INK)
    p.HEADS[-1]["outro"] = True
    return out + LOGO + p.T(960, 640, brand.TAGLINE, 72, brand.INK, 700, "middle") + p.G(
        p.T(960, 780, project.URL, 40, brand.MAIN, 700, "middle", mono=True), at=url_at)
