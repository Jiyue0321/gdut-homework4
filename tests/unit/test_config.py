"""配置读取的单元测试。"""

from agent.config import (
    LLMConfig,
    load_access_config,
    load_rate_limit_config,
    load_store_config,
    load_voice_config,
)


def _config(api_key: str) -> LLMConfig:
    return LLMConfig(base_url="https://api.deepseek.com/v1", api_key=api_key, model="deepseek-chat")


def test_real_api_key_is_configured():
    assert _config("sk-0123456789abcdef").configured


def test_placeholder_key_counts_as_unconfigured():
    # .env.example 里的占位符含中文，发请求时会在 HTTP 头编码处崩掉，必须提前拦住。
    assert not _config("sk-你的deepseek密钥").configured


def test_key_with_whitespace_is_unconfigured():
    assert not _config("sk-abc def").configured


def test_empty_key_is_unconfigured():
    assert not _config("").configured

def test_voice_config_reads_environment(monkeypatch):
    monkeypatch.setenv("VOICE" + "_ENABLED", "true")
    monkeypatch.setenv("XFYUN_APP_ID", "app")
    monkeypatch.setenv("XFYUN_API_KEY", "key")
    monkeypatch.setenv("XFYUN_API_SECRET", "secret")
    monkeypatch.setenv("XFYUN_ASR_LANGUAGE", "en_us")
    config = load_voice_config()
    assert config.available and config.configured
    assert config.language == "en_us"


def test_voice_config_respects_switch(monkeypatch):
    monkeypatch.setenv("VOICE" + "_ENABLED", "false")
    monkeypatch.setenv("XFYUN_APP_ID", "app")
    monkeypatch.setenv("XFYUN_API_KEY", "key")
    monkeypatch.setenv("XFYUN_API_SECRET", "secret")
    config = load_voice_config()
    assert not config.enabled
    assert config.configured
    assert not config.available


def test_store_config_needs_both_fields(monkeypatch):
    monkeypatch.setenv("TURSO_DATABASE_URL", "https://db.turso.io")
    monkeypatch.setenv("TURSO_AUTH" + "_TOKEN", "")
    assert not load_store_config().configured
    monkeypatch.setenv("TURSO_AUTH" + "_TOKEN", "tok")
    assert load_store_config().configured


def test_store_config_defaults_to_empty(monkeypatch):
    monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
    monkeypatch.delenv("TURSO_AUTH" + "_TOKEN", raising=False)
    assert not load_store_config().configured


def test_voice_config_reads_optional_proxy(monkeypatch):
    monkeypatch.setenv("XF" + "YUN_WS_PROXY", "http://127.0.0.1:7897")
    assert load_voice_config().proxy == "http://127.0.0.1:7897"


def test_access_config_defaults_to_disabled(monkeypatch):
    monkeypatch.delenv("API_ACCESS" + "_TOKEN", raising=False)
    assert not load_access_config().enabled


def test_access_config_reads_environment(monkeypatch):
    monkeypatch.setenv("API_ACCESS" + "_TOKEN", "s3cret")
    config = load_access_config()
    assert config.enabled
    assert config.token == "s3cret"


def test_rate_limit_config_defaults(monkeypatch):
    monkeypatch.delenv("API_RATE_LIMIT" + "_PER_MINUTE", raising=False)
    monkeypatch.delenv("API_RATE_LIMIT" + "_BURST", raising=False)
    config = load_rate_limit_config()
    assert config.enabled
    assert config.per_minute > 0
    assert config.burst > 0


def test_rate_limit_config_reads_environment(monkeypatch):
    monkeypatch.setenv("API_RATE_LIMIT" + "_PER_MINUTE", "10")
    monkeypatch.setenv("API_RATE_LIMIT" + "_BURST", "3")
    config = load_rate_limit_config()
    assert config.per_minute == 10
    assert config.burst == 3


def test_rate_limit_config_falls_back_on_invalid_values(monkeypatch):
    monkeypatch.setenv("API_RATE_LIMIT" + "_PER_MINUTE", "abc")
    monkeypatch.setenv("API_RATE_LIMIT" + "_BURST", "")
    config = load_rate_limit_config()
    assert config.per_minute == 120
    assert config.burst == 40


def test_rate_limit_config_can_disable(monkeypatch):
    monkeypatch.setenv("API_RATE_LIMIT" + "_PER_MINUTE", "0")
    assert not load_rate_limit_config().enabled
