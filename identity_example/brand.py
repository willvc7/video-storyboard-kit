"""中性範例品牌：讓引擎和測試在沒有個人品牌時也能跑，也示範一份品牌檔要提供什麼。

換成自己的品牌時，複製這份、改值，並用 --identity 指向它。介面見 docs/品牌介面.md。
"""

INK, SUB, LINE = "#1d2433", "#697186", "#dcdfe6"
AI, CODE, HUMAN = "#2877c7", "#0f8576", "#b56016"  # 角色色：AI、程式、人（對白底對比都在 4.5 以上）
DATA, BAD, MARK = "#64748b", "#c22f3d", "#ffd768"   # 資料、錯誤、高亮
MAIN = "#2f3b4c"  # 主色，只用在外框、署名、標誌和片尾網址
BACKGROUND = "#ffffff"
TAGLINE = "你的定位句"
HOME = "github.com/your-account"
MONO = 'font-family="Cascadia Mono,Consolas,monospace"'


def logo(fg=MAIN, bg="#fff"):
    """200×200 範圍內、水平中心 x=100 的簡單圖形（圓角方塊加圓點）。"""
    return (f'<rect x="40" y="30" width="120" height="120" rx="28" fill="{fg}"/>'
            f'<circle cx="100" cy="90" r="26" fill="{bg}"/><circle cx="100" cy="90" r="10" fill="{fg}"/>')
