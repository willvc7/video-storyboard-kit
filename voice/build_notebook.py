"""把 src 裡的程式組成筆記本。只有程式改了才需要重跑；換聲音、句子、念法都改雲端檔案就好。

用法（在 kit 目錄下）：uv run python voice/build_notebook.py
筆記本不含任何連結或個人資料，使用者執行前在「設定」自己貼。
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
OUTPUT = HERE / "taiwan_mandarin_voiceover.ipynb"
cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(True)})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": text.strip("\n").splitlines(True)})


def writefile(target, name):
    code(f"%%writefile {target}\n" + (SRC / name).read_text(encoding="utf-8"))


md("""
# 台灣華語配音

以一段聲音範本合成配音（BreezyVoice），每句產生 4 個版本。支援 Colab 與 Kaggle。

| 平台 | 開跑前 | 執行方式 | 成品位置 |
| --- | --- | --- | --- |
| Kaggle | Session options：Accelerator 選 GPU T4 x2，開啟 Internet | Save Version → Save & Run All | 該版本的 Output |
| Colab | 執行階段 → 變更執行階段類型 → T4 GPU | 執行階段 → 全部執行 | 雲端硬碟 `voice_clone` |
""")

md("""
## 設定

執行前只需填寫下方欄位，貼上檔案連結即可。

- 分享權限設為「知道連結的任何人」。取得連結者即可下載檔案，分享本筆記本前請清空連結。
- 句子清單欄位：`代號,句子,重做`。清單中的句子都會合成；四版都不滿意時，在「重做」填 1（再次重做填 2）。
- 念法欄位：`原字,念成`。只影響聲音，不影響字幕；不需要可留空。
""")
code("""
NAME = '配音'       # 批次名稱；打包時自動在後面加上日期時間，不會和先前的批次重複
REF_WAV = ''        # 聲音範本（wav）
REF_TXT = ''        # 範本錄音的逐字稿（txt），需一字不差
SENTENCES = ''      # 句子清單（csv）
READ_AS_CSV = ''    # 念法（csv）
VERSIONS = 4        # 每句合成幾個版本
USE_DRIVE = True    # 僅 Colab：片段存到雲端硬碟，中斷後可接續
""")

md("## 環境檢查")
code('''
import csv, json, os, re, shutil, subprocess, urllib.error, urllib.request

ON_KAGGLE = os.path.isdir('/kaggle/working')

assert subprocess.run('nvidia-smi -L', shell=True).returncode == 0, '沒有 GPU：請依最上方「開跑前」設定'
try:
    urllib.request.urlopen('https://huggingface.co', timeout=20)
except Exception as e:
    raise SystemExit(f'沒有網路：請依最上方「開跑前」設定（{e}）')

if ON_KAGGLE:
    D = '/kaggle/working'
elif USE_DRIVE:
    from google.colab import drive
    drive.mount('/content/drive')
    D = '/content/drive/MyDrive/voice_clone'
else:
    D = '/content/out'
os.makedirs(D, exist_ok=True)
os.makedirs('/content/voice', exist_ok=True)


def fetch(source, dest):
    """把連結或路徑指到的檔案抓到 dest。"""
    assert source, '有欄位是空的：請到「設定」貼上檔案連結'
    if not source.startswith('http'):
        shutil.copy(source, dest)
        return dest
    sheet = re.search(r'docs\\.google\\.com/spreadsheets/d/([\\w-]+)', source)
    file = re.search(r'drive\\.google\\.com/(?:file/d/|open\\?id=|uc\\?.*?id=)([\\w-]+)', source)
    if sheet:
        tab = re.search(r'[#?&]gid=(\\d+)', source)
        source = f'https://docs.google.com/spreadsheets/d/{sheet[1]}/export?format=csv' + (f'&gid={tab[1]}' if tab else '')
    elif file:
        source = f'https://drive.google.com/uc?export=download&id={file[1]}'
    hint = '分享權限要設成「知道連結的任何人」'
    try:
        data = urllib.request.urlopen(source, timeout=60).read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f'下載失敗（{e.code}）：{hint}')
    assert not data.lstrip()[:15].lower().startswith((b'<!doctype', b'<html')), f'拿到的是網頁不是檔案：{hint}'
    with open(dest, 'wb') as f:
        f.write(data)
    return dest


def read_text(path):
    data = open(path, 'rb').read()
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp950')


def read_csv(source, dest, columns):
    rows = list(csv.DictReader(read_text(fetch(source, dest)).splitlines()))
    assert rows and not set(columns) - set(rows[0]), f'{dest} 第一列要有這些欄位：{columns}'
    return rows


print('平台：', 'Kaggle' if ON_KAGGLE else 'Colab', '　成品位置：', D)
''')

md("## 讀取聲音範本")
code('''
fetch(REF_WAV, '/content/ref.wav')
assert open('/content/ref.wav', 'rb').read(4) == b'RIFF', 'REF_WAV 指到的不是 wav 檔'
REF_TEXT = read_text(fetch(REF_TXT, '/content/ref.txt')).strip()
assert REF_TEXT, '逐字稿是空的'
print('聲音範本就緒')
''')

md("## 讀取句子清單與念法\n只修改雲端檔案時，從這裡重新執行到最後即可。")
code('''
rows = read_csv(SENTENCES, '/content/sentences.csv', ['代號', '句子'])
ITEMS = [[r['代號'].strip(), r['句子'].strip(), int((r.get('重做') or '0').strip() or 0)] for r in rows if (r['句子'] or '').strip()]
assert all(c for c, _, _ in ITEMS), '有句子沒有代號'
assert len({c for c, _, _ in ITEMS}) == len(ITEMS), '代號重複'
READ_AS = {}
if READ_AS_CSV:
    READ_AS = {r['原字']: r['念成'] for r in read_csv(READ_AS_CSV, '/content/read_as.csv', ['原字', '念成']) if r['原字']}

OUT = f'{D}/out_{NAME}'
with open(f'{D}/{NAME}.txt', 'w', encoding='utf8') as f:
    f.write(''.join(f'{c}|{t}\\n' for c, t, _ in ITEMS))
with open('/content/breezy_cfg.json', 'w', encoding='utf8') as f:
    json.dump({'ref_wav': '/content/ref.wav', 'ref_text': REF_TEXT, 'items': ITEMS, 'out': OUT,
               'read_as': READ_AS, 'versions': VERSIONS}, f, ensure_ascii=False)
if os.path.exists(f'{OUT}/清單.json'):
    os.remove(f'{OUT}/清單.json')
print('這一批', len(ITEMS), '句，念法', len(READ_AS), '條')
''')

md("## 安裝 conda")
code("""
!wget -q https://github.com/conda-forge/miniforge/releases/download/26.11.0-0/Miniforge3-26.11.0-0-Linux-x86_64.sh -O /content/miniforge.sh
!echo "40056e9f80834988db372dd68fe3c62d1dde98ea1d83d47c68e3850e64d188d7  /content/miniforge.sh" | sha256sum -c
assert _exit_code == 0, 'conda 安裝檔沒有下載完整，請重新執行這一格'
!bash /content/miniforge.sh -b -u -p /content/conda
!/content/conda/bin/conda --version
!which ffmpeg || (apt-get update -qq && apt-get install -y -qq ffmpeg)
""")
md("## 安裝 BreezyVoice 與模型\n依序寫入套件版本與安裝腳本後執行。出現「安裝完成」代表成功。")
writefile("/content/lock.txt", "lock.txt")
writefile("/content/setup.sh", "setup.sh")
code("""
!bash /content/setup.sh
assert _exit_code == 0, '安裝失敗：請查看上方最後幾十行訊息'
""")

md("## 合成程式：分段")
writefile("/content/voice/vc_clauses.py", "vc_clauses.py")
md("## 合成程式：尾音檢查")
writefile("/content/voice/vc_audio.py", "vc_audio.py")
md("## 合成程式：清單與紀錄")
writefile("/content/voice/vc_jobs.py", "vc_jobs.py")
md("## 合成程式：主流程")
writefile("/content/voice/vc_speak.py", "vc_speak.py")

md("## 開始合成\n`[n/總數]` 為目前進度。")
code('!bash -c "source /content/conda/etc/profile.d/conda.sh && conda activate breezy && unset PYTHONPATH'
     ' && export MPLBACKEND=Agg PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES=0 && python -u /content/voice/vc_speak.py"')

md("## 打包成品")
code("""
import zipfile
from datetime import datetime, timedelta, timezone
assert os.path.exists(f'{OUT}/清單.json'), '合成尚未成功執行'
with open(f'{OUT}/清單.json', encoding='utf8') as f:
    plan = json.load(f)
missing = [p for p in plan if not os.path.exists(f'{OUT}/{p}')]
assert not missing, f'缺 {len(missing)} 個片段，請重新執行合成：{missing[:5]}'
# 時間在打包時才加：合成用的資料夾名稱不變，中斷後重跑仍能接續
BATCH = f'{NAME}_{datetime.now(timezone(timedelta(hours=8))):%Y%m%d-%H%M}'     # 台灣時間
zp = f'{D}/{BATCH}片段.zip'
with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in plan:
        z.write(f'{OUT}/{p}', f'out_{BATCH}/{p}')
        if os.path.exists(f'{OUT}_原始/{p}'):
            z.write(f'{OUT}_原始/{p}', f'out_{BATCH}_原始/{p}')
    z.write(f'{D}/{NAME}.txt', f'{BATCH}.txt')
print('完成：', zp, len(plan), '個片段', round(os.path.getsize(zp) / 1e6, 1), 'MB')
if not ON_KAGGLE and not USE_DRIVE:
    from google.colab import files
    files.download(zp)
""")

for i, c in enumerate(cells):
    c["id"] = f"c{i:02d}"
nb = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
      "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                   "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}}}
with OUTPUT.open("w", encoding="utf-8") as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)
print("寫入", OUTPUT.name, len(cells), "格")
