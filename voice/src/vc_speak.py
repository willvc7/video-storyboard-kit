# 主程式：BreezyVoice 零樣本模仿（不用訓練），一個小段一個音檔。在 conda 環境 breezy 裡執行。
import json, os, shutil, sys, traceback, types

from vc_audio import ATTEMPTS, LIMIT, SILENT, end_level
from vc_jobs import Store, build_jobs


def stub_text_normalizer():
    # 文字正規化套件（把數字轉成中文讀法）安裝容易失敗，字幕也用不到，用「原樣通過」代替
    class Same:
        def __init__(self, *a, **k): pass
        def normalize(self, text): return text

    for name in ('tn', 'tn.chinese', 'tn.chinese.normalizer', 'tn.english', 'tn.english.normalizer'):
        sys.modules[name] = types.ModuleType(name)
    sys.modules['tn.chinese.normalizer'].Normalizer = Same
    sys.modules['tn.english.normalizer'].Normalizer = Same


def load_model():
    stub_text_normalizer()
    os.chdir('/content/BreezyVoice')
    sys.path[:0] = ['/content/BreezyVoice', '/content/BreezyVoice/third_party/Matcha-TTS']
    import torch
    import single_inference
    from g2pw import G2PWConverter
    print('使用裝置：', 'GPU' if torch.cuda.is_available() else 'CPU（很慢，請確認有開 GPU）')
    return torch, single_inference, single_inference.CustomCosyVoice('/content/breezy_model'), G2PWConverter()


def hook_read_as(voice):
    """念法替換要在文字處理「之後」才插入：直接把注音寫進原文，前面那個字會被吃掉。"""
    words, normalize = {}, voice.frontend.text_normalize_new

    def normalize_then_replace(text, split=False):
        out = normalize(text, split)
        for word, say in words.items():
            out = out.replace(word, say)
        return out

    voice.frontend.text_normalize_new = normalize_then_replace
    return words


def hook_tail(voice):
    """模型每念一個音就抽一次「要不要結束」。extra['left'] > 0 時忽略最先抽到的幾次，讓它把尾音念完。"""
    extra, eos, sample = {'left': 0}, voice.model.llm.speech_token_size, voice.model.llm.sampling_ids

    def sample_with_tail(scores, sampling=True, beam_size=1, ignore_eos=True):
        token = sample(scores, sampling, beam_size, ignore_eos)
        if not ignore_eos and extra['left'] > 0 and token.item() == eos:
            extra['left'] -= 1
            token = sample(scores, sampling, beam_size, True)
        return token

    voice.model.llm.sampling_ids = sample_with_tail
    return extra


def main():
    cfg = json.load(open('/content/breezy_cfg.json', encoding='utf8'))
    jobs = build_jobs(cfg)
    store = Store(cfg['out'], jobs)
    torch, inference, voice, g2p = load_model()
    words, extra = hook_read_as(voice), hook_tail(voice)
    failed, done, still_cut, silent = [], 0, [], []
    for n, job in enumerate(jobs, 1):
        path = f"{cfg['out']}/{job['file']}"
        had = store.same_content(job)
        if had and end_level(path) <= LIMIT:
            continue   # 上次念好、內容沒變的保留原樣
        print(f"\n=== [{n}/{len(jobs)}] {job['file']} {job['text']}" + ('（上次不完整，重做）' if had else ''))
        best = None
        if had:
            backup = f"{cfg['out']}_原始/{job['file']}"
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            shutil.copy(path, backup)
            best = end_level(path)
        else:
            store.retire(job)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        words.clear()
        words.update(job['words'])
        try:
            for offset, tail in ATTEMPTS[1:] if had else ATTEMPTS:
                torch.manual_seed(job['seed'] + offset)
                extra['left'] = tail
                inference.single_inference(cfg['ref_wav'], job['text'], '/content/try.wav', voice, g2p, cfg['ref_text'])
                level = end_level('/content/try.wav')
                print('    沒有聲音' if level == SILENT else f'    結尾音量 {level:.0f} dB' + ('，尾音被切掉' if level > LIMIT else '，完整'))
                if best is None or level < best:
                    best = level
                    shutil.copy('/content/try.wav', path)
                if level <= LIMIT:
                    break
            done += 1
            if best == SILENT:
                silent.append(job['file'])
            elif best > LIMIT:
                still_cut.append(job['file'])
            store.save(job)
        except Exception:
            traceback.print_exc()
            failed.append(job['file'])
    print('\n完成。', f'失敗的片段：{failed}' if failed else '沒有失敗。')
    print(f'這次合成 {done} 個片段。', f'尾音仍不完整：{still_cut}' if still_cut else '尾音都完整。',
          f'沒有聲音：{silent}' if silent else '', '接著打包成品。')


main()
