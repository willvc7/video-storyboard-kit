# 清單與紀錄：決定要念哪些片段，記住每個片段是用什麼內容念的。
import hashlib
import json
import os
import shutil

from vc_clauses import split_clauses


def build_jobs(cfg):
    ref_hash = hashlib.sha1(open(cfg['ref_wav'], 'rb').read()).hexdigest()
    jobs = []
    for v in range(1, cfg['versions'] + 1):
        for code, text, redo in cfg['items']:
            for j, clause in enumerate(split_clauses(text), 1):
                words = {w: s for w, s in cfg['read_as'].items() if w in clause}
                seed = v + 1000 * redo
                # 指紋：聲音、逐字稿、這段文字、念法、亂數，任何一個變了就要重念
                mark = [ref_hash, cfg['ref_text'], clause, words, seed]
                key = hashlib.sha1(json.dumps(mark, ensure_ascii=False).encode()).hexdigest()
                jobs.append({'file': f'版{v}/{code}_{j}.wav', 'text': clause, 'words': words, 'seed': seed, 'key': key})
    return jobs


class Store:
    def __init__(self, out, jobs):
        self.out = out
        os.makedirs(out, exist_ok=True)
        with open(f'{out}/清單.json', 'w', encoding='utf8') as f:   # 打包時照這份清單收檔案
            json.dump([job['file'] for job in jobs], f, ensure_ascii=False)
        self.path = f'{out}/紀錄.json'
        self.state = json.load(open(self.path, encoding='utf8')) if os.path.exists(self.path) else {}

    def same_content(self, job):
        return os.path.exists(f"{self.out}/{job['file']}") and self.state.get(job['file']) == job['key']

    def retire(self, job):
        """同名的舊片段是用別的內容念的：搬到 _舊 資料夾。
        留在原位的話，這次萬一合成失敗，打包時會把舊內容當成新的收進去。"""
        path = f"{self.out}/{job['file']}"
        if not os.path.exists(path):
            return
        old = self.state.get(job['file'], 'unknown')[:8]
        dest = f"{self.out}_舊/{job['file'][:-4]}_{old}.wav"
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(path, dest)

    def save(self, job):
        self.state[job['file']] = job['key']
        with open(self.path, 'w', encoding='utf8') as f:
            json.dump(self.state, f, ensure_ascii=False)
