#!/usr/bin/env bash
# kokoro-onnx のモデルを .cache/kokoro/ に取ってくる（下書き用の声。約 340MB）。
#   bash scripts/fetch_kokoro.sh [出力先]
set -euo pipefail
out="${1:-$(cd "$(dirname "$0")/.." && pwd)/.cache/kokoro}"
base="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
mkdir -p "$out"
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [[ -s "$out/$f" ]] || curl -fL --retry 3 -o "$out/$f" "$base/$f"
done
echo "OK  $out"
