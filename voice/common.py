"""各工具共用：讀字幕稿、CSV、改寫表。字幕稿的代號規則只在 read_script 一處。"""
import csv
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from vc_clauses import split_clauses  # noqa: E402  合成、接合、排時間都用這一份分段規則

__all__ = ["split_clauses", "read_script", "read_csv", "write_csv", "rewrite"]


def read_script(video):
    """字幕稿.md -> {代號: 句子}，順序照稿子。代號重複、用了大寫字母或寫法不對就停下來。"""
    text = (Path(video) / "字幕稿.md").read_text(encoding="utf-8-sig")
    lines, wrong = [], []
    for n, line in enumerate(text.split("\n"), 1):
        if found := re.match(r"([A-Za-z]?\d+)\. +(\S.*)", line):
            lines.append(found.groups())
        elif re.match(r"\s*[A-Za-z]{0,2}\d+\s*[.．、:：)）](?!\d)", line):     # 像代號但寫法不對；3.5、10:30 不算
            wrong.append(f"第 {n} 行「{line.strip()[:20]}」")
    if wrong:     # 不停下來的話，這句會直接消失
        raise SystemExit(f"字幕稿的代號寫法不對：{'、'.join(wrong)}。要從行首寫成「1. 句子」或「a1. 句子」；如果是說明文字，行首加「- 」")
    codes = [c for c, _ in lines]
    upper = [c for c in codes if c != c.lower()]
    if upper:     # 音檔以代號命名，Windows 檔名不分大小寫，A1 和 a1 會互相覆蓋
        raise SystemExit(f"字幕稿的代號要用小寫字母：{', '.join(upper)}")
    repeated = sorted({c for c in codes if codes.count(c) > 1})
    if repeated:  # 後面那句會蓋掉前面那句，而且畫面分不出是哪一句
        raise SystemExit(f"字幕稿的代號重複：{', '.join(repeated)}")
    return {c: s.strip() for c, s in lines}


def read_csv(path):
    data = Path(path).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp950")     # Excel 另存 CSV 常用的中文編碼
    return list(csv.DictReader(io.StringIO(text)))


def write_csv(path, header, rows):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def rewrite(video, text):
    """套用影片資料夾的 改寫.csv（沒有就原樣）。整列空白略過。"""
    table = Path(video) / "改寫.csv"
    if table.exists():
        for n, row in enumerate(read_csv(table), 2):     # 第 1 列是欄位名稱
            if not any(row.values()):
                continue
            if not row.get("原字") or row.get("寫成") is None:
                raise SystemExit(f"{table} 第 {n} 列要有「原字」和「寫成」")
            text = text.replace(row["原字"], row["寫成"])
    return text
