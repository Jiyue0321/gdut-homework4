"""语音接口：MVP 只走文字，ASR/TTS 以 Protocol 留出插拔点。

后续接入浏览器 Web Speech API 时，只需实现 ``ASR`` / ``TTS``，
面试引擎与界面代码不需要改动。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查
    from agent.config import VoiceConfig


class ASR(Protocol):
    """语音识别：音频字节 → 文本。"""

    def transcribe(self, audio: bytes) -> str: ...


class TTS(Protocol):
    """语音合成：文本 → 音频字节。"""

    def synthesize(self, text: str) -> bytes: ...


class NoopASR:
    def transcribe(self, audio: bytes) -> str:
        raise NotImplementedError("当前版本仅支持文字输入")


class NoopTTS:
    def synthesize(self, text: str) -> bytes:
        raise NotImplementedError("当前版本仅支持文字输出")


@dataclass(frozen=True)
class VoiceStatus:
    """给前端 / API 用的能力快照，不含任何凭证。"""

    enabled: bool
    configured: bool
    language: str

    @property
    def available(self) -> bool:
        return self.enabled and self.configured


def build_asr(config: "VoiceConfig") -> ASR:
    """有凭证就走讯飞流式听写，否则保持文字输入。"""
    if not config.available:
        return NoopASR()
    from agent.asr_xfyun import XfyunASR

    language = config.language if config.language in {"zh_cn", "en_us"} else "zh_cn"
    return XfyunASR(
        app_id=config.app_id,
        api_key=config.api_key,
        api_secret=config.api_secret,
        language=language,
        proxy=config.proxy or None,
    )


def describe(config: "VoiceConfig") -> VoiceStatus:
    enabled = config.available
    return VoiceStatus(enabled=enabled, configured=config.configured, language=config.language)
