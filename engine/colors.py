"""核對品牌檔的顏色：對白底的對比、三種色盲下角色色是否分得開，並提出只降低明度的調整版。結果印在畫面上，不寫檔案。

  uv run python engine/colors.py [品牌資料夾]      沒指定時和建置用同一個規則

不會改 brand.py；要不要採用調整版由品牌擁有者決定。

方法與限制：
- 對比用 WCAG 公式。一般文字建議 4.5 以上，大字（粗體約 24px 以上）與圖形 3 以上。
- 色盲模擬用 Machado、Oliveira、Fernandes（2009）的矩陣，在線性 RGB 做轉換，嚴重度 1.0。
  數值和 colour-science 套件收錄的資料一致；模擬結果當作參考。
- 「分得開」用 CIE76 色差 ΔE 衡量，門檻 20 是經驗值，不是標準。
- 角色同時有形狀（機器人、盾牌、人）和文字標籤，顏色不是唯一的辨識線索，所以混淆的影響有限。
"""
import colorsys
import importlib.util
import sys
from itertools import combinations
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import default_identity  # noqa: E402  與建置選品牌的規則一致

HIGHLIGHT_OPACITY = .45  # 高亮底（MARK）疊在白底上的不透明度，要和 parts.mark 一致
ROLE_NAMES = ("AI", "CODE", "HUMAN", "BAD", "DATA")
CVD = {
    "紅色弱（protan）": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    "綠色弱（deutan）": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    "藍色弱（tritan）": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]],
}


def rgb(h):
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def hexa(c):
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02x}" for v in c)


def linear(c):
    return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]


def gamma(c):
    return [12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055 for v in c]


def luminance(h):
    r, g, b = linear(rgb(h))
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b="#ffffff"):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def simulate(h, matrix):
    lin = linear(rgb(h))
    return hexa(gamma([max(0, min(1, sum(m * v for m, v in zip(row, lin)))) for row in matrix]))


def lab(h):
    r, g, b = linear(rgb(h))
    x, y, z = (.4124 * r + .3576 * g + .1805 * b) / .95047, .2126 * r + .7152 * g + .0722 * b, (.0193 * r + .1192 * g + .9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116

    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def delta_e(a, b):
    return sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))) ** .5


def darken_to(h, target=4.5):
    """保持色相與飽和度，只降低明度，直到對白底的對比達標。"""
    hue, light, sat = colorsys.rgb_to_hls(*rgb(h))
    while contrast(hexa(colorsys.hls_to_rgb(hue, light, sat))) < target and light > 0:
        light -= .005
    return hexa(colorsys.hls_to_rgb(hue, light, sat))


def confusable(palette, threshold=20):
    found = []
    for mode, matrix in [("正常", None), *CVD.items()]:
        shown = {n: (simulate(c, matrix) if matrix else c) for n, c in palette.items()}
        found += [(mode, a, b, delta_e(shown[a], shown[b])) for a, b in combinations(shown, 2) if delta_e(shown[a], shown[b]) < threshold]
    return found


def load_brand(identity):
    spec = importlib.util.spec_from_file_location("brand_to_check", identity / "brand.py")
    brand = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(brand)
    return brand


def on_white(mark, opacity=HIGHLIGHT_OPACITY):
    """高亮色 mark 以 opacity 疊在白底上實際看到的顏色。"""
    return hexa([1 * (1 - opacity) + v * opacity for v in rgb(mark)])


def report(current, mark):
    highlight = on_white(mark)
    candidate = {n: (darken_to(c) if contrast(c) < 4.5 else c) for n, c in current.items()}
    lines = ["對比（對白底；一般文字建議 4.5 以上，大字與圖形 3 以上）", "",
             f"{'色':<6}{'現行':<9}{'對比':>6}{'對高亮底':>9}   {'調整版':<9}{'對比':>6}{'對高亮底':>9}"]
    for n in current:
        c, k = current[n], candidate[n]
        lines.append(f"{n:<6}{c:<9}{contrast(c):>6.2f}{contrast(c, highlight):>9.2f}   {k:<9}{contrast(k):>6.2f}{contrast(k, highlight):>9.2f}")
    changed = [n for n in current if candidate[n] != current[n]]
    lines += ["", f"調整版只改：{', '.join(changed) or '沒有需要改的'}（只降低明度到對白底 4.5，色相與飽和度不變）"]
    for name, palette in (("現行", current), ("調整版", candidate)):
        lines += ["", f"色盲下容易混淆的組合（{name}，ΔE < 20）"]
        lines += [f"  {mode}：{a} 和 {b}，ΔE {d:.1f}" for mode, a, b, d in confusable(palette)] or ["  沒有"]
    return "\n".join(lines)


def main():
    identity = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else default_identity().resolve()
    brand = load_brand(identity)
    print(f"檢查 {identity / 'brand.py'}\n")
    print(report({n: getattr(brand, n) for n in ROLE_NAMES}, brand.MARK))


if __name__ == "__main__":
    main()
