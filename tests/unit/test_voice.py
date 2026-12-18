"""语音模块的单元测试：不联网，全部走假 socket。"""

from __future__ import annotations

import base64
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from agent.asr_xfyun import (
    ASRError,
    MAX_AUDIO_BYTES,
    MAX_SECONDS,
    SEGMENT_BYTES,
    XfyunASR,
    build_url,
    split_frames,
    split_segments,
)
from agent.config import VoiceConfig
from agent.voice import NoopASR, NoopTTS, build_asr, describe

APP = "app-id"
KEY = "key-value"
SECRET = "<REDACTED:credential>"


class FakeSocket:
    """按 recv 顺序返回预设消息，并记录客户端发出的帧。"""

    def __init__(self, messages: list[dict] | None = None) -> None:
        self.messages = list(messages or [])
        self.sent: list[dict] = []

    def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))

    def recv(self) -> str:
        if not self.messages:
            raise AssertionError("没有更多预设消息")
        return json.dumps(self.messages.pop(0))

    def __enter__(self) -> FakeSocket:
        return self

    def __exit__(self, *_exc) -> None:
        return None


def result(words: list[str], status: int = 2) -> dict:
    return {
        "code": 0,
        "data": {
            "status": status,
            "result": {"ws": [{"cw": [{"w": word}]} for word in words]},
        },
    }


def test_build_asr_falls_back_to_noop_without_credentials():
    assert isinstance(build_asr(VoiceConfig()), NoopASR)
    assert isinstance(build_asr(VoiceConfig(enabled=True)), NoopASR)


def test_build_asr_returns_xfyun_impl_when_configured():
    config = VoiceConfig(True, APP, KEY, SECRET, "en_us")
    asr = build_asr(config)
    assert isinstance(asr, XfyunASR)
    assert asr.language == "en_us"
    # 线上不许按录实时长回放音频，否则 30 秒回答要等 30 秒。
    assert asr.interval == 0.0


def test_placeholder_credentials_are_not_configured():
    # .env 里的占位符含中文，发签名请求前就要拦住。
    assert not VoiceConfig(True, "你的appid", KEY, SECRET).configured
    assert not VoiceConfig(True, APP, "sk-你的key", SECRET).configured


def test_describe_reports_availability_without_leaking_secrets():
    status = describe(VoiceConfig(True, APP, KEY, SECRET))
    assert status.available and status.configured
    assert "secret" not in repr(status)


def test_signed_url_is_stable_for_fixed_date():
    stamp = "Mon, 07 Dec 2026 00:00:00 GMT"
    url = build_url(APP, KEY, SECRET, date=stamp)
    assert url.startswith("wss://iat-api.xfyun.cn/v2/iat?")
    query = parse_qs(urlsplit(url).query)
    assert query["date"] == [stamp]
    assert query["host"] == ["iat-api.xfyun.cn"]
    authorization = base64.b64decode(query["authorization"][0]).decode()
    assert 'algorithm="hmac-sha256"' in authorization
    expected = 'api_key="' + KEY + '"'
    assert expected in authorization
    assert url == build_url(APP, KEY, SECRET, date=stamp)


def test_split_frames_uses_40ms_chunks():
    frames = list(split_frames(b"x" * 3000))
    assert [len(frame) for frame in frames] == [1280, 1280, 440]


def test_transcribe_rejects_empty_and_oversized_audio():
    asr = XfyunASR(APP, KEY, SECRET, interval=0)
    with pytest.raises(ASRError, match="没有收到录音"):
        asr.transcribe(b"")
    with pytest.raises(ASRError, match=f"超过 {MAX_SECONDS} 秒"):
        asr.transcribe(b"\x00" * (MAX_AUDIO_BYTES + 2))


def test_split_segments_keeps_every_piece_under_vendor_limit():
    audio = b"\x00\x00" * (16000 * 120)  # 120 秒
    segments = list(split_segments(audio))

    assert len(segments) == 3  # 55 + 55 + 10 秒
    assert all(0 < len(segment) <= SEGMENT_BYTES for segment in segments)
    assert b"".join(segments) == audio


def test_transcribe_recognizes_long_audio_in_segments(monkeypatch):
    sockets = iter([
        FakeSocket([result(["第一段"])]),
        FakeSocket([result(["第二段"])]),
    ])
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: next(sockets))
    asr = XfyunASR(APP, KEY, SECRET, interval=0)

    audio = b"\x00\x00" * (SEGMENT_BYTES // 2 + 2000)
    assert asr.transcribe(audio) == "第一段第二段"


def test_transcribe_skips_silent_segment(monkeypatch):
    sockets = iter([
        FakeSocket([result(["第一段"])]),
        FakeSocket([result([])]),
    ])
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: next(sockets))
    asr = XfyunASR(APP, KEY, SECRET, interval=0)

    audio = b"\x00\x00" * (SEGMENT_BYTES // 2 + 2000)
    assert asr.transcribe(audio) == "第一段"


def test_transcribe_streams_and_joins_words(monkeypatch):
    socket = FakeSocket([result(["你好"], status=1), result(["，", "世界"])])
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: socket)
    asr = XfyunASR(APP, KEY, SECRET, interval=0)
    assert asr.transcribe(b"\x00\x00" * 1000) == "你好，世界"
    statuses = [frame["data"]["status"] for frame in socket.sent]
    assert statuses[0] == 0
    assert statuses[-1] == 2
    assert socket.sent[0]["business"]["language"] == "zh_cn"
    assert socket.sent[0]["business"]["accent"] == "mandarin"


def test_transcribe_maps_vendor_error_codes(monkeypatch):
    socket = FakeSocket([{"code": 11200, "message": "quota"}])
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: socket)
    with pytest.raises(ASRError, match="未开通"):
        XfyunASR(APP, KEY, SECRET, interval=0).transcribe(b"\x00\x00" * 10)


def test_transcribe_reports_empty_recognition(monkeypatch):
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: FakeSocket([result([])]))
    with pytest.raises(ASRError, match="没有识别到有效语音"):
        XfyunASR(APP, KEY, SECRET, interval=0).transcribe(b"\x00\x00" * 10)


def test_default_interval_sends_without_realtime_pacing(monkeypatch):
    socket = FakeSocket([result(["好"])])
    monkeypatch.setattr("websockets.sync.client.connect", lambda *a, **k: socket)
    monkeypatch.setattr(
        "agent.asr_xfyun.sleep",
        lambda _seconds: pytest.fail("默认不应按音频时长 sleep"),
    )
    asr = XfyunASR(APP, KEY, SECRET)
    assert asr.interval == 0.0
    # 6000 字节 → 5 帧，最后一帧 status=2。
    assert asr.transcribe(b"\x00\x00" * 3000) == "好"
    assert len(socket.sent) == 5


def test_business_message_uses_official_eos_parameter():
    business = XfyunASR(APP, KEY, SECRET)._message(b"\x00\x00", 0)["business"]
    assert business["eos"] == 10000
    assert "vad_eos" not in business


def test_non_chinese_language_omits_accent():
    message = XfyunASR(APP, KEY, SECRET, "en_us")._message(b"\x00\x00", 0)
    assert message["business"]["language"] == "en_us"
    assert "accent" not in message["business"]


def test_build_asr_passes_optional_proxy():
    asr = build_asr(VoiceConfig(True, APP, KEY, SECRET, "zh_cn", "http://127.0.0.1:7897"))
    assert asr.proxy == "http://127.0.0.1:7897"


def test_noop_voice_adapters_raise_clear_errors():
    with pytest.raises(NotImplementedError, match="文字输入"):
        NoopASR().transcribe(b"")
    with pytest.raises(NotImplementedError, match="文字输出"):
        NoopTTS().synthesize("你好")


def test_transcribe_maps_timeout_and_connection_errors(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise TimeoutError("握手超时")

    monkeypatch.setattr("websockets.sync.client.connect", timeout)
    with pytest.raises(ASRError, match="响应超时"):
        XfyunASR(APP, KEY, SECRET).transcribe(b"\x00\x00" * 10)

    def offline(*_args, **_kwargs):
        raise OSError("dns 失败")

    monkeypatch.setattr("websockets.sync.client.connect", offline)
    with pytest.raises(ASRError, match="连接讯飞语音服务失败"):
        XfyunASR(APP, KEY, SECRET).transcribe(b"\x00\x00" * 10)


def test_stream_rejects_audio_shorter_than_one_frame():
    asr = XfyunASR(APP, KEY, SECRET, interval=0)
    with pytest.raises(ASRError, match="录音太短"):
        asr._stream(FakeSocket(), b"")


def test_stream_paces_frames_when_interval_is_set(monkeypatch):
    """显式配置 interval 时（模拟实时推流），每帧之间按间隔 sleep，最后一帧除外。"""
    pauses: list[float] = []
    monkeypatch.setattr("agent.asr_xfyun.sleep", pauses.append)
    socket = FakeSocket([result(["好"])])
    asr = XfyunASR(APP, KEY, SECRET, interval=0.1)

    assert asr._stream(socket, b"\x00\x00" * 3000) == "好"
    assert pauses == [0.1, 0.1, 0.1, 0.1]  # 5 帧之间停 4 次
