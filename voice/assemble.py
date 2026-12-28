"""把合成筆記本的成品接成整句。

  uv run python voice/assemble.py listen <片段 zip 或解開的資料夾> --video <影片資料夾>
  uv run python voice/assemble.py final  <同上> --video <影片資料夾>

listen：每句接出 版1～版4 依序播放的試聽檔（<影片>/試聽/<批次名>/），需要人決定的句子寫進 挑版表.csv，
        並產生可以點播、選版的 挑版頁.html（pick_page.py）。
        片段和上次定稿時完全相同的句子沿用上次的版本，不列進表裡。
final ：依 挑版表.csv 接出定稿 <影片>/voice/<代號>.wav。被換掉的舊檔搬到 voice/_舊，不刪除。
        選版填 0（四版都不行）或有填改字幕的句子不定稿，會列出來。

舊批次的 zip 沒有附句子清單時，用 --list 指定（每行 代號|句子）。
"""
import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
import audio  # noqa: E402
import pick_page  # noqa: E402
from common import read_csv, split_clauses, write_csv  # noqa: E402

PICK_HEADER = ["代號", "試聽檔", "字幕", "選版(空白=1)", "改字幕(不改就空白)", "備註"]


class Batch:
    def __init__(self, source, listing=None):
        source = Path(source)
        if source.suffix == ".zip":
            self.temp = tempfile.TemporaryDirectory(prefix="batch_")
            zipfile.ZipFile(source).extractall(self.temp.name)
            source = Path(self.temp.name)
        folders = [p for p in source.glob("out_*") if p.is_dir() and not p.name.endswith(("_原始", "_舊"))]
        if len(folders) != 1:
            raise SystemExit(f"{source} 裡要剛好有一個 out_<批次名> 資料夾")
        self.root, self.name = folders[0], folders[0].name[len("out_"):]
        listing = Path(listing) if listing else source / f"{self.name}.txt"
        if not listing.exists():
            raise SystemExit(f"找不到句子清單 {listing}，用 --list 指定")
        self.items = dict(line.strip().split("|", 1) for line in listing.read_text(encoding="utf-8-sig").splitlines() if line.strip())
        self.versions = sorted(int(p.name[1:]) for p in self.root.glob("版*"))
        self._loaded, self._marks = {}, {}
        empty = [c for c in self.items if not any(self.paths(c, v) for v in self.versions)]
        if empty:
            raise SystemExit(f"這幾句沒有任何一版的片段是齊的：{'、'.join(empty)}。重新合成或重新下載這一批")

    def load(self, path):
        """同一個片段只解碼一次。"""
        if path not in self._loaded:
            self._loaded[path] = audio.load(path)
        return self._loaded[path]

    def paths(self, code, version):
        """這一版的所有片段檔；缺任何一段就回傳 None。"""
        count = len(split_clauses(self.items[code]))
        paths = [self.root / f"版{version}" / f"{code}_{j}.wav" for j in range(1, count + 1)]
        return paths if all(p.exists() for p in paths) else None

    def clips(self, code, version):
        """(這一版的各段聲音, 分段)；缺片段或有一段沒有聲音時，聲音是 None。"""
        clips = [self.load(p) for p in self.paths(code, version) or []]
        usable = clips and all(len(x) and np.abs(x).max() >= 1e-3 for x in clips)
        return clips if usable else None, split_clauses(self.items[code])

    def source_mark(self, code):
        """這句所有版本原始片段的指紋：相同就代表和上次聽的是同一批聲音。"""
        if code not in self._marks:
            clips = [self.load(p) for v in self.versions for p in self.paths(code, v) or []]
            self._marks[code] = audio.fingerprint(np.concatenate(clips))
        return self._marks[code]

    def all_clips(self):
        return [self.load(p) for p in sorted(self.root.glob("版*/*.wav"))]


def load_record(voice):
    path = voice / "紀錄.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def noise(batch, voice, given):
    """底噪樣本跟著聲音範本走：指定的優先，其次影片裡存過的，最後從這一批量。"""
    stored = voice / "底噪.npy"
    if given:
        return np.load(given)
    if stored.exists():
        return np.load(stored)
    profile, frames = audio.noise_profile(batch.all_clips())
    if frames >= 200:
        voice.mkdir(parents=True, exist_ok=True)
        np.save(stored, profile)
    else:
        print(f"底噪樣本只有 {frames} 格，這次{'照用但不保存' if frames else '不降噪'}")
    return profile


def unchanged(batch, voice, record, code):
    old = record.get(code)
    return bool(old) and (voice / f"{code}.wav").exists() and old["text"] == batch.items[code] and old["source"] == batch.source_mark(code)


def listen(batch, video, profile_path):
    voice, out = video / "voice", video / "試聽" / batch.name
    if (out / "挑版表.csv").exists():
        raise SystemExit(f"{out / '挑版表.csv'} 已存在（可能已經填過），不覆蓋")
    record, profile = load_record(voice), noise(batch, voice, profile_path)
    rows, same, times = [], [], {}
    for k, code in enumerate(batch.items, 1):
        if unchanged(batch, voice, record, code):
            same.append(code)
            continue
        chain, spans, at = [], {}, 0
        for v in batch.versions:
            clips, clauses = batch.clips(code, v)
            if clips is None:
                print(f"{code} 版{v} 缺片段或沒有聲音，略過")
                continue
            for j, x in enumerate(clips, 1):
                for found in audio.problems(x):
                    print(f"{code} 版{v} 第 {j} 段：{found}")
            whole = audio.denoise(audio.join(clips, clauses), profile)
            spans[v] = [round(at / audio.SR, 3), round((at + len(whole)) / audio.SR, 3)]
            chain += [whole, np.zeros(int(1.2 * audio.SR))]
            at += len(whole) + len(chain[-1])
        if not chain:
            raise SystemExit(f"{code} 每一版都沒有聲音，請重新合成這一句")
        name = f"{k:02d}_{code}.wav"
        audio.save(out / name, np.concatenate(chain[:-1]))
        rows.append([code, name, batch.items[code], "", "", ""])
        times[code] = spans
    if same:
        print("和上次定稿的聲音相同，沿用原版本：", "、".join(same))
    if rows:
        (out / pick_page.TIMES).write_text(json.dumps(times), encoding="utf-8")
        write_csv(out / "挑版表.csv", PICK_HEADER, rows)
        print(f"要聽的 {len(rows)} 句：{out / '挑版表.csv'}，或開 {pick_page.build(out)} 點播選版")
    else:
        print("沒有需要挑的句子")


def final(batch, video, profile_path, picks_path=None):
    voice = video / "voice"
    record, profile = load_record(voice), noise(batch, voice, profile_path)
    table = Path(picks_path) if picks_path else video / "試聽" / batch.name / "挑版表.csv"
    rows = read_csv(table) if table.exists() else []
    lost = [h for h in (PICK_HEADER[0], PICK_HEADER[3], PICK_HEADER[4]) if rows and h not in rows[0]]
    if lost:     # 少了欄位時不能當成「空白＝版 1」
        raise SystemExit(f"{table} 缺少欄位：{'、'.join(lost)}。第一列的欄位名稱要維持原樣")
    listed = [r["代號"] for r in rows if r["代號"]]
    repeated = sorted({c for c in listed if listed.count(c) > 1})
    if repeated:     # 後面那列會蓋掉前面那列，分不出要用哪一版
        raise SystemExit(f"挑版表的代號重複：{'、'.join(repeated)}。每句只留一列，還沒有更動任何定稿")
    picks = {r["代號"]: r for r in rows if r["代號"]}
    unknown = set(picks) - set(batch.items)
    if unknown:
        raise SystemExit(f"挑版表裡有這一批沒有的代號：{sorted(unknown)}")
    redo, edit, chosen = [], [], []
    for code, text in batch.items.items():
        row = picks.get(code)
        if row is None:
            if unchanged(batch, voice, record, code):
                continue
            if table.exists():
                raise SystemExit(f"{code} 是新的聲音，挑版表裡沒有它。先重跑 listen")
            raise SystemExit(f"找不到挑版表 {table}，先跑 listen")
        choice, new_text = (row.get(PICK_HEADER[3]) or "").strip(), (row.get(PICK_HEADER[4]) or "").strip()
        if new_text:
            edit.append((code, new_text))
            continue
        if choice == "0":
            redo.append(code)
            continue
        if choice and not choice.isdecimal():
            raise SystemExit(f"挑版表 {code} 的選版要填數字，現在是「{choice}」。還沒有更動任何定稿")
        version = int(choice or 1)
        if batch.clips(code, version)[0] is None:
            raise SystemExit(f"{code} 沒有版{version}，或那一版缺片段、沒有聲音。還沒有更動任何定稿")
        chosen.append((code, text, version))
    for code, text, version in chosen:      # 整張表都檢查過才開始換檔
        clips, clauses = batch.clips(code, version)
        wav = audio.denoise(audio.join(clips, clauses), profile)
        target = voice / f"{code}.wav"
        temp = voice / "_new.wav"
        audio.save(temp, wav)
        if target.exists() and target.read_bytes() != temp.read_bytes():
            old = voice / "_舊" / f"{code}_{audio.fingerprint(audio.load(target))[:8]}.wav"
            old.parent.mkdir(exist_ok=True)
            shutil.move(target, old)
        temp.replace(target)
        record[code] = dict(text=text, version=version, source=batch.source_mark(code))
        (voice / "紀錄.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"定稿 {len(chosen)} 句 -> {voice}")
    if edit:
        print("要改字幕（改好字幕稿後重做清單、重合成）：", edit)
    if redo:
        print(f"四版都不行，重做這幾句：make_inputs.py <影片> --redo {','.join(redo)}")


def main():
    ap = argparse.ArgumentParser(description="接合成品：listen 出試聽檔，final 出定稿")
    ap.add_argument("step", choices=["listen", "final"])
    ap.add_argument("source", type=Path)
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--list", type=Path, dest="listing")
    ap.add_argument("--picks", type=Path, help="final 用的挑版表，預設在試聽資料夾")
    ap.add_argument("--noise", type=Path, help="現成的底噪樣本 .npy")
    args = ap.parse_args()
    batch = Batch(args.source, args.listing)
    if args.step == "listen":
        listen(batch, args.video.resolve(), args.noise)
    else:
        final(batch, args.video.resolve(), args.noise, args.picks)


if __name__ == "__main__":
    main()
