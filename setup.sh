#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --full ) ]]; then
  echo "Usage: bash setup.sh [--full]" >&2
  exit 2
fi
for tool in python3.13 ffmpeg ffprobe; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md." >&2; exit 1; }
done
if [[ $# -gt 0 && "$(uname -sm)" != "Darwin arm64" ]]; then
  echo "Full installation requires Apple Silicon macOS." >&2
  exit 1
fi
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
if [[ $# -gt 0 ]]; then
  python3.13 -m venv .whisper
  .whisper/bin/python -m pip install mlx-whisper huggingface_hub
  .whisper/bin/python -c 'from huggingface_hub import snapshot_download; snapshot_download("mlx-community/whisper-small-mlx", local_dir=".whisper-model")'
  python3.13 -m venv .vision
  .vision/bin/python -m pip install -r requirements-vision.txt
  .vision/bin/python -c 'from transformers import Sam2VideoModel, Sam2VideoProcessor; from huggingface_hub import snapshot_download; snapshot_download("facebook/sam2.1-hiera-tiny", local_dir=".sam2", allow_patterns=["*.json","model.safetensors"])'
fi
command -v codex >/dev/null || echo "Install Codex CLI before generating images."
echo "Launch with .venv/bin/python studio.py --open"
