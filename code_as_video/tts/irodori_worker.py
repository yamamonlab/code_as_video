"""Irodori-TTS 側の Python で動く係。irodori.py が起動する（手では動かさない）。

標準入力から1行1件の JSON を受け、WAV を書いて、結果を1行の JSON で標準出力に返す。
"""
import json
import os
import sys


def main():
    root, device, model, revision = sys.argv[1:5]
    reply = os.fdopen(os.dup(1), 'w', encoding='utf-8')
    os.dup2(2, 1)   # ライブラリの print が、返事の行に混ざらないようにする

    def send(**r):
        reply.write(json.dumps(r, ensure_ascii=False) + '\n')
        reply.flush()

    try:
        sys.path.insert(0, root)
        import soundfile as sf
        from huggingface_hub import snapshot_download
        from irodori_tts.devices import default_runtime_device
        from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey, SamplingRequest
        kw = {'repo_id': model, 'revision': revision, 'allow_patterns': ['model.safetensors', 'tokenizer/*']}
        try:
            snap = snapshot_download(**kw, local_files_only=True)   # 取ってあれば、通信しない
        except FileNotFoundError:
            snap = snapshot_download(**kw)
        dev = default_runtime_device() if device == 'auto' else device
        rt = InferenceRuntime.from_key(RuntimeKey(checkpoint=os.path.join(snap, 'model.safetensors'), model_device=dev, codec_device=dev))
    except Exception as e:   # noqa: BLE001  理由を親に伝えて終わる
        send(error=f'{type(e).__name__}: {e}')
        return 1
    send(ready=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
            out = req.pop('out')
            r = rt.synthesize(SamplingRequest(**req), log_fn=None)
            sf.write(out, r.audio.detach().cpu().float().mean(dim=0).numpy(), r.sample_rate, subtype='PCM_16')
            send(ok=True)
        except Exception as e:   # noqa: BLE001
            send(error=f'{type(e).__name__}: {e}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
