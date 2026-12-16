#!/usr/bin/env bash
# kokoro-onnx のモデルを .cache/kokoro/ に取ってくる（下書き用の声。約 340MB）。
#   bash scripts/fetch_kokoro.sh [出力先]
# 取ってきたものは versions.lock.json の sha256 と照合する（違えば止まる）。
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/.cache/kokoro}"
base="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
mkdir -p "$out"
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [[ -s "$out/$f" ]] || curl -fL --retry 3 -o "$out/$f" "$base/$f"
  python3 - "$root/versions.lock.json" "$out/$f" "$f" <<'PY'
import hashlib, json, sys
lock, path, name = sys.argv[1:]
want = json.load(open(lock, encoding='utf-8'))['voice'][name]['sha256']
h = hashlib.sha256()
with open(path, 'rb') as fh:
    for chunk in iter(lambda: fh.read(1 << 20), b''):
        h.update(chunk)
if h.hexdigest() != want:
    sys.exit(f'NG  {name} が、固定した版と違う（sha256 {h.hexdigest()}）')
print(f'OK  {name}')
PY
done
echo "OK  $out"
