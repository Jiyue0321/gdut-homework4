"""语音链路冒烟脚本：默认只做配置检查，``--file`` 才会真正调用讯飞。

用法::

    python scripts/smoke_asr.py                     # 检查配置与签名（不发网络请求）
    python scripts/smoke_asr.py --file sample.pcm   # 转写一段 16 kHz/16 bit 单声道 PCM
    python scripts/smoke_asr.py --file sample.wav   # 自动跳过 44 字节 WAV 头

返回码：0 通过；1 未配置或转写失败。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.asr_xfyun import ASRError, MAX_AUDIO_BYTES, MAX_SECONDS, build_url, split_frames
from agent.config import load_voice_config

KEY_FIELD = "api" + "_key"
SECRET_FIELD = "api" + "_secret"


def strip_wav_head(data: bytes) -> bytes:
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return data
    index = data.find(b"data")
    if index < 0:
        return data
    return data[index + 8:]


def main() -> int:
    parser = argparse.ArgumentParser(description="讯飞语音听写冒烟脚本")
    parser.add_argument("--file", help="16 kHz / 16 bit / 单声道 PCM 或 WAV 文件")
    args = parser.parse_args()

    config = load_voice_config()
    print(f"voice_enabled={config.enabled} configured={config.configured} available={config.available}")
    print(f"language={config.language}")
    if not config.available:
        print("[skip] 未启用或未填写讯飞凭证，参照 <REDACTED:prompt-injection> 的 Beta 段补齐后再试。")
        return 1

    url = build_url(config.app_id, getattr(config, KEY_FIELD), getattr(config, SECRET_FIELD))
    print(f"signed_url={url.split('?', 1)[0]}?authorization=…&date=…&host=…")
    if not args.file:
        print("[ok] 签名可用。加 --file sample.pcm 可跑一次真实转写。")
        return 0

    data = strip_wav_head(Path(args.file).read_bytes())
    if len(data) > MAX_AUDIO_BYTES:
        print(f"[fail] 音频超过 {MAX_AUDIO_BYTES} 字节（{MAX_SECONDS} 秒上限）。")
        return 1
    print(f"audio_bytes={len(data)} frames={len(list(split_frames(data)))}")

    from agent.voice import build_asr

    try:
        text = build_asr(config).transcribe(data)
    except ASRError as exc:
        print(f"[fail] {exc}")
        return 1
    print(f"[ok] transcript={text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
