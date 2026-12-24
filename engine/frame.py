"""預設外框版型：用品牌的顏色和標誌組出每頁共用的頁首、左下署名、頁碼和上下兩條線。畫布 1920×1080。

品牌檔（brand.py）若自己定義了 TEMPLATES 就用它的，否則用這裡的預設。
外框的 class 由 build.py 的頁面填入：
  tag 段落名、title 單行標題、no 頁碼、project 專案名、home 左下角帳號；
  accent 的填色跟著 heading() 給的顏色（預設外框沒用到）。
頁首 .top、左下署名 .foot、上下兩條線 .bar；封面和片尾整組不顯示。
"""


def text(cls, x, y, size, color, weight=400, anchor="start", extra=""):
    return f'<text class="{cls}" x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}" {extra}></text>'


def template(name, svg, content="", capx=960):
    """content 是內容區的位移與縮放（SVG transform），capx 是字幕中心。"""
    return dict(name=name, svg=svg, content=content, capx=capx)


def default_templates(brand):
    mono = brand.MONO
    footer_logo = f'<g transform="translate(92.5 993) scale(.25)">{brand.logo(bg=brand.BACKGROUND)}</g>'
    svg = (
        # 章節名在標題上方；右上角專案名；左下角標誌和帳號；右下頁碼；上下各一條線，深色段在對角
        '<g class="top">' + text("tag", 96, 76, 24, brand.SUB, 700) + text("title", 96, 128, 44, brand.INK, 700)
        + text("project", 1824, 80, 24, brand.SUB, 700, "end", mono)
        + f'<rect x="96" y="162" width="1728" height="2" fill="{brand.LINE}"/></g>'
        + f'<g class="foot">{footer_logo}' + text("home", 150, 1026, 24, brand.MAIN, 400, "start", mono) + "</g>"
        + text("no", 1824, 1026, 34, brand.INK, 700, "end", mono)
        + f'<g class="bar"><rect width="1920" height="10" fill="{brand.LINE}"/><rect fill="{brand.MAIN}" x="1600" width="320" height="10"/></g>'
        + f'<g class="bar"><rect y="1070" width="1920" height="10" fill="{brand.LINE}"/><rect fill="{brand.MAIN}" y="1070" width="320" height="10"/></g>'
    )
    return [template("預設外框", svg)]
