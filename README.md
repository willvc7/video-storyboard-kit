# video-storyboard-kit

影片製作 toolkit，也是一個 Agent Skill：把字幕稿和 SVG 畫面做成用自己聲音配音的解說影片。

A toolkit and Agent Skill that turns a script and SVG scenes into narrated explainer videos in your own voice.

寫好字幕稿和各頁畫面，先組成可以逐段審稿的 HTML 網頁，定稿後合成旁白、輸出 mp4。AI 助手照 [SKILL.md](SKILL.md) 操作。

做新影片前先讀 [docs/通用方法.md](docs/通用方法.md)；配音與輸出的指令在 [docs/配音與輸出.md](docs/配音與輸出.md)。用自己的品牌見 [docs/品牌介面.md](docs/品牌介面.md)。

## 資料夾

| 資料夾 | 內容 |
| --- | --- |
| `engine/` | 組出畫面稿（`build.py`）、外框（`frame.py`）、封面與片尾（`standard.py`）、畫圖積木（`parts.py`）、瀏覽器與檢查工具、配色核對（`colors.py`）、排時間（`audio_timing.py`、`timeline.py`）、輸出（`export.py`）、縮圖（`thumbnail.py`）、交付檢查（`verify.py`） |
| `voice/` | 合成筆記本（Colab／Kaggle）、接合與挑版（`assemble.py`）、點播選版的網頁（`pick_page.py`）、句子清單（`make_inputs.py`） |
| `starter/` | 新影片的起手資料夾：`project.py`、`字幕稿.md`、`scenes.py`（含一個要刪掉的示範頁）、`念法.csv`（念法表範例）、`.gitignore`（擋下聲音和影片） |
| `identity_example/` | 中性範例品牌，複製後改成自己的 |
| `docs/` | 製作方法、品牌介面、配音與輸出 |
| `tests/` | 測試 |

## 快速開始

目前只支援 Windows。需要 [uv](https://docs.astral.sh/uv/) 和 Microsoft Edge；接合配音與輸出影片另需 ffmpeg；合成旁白用 Kaggle 或 Colab 的 GPU。

```powershell
git clone https://github.com/willvc7/video-storyboard-kit.git
cd video-storyboard-kit
uv sync
uv run python engine/build.py starter
uv run python engine/check.py starter
```

打開 `starter/storyboard.html`，左右鍵換段。網址加 `?final` 是不含頁碼的最終版。

新影片：複製 `starter/` 到專案的影片資料夾，改 `project.py`、`字幕稿.md`、`scenes.py`，用同樣的指令建置，路徑換成你的資料夾。品牌預設用 `identity_example/`；用 `--identity <資料夾>` 或環境變數 `STORYBOARD_IDENTITY` 換成自己的。

要讓 Claude Code 自動使用這個 skill，把 repo clone 到 `~/.claude/skills/video-storyboard-kit`。

## 開發

```powershell
uv run ruff check .
uv run pytest
```

`tests/test_tools.py` 會用 Edge 實際開畫面稿，`tests/test_voice.py` 另需 ffmpeg；缺少時對應的測試自動略過。

## 狀態

畫面稿在兩個專案上用過，配音到輸出用過一個專案。只在 Windows 11 上執行過。

## 聲音與授權

- 旁白由聯發科的 [BreezyVoice](https://github.com/mtkresearch/BreezyVoice)（Apache-2.0）合成。筆記本執行時才下載它的程式和模型，這個 repo 不包含。
- 只用自己的聲音，或取得本人同意的聲音；公開影片時註明旁白是 AI 合成。
- 本 repo 以 [MIT](LICENSE) 授權。
