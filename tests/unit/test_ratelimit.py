"""令牌桶限流的单元测试。"""

from agent.ratelimit import TokenBucketLimiter


def test_disabled_when_per_minute_is_zero():
    limiter = TokenBucketLimiter(0)
    assert not limiter.enabled
    assert limiter.consume("client", cost=100) == 0.0


def test_burst_then_reject():
    limiter = TokenBucketLimiter(per_minute=60, burst=2)
    assert limiter.consume("client", now=0.0) == 0.0
    assert limiter.consume("client", now=0.0) == 0.0
    wait = limiter.consume("client", now=0.0)
    assert wait > 0


def test_refill_over_time():
    limiter = TokenBucketLimiter(per_minute=60, burst=1)
    assert limiter.consume("client", now=0.0) == 0.0
    assert limiter.consume("client", now=0.0) > 0
    # 60 次/分钟 => 每秒回 1 个令牌。
    assert limiter.consume("client", now=1.0) == 0.0


def test_cost_consumes_more_tokens():
    limiter = TokenBucketLimiter(per_minute=60, burst=2)
    assert limiter.consume("client", cost=2, now=0.0) == 0.0
    assert limiter.consume("client", now=0.0) > 0


def test_keys_are_isolated():
    limiter = TokenBucketLimiter(per_minute=60, burst=1)
    assert limiter.consume("a", now=0.0) == 0.0
    assert limiter.consume("b", now=0.0) == 0.0
    assert limiter.consume("a", now=0.0) > 0


def test_retry_after_is_at_least_one_second():
    limiter = TokenBucketLimiter(per_minute=60, burst=1)
    assert limiter.retry_after(0.1) == 1
    assert limiter.retry_after(1.2) == 2
