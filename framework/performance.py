# -*- coding: utf-8 -*-
"""轻量性能压测层（不引入第三方依赖）。

设计约束：

- ``ApiClient`` 内部的 ``requests.Session`` 不是线程安全的，所以 ``run_load``
  接受一个 factory，每个并发槽位各自创建客户端（与业务项目的 new_client 对齐）；
- 成功判定复用 ``coverage_success``：JSON 看业务信封，二进制看 HTTP 2xx；
- 绝对毫秒阈值经 ``sla_scale`` 放宽，慢机器 / CI 不会因为硬件差异 flaky；
- 默认不进回归，由业务项目用独立 mark + 环境变量控制启用。
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from time import perf_counter

from framework.assertions import sla_scale
from framework.client import coverage_success


@dataclass
class LoadResult:
    endpoint: str
    total: int
    successes: int
    failures: int
    concurrency: int
    wall_seconds: float
    elapsed_ms: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        return self.successes / self.total if self.total else 0.0

    def percentile(self, p: float) -> float:
        if not self.elapsed_ms:
            return 0.0
        values = sorted(self.elapsed_ms)
        pos = (len(values) - 1) * min(max(p, 0.0), 1.0)
        lo = int(pos)
        hi = min(lo + 1, len(values) - 1)
        return values[lo] + (values[hi] - values[lo]) * (pos - lo)

    @property
    def p50(self) -> float:
        return self.percentile(0.50)

    @property
    def p95(self) -> float:
        return self.percentile(0.95)

    @property
    def p99(self) -> float:
        return self.percentile(0.99)

    @property
    def rps(self) -> float:
        return self.total / self.wall_seconds if self.wall_seconds > 0 else 0.0

    def summary(self) -> str:
        return ('%s · %d 请求 / 并发 %d · 成功率 %.1f%% · '
                'P50 %.0fms / P95 %.0fms / P99 %.0fms · %.1f req/s'
                % (self.endpoint, self.total, self.concurrency,
                   self.success_rate * 100, self.p50, self.p95, self.p99, self.rps))


def run_load(factory, method: str, path: str, *, total: int = 30,
             concurrency: int = 4, token=None, **kwargs) -> LoadResult:
    """对同一接口并发发压；factory 每次返回一个独立 ApiClient。

    ``token`` 为 None 时使用各客户端自身的 default_token（factory 决定身份）。
    kwargs 原样透传给 ``ApiClient.request``（params / json_body / files 等）。
    """
    if total <= 0 or concurrency <= 0:
        raise ValueError('total 与 concurrency 必须为正数')
    concurrency = min(concurrency, total)

    def one(_):
        client = factory()
        started = perf_counter()
        try:
            result = client.request(method, path, token=token, **kwargs)
            elapsed = (perf_counter() - started) * 1000
            ok = coverage_success(result)
            return elapsed, ok, None if ok else result.describe()
        except Exception as exc:  # noqa: BLE001 - 压测层要统计异常而不是中断整轮
            elapsed = (perf_counter() - started) * 1000
            return elapsed, False, '%s: %s' % (type(exc).__name__, exc)
        finally:
            session = getattr(client, 'session', None)
            close = getattr(session, 'close', None)
            if callable(close):
                close()

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(pool.map(one, range(total)))
    wall = perf_counter() - started

    return LoadResult(
        endpoint='%s %s' % (method.upper(), path),
        total=total,
        successes=sum(1 for _, ok, _ in rows if ok),
        failures=sum(1 for _, ok, _ in rows if not ok),
        concurrency=concurrency,
        wall_seconds=wall,
        elapsed_ms=[elapsed for elapsed, _, _ in rows],
        errors=[error for _, _, error in rows if error],
    )


def assert_load(result: LoadResult, *, min_success_rate: float = 0.95,
                max_p95_ms: float = 1000.0, max_p99_ms: float = 2000.0,
                hint: str = '') -> LoadResult:
    """按成功率与分位耗时判定压测结果；绝对阈值按 API_SLA_SCALE 放宽。"""
    label = hint or result.endpoint
    scale = sla_scale()
    errors = '；'.join(result.errors[:3]) or '无'
    assert result.success_rate >= min_success_rate, (
        '%s：成功率 %.1f%% 低于 %.1f%%（失败 %d/%d）→ %s'
        % (label, result.success_rate * 100, min_success_rate * 100,
           result.failures, result.total, errors)
    )
    assert result.p95 <= max_p95_ms * scale, (
        '%s：P95 %.0fms 超出预算 %.0fms（基准 %.0fms × API_SLA_SCALE %.2f）'
        % (label, result.p95, max_p95_ms * scale, max_p95_ms, scale)
    )
    assert result.p99 <= max_p99_ms * scale, (
        '%s：P99 %.0fms 超出预算 %.0fms（基准 %.0fms × API_SLA_SCALE %.2f）'
        % (label, result.p99, max_p99_ms * scale, max_p99_ms, scale)
    )
    return result
