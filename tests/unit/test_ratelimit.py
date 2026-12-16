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


def test_prune_drops_idle_full_buckets_at_capacity():
    """桶数量触顶时，长期闲置且已回满的来源要清掉，防伪造 IP 撑爆内存。"""
    limiter = TokenBucketLimiter(per_minute=60, burst=2)
    limiter._max_keys = 1

    limiter.consume("旧来源", cost=2, now=0.0)  # 先打空
    limiter.consume("旧来源", cost=0, now=200.0)  # 回满并记录更新时间
    assert limiter._buckets["旧来源"].tokens == limiter.capacity

    limiter.consume("新来源", now=300.0)

    assert "旧来源" not in limiter._buckets
    assert "新来源" in limiter._buckets


def test_prune_keeps_recent_buckets():
    """刚活跃过的桶要保留，不能因为触顶就误伤正常用户。"""
    limiter = TokenBucketLimiter(per_minute=60, burst=2)
    limiter._max_keys = 1

    limiter.consume("活跃来源", now=0.0)
    limiter.consume("新来源", now=30.0)  # 上一个桶只闲置 30 秒

    assert "活跃来源" in limiter._buckets
    assert "新来源" in limiter._buckets


def test_prune_keeps_idle_but_unfilled_buckets():
    """没回满说明配额还没恢复，删掉反而让它瞬间拿到满桶，故保留。"""
    limiter = TokenBucketLimiter(per_minute=60, burst=2)
    limiter._max_keys = 1

    limiter.consume("打空来源", cost=2, now=0.0)
    limiter.consume("新来源", now=300.0)  # 闲置 300 秒但令牌仍是 0

    assert "打空来源" in limiter._buckets
