set -e
unset PYTHONPATH
export PIP_CONFIG_FILE=/dev/null PYTHONNOUSERSITE=1
export MPLBACKEND=Agg
source /content/conda/etc/profile.d/conda.sh
cd /content
[ -d BreezyVoice ] || git clone -q https://github.com/mtkresearch/BreezyVoice.git
git -C BreezyVoice checkout -q d592c9d3e8927a0f53f68616387060dcd32a05ea
conda env list | awk '{print $1}' | grep -Fxq breezy || conda create -q -n breezy python=3.10 -y
conda activate breezy
echo "[1/5] 基本工具"
pip install -q setuptools==69.5.1 wheel
echo "[2/5] PyTorch"
pip install -q torch==2.3.1 torchaudio==2.3.1 --index-url https://download.pytorch.org/whl/cu118
echo "[3/5] 其他套件（版本全部固定）"
pip install -q -r /content/lock.txt
pip install -q --no-build-isolation --no-deps openai-whisper==20231117
echo "[4/5] BreezyVoice 模型與注音模型"
python -c "from huggingface_hub import snapshot_download as d; d('MediaTek-Research/BreezyVoice', revision='e33b502e0ac21c16b0ee0d00df66ac3fa737393d', local_dir='/content/breezy_model', allow_patterns=['cosyvoice.yaml','llm.pt','flow.pt','hift.pt','campplus.onnx','speech_tokenizer_v1.onnx','spk2info.pt'])"
[ -e BreezyVoice/G2PWModel/version ] || python -c "from g2pw import api; api.MODEL_URL = api.MODEL_URL.replace('/main/', '/fb4784f7dce8466a53dd4f3552f5a4c5b657b90c/'); api.download_model('/content/BreezyVoice/G2PWModel/')"
echo "[5/5] 檢查套件"
python -c "import torch, torchaudio, whisper, g2pw, opencc, onnxruntime, hyperpyyaml, lightning, diffusers, conformer, transformers, librosa, pyarrow; print('torch', torch.__version__, 'GPU', torch.cuda.is_available())"
echo "安裝完成"
