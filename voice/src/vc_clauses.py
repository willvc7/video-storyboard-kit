# 分段：一句話切成幾個小段分開念。本機接合工具直接匯入這個檔案；改了要重跑 build_notebook.py。
import re


def split_clauses(text):
    # 在逗號、句號等處切開；不到 5 個字的短句併到下一段，太短模型容易念壞
    out, buf = [], ''
    for piece in re.findall(r'[^，。！？；]+[，。！？；]*', text):
        buf += piece
        if len(re.findall(r'[\u4e00-\u9fffA-Za-z0-9]', buf)) >= 5:
            out.append(buf)
            buf = ''
    if buf:
        if out:
            out[-1] += buf
        else:
            out.append(buf)
    return out
