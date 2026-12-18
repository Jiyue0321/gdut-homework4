"""讯飞语音听写（流式版）的 ASR 实现。

浏览器端负责把录音转成 16 kHz / 16 bit / 单声道 PCM，这里只做两件事：

1. 把 PCM 按 1280 字节一帧尽快推流到 ``wss://iat-api.xfyun.cn/v2/iat``；
2. 把流式返回的识别结果拼成整段文本。

之所以不在服务端解码 mp3 / webm，是因为 Streamlit Community Cloud 装不了 ffmpeg，
浏览器用 ``OfflineAudioContext`` 重采样既省依赖也省 CPU。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from array import array
from dataclasses import dataclass
from email.utils import formatdate
from time import sleep
from typing import Any, Iterator
from urllib.parse import urlencode

HOST = "iat-api.xfyun.cn"
PATH = "/v2/iat"
FRAME_BYTES = 1280
# 页面侧允许录 180 秒；讯飞单次会话最长 60 秒，长录音由 split_segments 分段识别。
MAX_SECONDS = 180
# 前端在满 180 秒时停止录音，网络分块和定时器误差可能多出零点几秒，留 2 秒余量。
MAX_AUDIO_BYTES = 16000 * 2 * (MAX_SECONDS + 2)
# 单段留出余量，避免卡在讯飞 60 秒会话上限上。
SEGMENT_SECONDS = 55
SEGMENT_BYTES = 16000 * 2 * SEGMENT_SECONDS
LANGUAGES = {"zh_cn", "en_us"}

ERROR_HINTS = {
    10105: "讯飞接口鉴权失败，请检查 APP_ID、API_KEY 与 API_SECRET。",
    10106: "讯飞接口参数无效，请检查录音格式是否为 16 kHz 单声道。",
    10163: "讯飞没有收到有效音频，请重新录音。",
    10165: "没有识别到有效语音，请靠近麦克风重新作答。",
    11200: "讯飞语音听写未开通或调用额度不足。",
    11201: "讯飞语音听写今日调用量已达上限，请明天再试。",
}


class ASRError(RuntimeError):
    """识别失败；``str(exc)`` 直接面向用户展示。"""


def build_url(app_id: str, api_key: str, api_secret: str, *, date: str | None = None) -> str:
    """按讯飞 iat 的规则生成带 HMAC-SHA256 签名的 WebSocket 地址。"""
    stamp = date or formatdate(usegmt=True)
    origin = f"host: {HOST}\ndate: {stamp}\nGET {PATH} HTTP/1.1"
    digest = hmac.new(api_secret.encode("utf-8"), origin.encode("utf-8"), hashlib.sha256).digest()
    signature = base64.b64encode(digest).decode("ascii")
    credentials = (
        f'api_key="{api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
    query = urlencode({"authorization": authorization, "date": stamp, "host": HOST})
    return f"wss://{HOST}{PATH}?{query}"


def split_frames(audio: bytes) -> Iterator[bytes]:
    """按 40 ms 一帧切分 PCM。"""
    for start in range(0, len(audio), FRAME_BYTES):
        yield audio[start:start + FRAME_BYTES]


def _quiet_cut(audio: bytes, limit: int) -> int:
    """在 ``limit`` 前 2 秒内找最安静的一帧下手，尽量不把词切成两半。"""
    window = 16000 * 2 * 2  # 2 秒
    step = 320 * 2  # 20 ms
    start = max(0, limit - window)
    best = limit
    best_energy: int | None = None
    view = memoryview(audio[start:limit])
    for offset in range(0, len(view) - step + 1, step):
        frame = array("h")
        frame.frombytes(view[offset:offset + step])
        energy = sum(value * value for value in frame)
        if best_energy is None or energy < best_energy:
            best_energy = energy
            best = start + offset + step
    return best


def split_segments(audio: bytes, limit: int = SEGMENT_BYTES) -> Iterator[bytes]:
    """讯飞单次会话最长 60 秒，长录音切成多段分别识别。

    切点优先落在静音处，减少断句误差；每段重新建连接，段与段之间不重叠。
    """
    while len(audio) > limit:
        cut = _quiet_cut(audio, limit)
        yield audio[:cut]
        audio = audio[cut:]
    if audio:
        yield audio


def _clean(audio: bytes) -> bytes:
    if not audio:
        return b""
    if len(audio) > MAX_AUDIO_BYTES:
        raise ASRError(f"录音超过 {MAX_SECONDS} 秒，请把回答拆成几段提交。")
    # 16 bit 采样必须按 2 字节对齐，尾部残缺字节直接丢弃。
    return audio[: len(audio) - len(audio) % 2]


def _read(socket: Any) -> dict[str, Any]:
    raw = socket.recv()
    message = json.loads(raw)
    code = int(message.get("code", 0) or 0)
    if code:
        raise ASRError(ERROR_HINTS.get(code, f"讯飞语音识别失败（错误码 {code}）。"))
    return message


def _words(message: dict[str, Any]) -> list[str]:
    result = (message.get("data") or {}).get("result") or {}
    return [seg["cw"][0]["w"] for seg in result.get("ws", []) if seg.get("cw")]


@dataclass(frozen=True)
class XfyunASR:
    """实现 ``agent.voice.ASR`` 协议；音频必须是 16 kHz / 16 bit / 单声道 PCM。"""

    app_id: str
    api_key: str
    api_secret: str
    language: str = "zh_cn"
    # 音频已经录完，默认不再按 40 ms 实时回放，否则识别耗时会和录音时长 1:1。
    # 只有需要模拟实时推流（例如边录边传）时才把 interval 调成 0.04。
    interval: float = 0.0
    timeout: float = 15.0
    proxy: str | None = None

    def transcribe(self, audio: bytes) -> str:
        payload = _clean(audio)
        if not payload:
            raise ASRError("没有收到录音，请按住麦克风说完再松开。")
        try:
            from websockets.sync.client import connect
        except ImportError as exc:  # pragma: no cover - 依赖缺失只在部署出错时触发
            raise ASRError("服务端缺少 websockets 依赖，无法使用语音输入。") from exc
        url = build_url(self.app_id, self.api_key, self.api_secret)
        segments = list(split_segments(payload))
        texts: list[str] = []
        for segment in segments:
            try:
                with connect(
                    url,
                    open_timeout=self.timeout,
                    close_timeout=2,
                    proxy=self.proxy if self.proxy else True,
                ) as socket:
                    # 分段识别时允许某段全是静音，只要整段录音不是全空就行。
                    texts.append(self._stream(socket, segment, require_text=len(segments) == 1))
            except ASRError:
                raise
            except TimeoutError as exc:
                raise ASRError("讯飞语音服务响应超时，请稍后重试。") from exc
            except Exception as exc:  # 网络、握手、协议异常统一转成可读文案
                raise ASRError("连接讯飞语音服务失败，请检查网络后重试。") from exc
        text = (" ".join(texts) if self.language == "en_us" else "".join(texts)).strip()
        if not text:
            raise ASRError(ERROR_HINTS[10165])
        return text

    def _message(self, audio: bytes, status: int) -> dict[str, Any]:
        business: dict[str, Any] = {
            "language": self.language if self.language in LANGUAGES else "zh_cn",
            "domain": "iat",
            "eos": 10000,
            "ptt": 1,
        }
        if business["language"] == "zh_cn":
            business["accent"] = "mandarin"
        return {
            "common": {"app_id": self.app_id},
            "business": business,
            "data": {
                "status": status,
                "format": "audio/L16;rate=16000",
                "encoding": "raw",
                "audio": base64.b64encode(audio).decode("ascii"),
            },
        }

    def _stream(self, socket: Any, audio: bytes, *, require_text: bool = True) -> str:
        chunks = list(split_frames(audio))
        if not chunks:
            raise ASRError("录音太短，请重新作答。")
        # 音频已经完整录好，默认连续推完再统一收取结果。
        # 边发边 recv 时，遇到静音段服务端不发包，客户端会卡在 recv 上，
        # 触发「server read msg timeout」把连接断掉。
        # interval 默认为 0；需要限速（比如模拟实时推流）时才按帧间隔 sleep。
        for index, chunk in enumerate(chunks):
            final = index == len(chunks) - 1
            status = 2 if final else (0 if index == 0 else 1)
            socket.send(json.dumps(self._message(chunk, status)))
            if not final and self.interval:
                sleep(self.interval)
        words: list[str] = []
        while True:
            message = _read(socket)
            words.extend(_words(message))
            if (message.get("data") or {}).get("status") == 2:
                break
        text = "".join(words).strip()
        if not text and require_text:
            raise ASRError(ERROR_HINTS[10165])
        return text
