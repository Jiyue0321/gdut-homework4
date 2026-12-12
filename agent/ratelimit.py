"""按客户端维度的令牌桶限流。

放在独立模块里，既方便 `interview_api` 复用，也方便单独做单元测试。
默认参数由 `agent.config.RateLimitConfig` 从环境变量读取，未配置时保持宽松，
本地开发与低流量演示不会被误伤。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    """线程安全的令牌桶集合，按 key（通常是客户端 IP）各自计数。"""

    def __init__(self, per_minute: int, burst: int | None = None):
        self.per_minute = max(int(per_minute), 0)
        self.rate = self.per_minute / 60.0
        # 允许短时突发；未指定时容量等于每分钟配额，至少为 1。
        self.capacity = float(max(burst or self.per_minute, 1))
        self._buckets: dict[str, _Bucket] = {}
        self._lock = Lock()
        # 桶数量上限，避免被大量伪造来源撑爆内存。
        self._max_keys = 4096

    @property
    def enabled(self) -> bool:
        return self.rate > 0

    def consume(self, key: str, cost: float = 1.0, now: float | None = None) -> float:
        """尝试消耗 `cost` 个令牌。

        返回 0 表示放行；否则返回需要等待的秒数（调用方据此返回 429）。
        """
        if not self.enabled:
            return 0.0
        now = monotonic() if now is None else now
        with self._lock:
            self._prune(now)
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=self.capacity, updated=now)
                self._buckets[key] = bucket
            else:
                elapsed = max(now - bucket.updated, 0.0)
                bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.rate)
                bucket.updated = now
            if bucket.tokens >= cost:
                bucket.tokens -= cost
                return 0.0
            return (cost - bucket.tokens) / self.rate

    def retry_after(self, seconds: float) -> int:
        """把等待秒数向上取整，至少 1 秒，用于 Retry-After 响应头。"""
        return max(1, math.ceil(seconds))

    def _prune(self, now: float) -> None:
        """桶太多时清掉已经回满且长期没有请求的来源。"""
        if len(self._buckets) < self._max_keys:
            return
        idle = 60.0
        stale = [
            key
            for key, bucket in self._buckets.items()
            if now - bucket.updated >= idle and bucket.tokens >= self.capacity - 1e-9
        ]
        for key in stale:
            self._buckets.pop(key, None)
