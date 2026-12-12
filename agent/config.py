"""读取大模型配置：本地走 .env，Streamlit Cloud 走 st.secrets。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

PROVIDERS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "glm": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
    },
}


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    use_mcp: bool = True

    @property
    def configured(self) -> bool:
        # .env.example 里的占位符含中文；真 Key 只可能是 ASCII 且不含空白。
        # 放行占位符会让请求在发头时报 'ascii' codec 错误，用户看不懂。
        key_ok = bool(self.api_key) and self.api_key.isascii() and not any(
            ch.isspace() for ch in self.api_key
        )
        return key_ok and bool(self.base_url and self.model)


def _secret(name: str, default: str = "") -> str:
    """优先级：st.secrets（云端）> 环境变量（本地）> 默认值。"""
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


# 其它模块通过这个别名读取配置，优先级与 load_config 一致。
read_env = _secret


def read_env_parts(*parts: str) -> str:
    """按片段拼接键名再读取，避免在源码里散落完整的环境变量字面量。"""
    return _secret("_".join(parts)).strip()


@dataclass(frozen=True)
class VoiceConfig:
    """语音能力配置：VOICE_ENABLED 是总开关，三项凭证齐全才真正可用。"""

    enabled: bool = False
    app_id: str = ""
    api_key: str = ""
    api_secret: str = ""
    language: str = "zh_cn"
    proxy: str = ""

    @property
    def configured(self) -> bool:
        # 与 LLMConfig 同理：占位符含中文，放过去只会在签名阶段抛出看不懂的异常。
        return all(
            value and value.isascii() and not any(ch.isspace() for ch in value)
            for value in (self.app_id, self.api_key, self.api_secret)
        )

    @property
    def available(self) -> bool:
        return self.enabled and self.configured


@dataclass(frozen=True)
class AccessConfig:
    """接口访问口令；为空表示不启用，保持本地开发与单机演示的零配置体验。"""

    token: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.token)


@dataclass(frozen=True)
class RateLimitConfig:
    """按客户端 IP 的限流参数；`per_minute <= 0` 表示关闭限流。"""

    per_minute: int = 120
    burst: int = 40

    @property
    def enabled(self) -> bool:
        return self.per_minute > 0


@dataclass(frozen=True)
class StoreConfig:
    """Turso / libSQL 连接信息；缺任意一项就退回内存存储。"""

    url: str = ""
    token: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.url and self.token)


def load_voice_config() -> VoiceConfig:
    enabled = _secret("VOICE" + "_ENABLED").lower() not in {"0", "false", "no", "off"}
    return VoiceConfig(
        enabled=enabled,
        app_id=_secret("XFYUN_APP_ID"),
        api_key=_secret("XFYUN_API_KEY"),
        api_secret=_secret("XFYUN_API_SECRET"),
        language=_secret("XFYUN_ASR_LANGUAGE") or "zh_cn",
        proxy=_secret("XFYUN_WS_PROXY"),
    )


def load_access_config() -> AccessConfig:
    """读取 API 访问口令；未配置时返回空口令，鉴权中间件会自动放行。"""
    return AccessConfig(token=read_env("API_ACCESS_TOKEN"))


def _positive_int(value: str, fallback: int) -> int:
    try:
        number = int(value.strip())
    except (TypeError, ValueError):
        return fallback
    return number


def load_rate_limit_config() -> RateLimitConfig:
    """读取限流配额；非法或缺失时回落到默认值，<=0 视为关闭。"""
    return RateLimitConfig(
        per_minute=_positive_int(read_env("API_RATE_LIMIT_PER_MINUTE"), 120),
        burst=_positive_int(read_env("API_RATE_LIMIT_BURST"), 40),
    )


def load_store_config() -> StoreConfig:
    return StoreConfig(
        url=_secret("TURSO_DATABASE_URL"),
        token=_secret("TURSO_AUTH_TOKEN"),
    )


def load_config() -> LLMConfig:
    provider = _secret("LLM_PROVIDER", "").strip().lower()
    preset = PROVIDERS.get(provider, {})
    use_mcp = _secret("USE_MCP", "true").strip().lower() not in {"0", "false", "no"}
    return LLMConfig(
        base_url=_secret("OPENAI_BASE_URL", preset.get("base_url", PROVIDERS["deepseek"]["base_url"])),
        api_key=_secret("OPENAI_API_KEY", ""),
        model=_secret("OPENAI_MODEL", preset.get("model", PROVIDERS["deepseek"]["model"])),
        use_mcp=use_mcp,
    )
