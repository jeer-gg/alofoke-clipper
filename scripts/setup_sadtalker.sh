#!/usr/bin/env bash
set -euo pipefail
ROOT="${SADTALKER_DIR:-$HOME/SadTalker}"
if [ ! -d "$ROOT/.git" ]; then git clone --depth 1 https://github.com/OpenTalker/SadTalker.git "$ROOT"; fi
cd "$ROOT"
python3.8 -m venv .venv
source .venv/bin/activate
python -m pip install 'pip<25' 'setuptools<70' wheel
python -m pip install torch==1.12.1+cpu torchvision==0.13.1+cpu torchaudio==0.12.1 --extra-index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
bash scripts/download_models.sh
python inference.py --help
