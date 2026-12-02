# -*- coding: utf-8 -*-
"""性能压测层的内核单测：用假客户端验证统计与阈值，不联网。"""
import pytest

from framework.performance import LoadResult, assert_load, run_load


class _FakeSession:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _FakeResult:
    def __init__(self, ok=True):
        self.ok = ok
        self.content_type = 'application/json'
        self.payload = {}

    def describe(self):
        return 'fake result ok=%s' % self.ok


class _FakeClient:
    def __init__(self, ok=True):
        self.ok = ok
        self.session = _FakeSession()

    def request(self, method, path, **kwargs):
        return _FakeResult(self.ok)


def test_run_load_counts_success_and_closes_clients():
    made = []

    def factory():
        client = _FakeClient()
        made.append(client)
        return client

    result = run_load(factory, 'GET', '/x', total=8, concurrency=2)
    assert result.total == 8
    assert result.successes == 8
    assert result.failures == 0
    assert len(result.elapsed_ms) == 8
    assert len(made) == 8
    assert all(client.session.closed for client in made)


def test_run_load_counts_failures():
    result = run_load(lambda: _FakeClient(ok=False), 'GET', '/x',
                      total=4, concurrency=2)
    assert result.successes == 0
    assert result.failures == 4
    assert len(result.errors) == 4


def test_run_load_rejects_invalid_arguments():
    with pytest.raises(ValueError):
        run_load(lambda: _FakeClient(), 'GET', '/x', total=0)
    with pytest.raises(ValueError):
        run_load(lambda: _FakeClient(), 'GET', '/x', concurrency=0)


def test_percentile_and_summary():
    result = LoadResult('GET /x', 4, 4, 0, 2, 0.1, [10, 20, 30, 40])
    assert result.p50 == 25
    assert result.p95 == 38.5
    assert result.rps == 40
    assert '成功率 100.0%' in result.summary()
    assert 'P95 38ms' in result.summary()


def test_assert_load_rejects_low_success_rate():
    result = LoadResult('GET /x', 10, 1, 9, 2, 0.1, [10] * 10,
                        errors=['HTTP 500'] * 9)
    with pytest.raises(AssertionError, match='成功率'):
        assert_load(result)


def test_assert_load_respects_sla_scale(monkeypatch):
    monkeypatch.setenv('API_SLA_SCALE', '2')
    result = LoadResult('GET /x', 10, 10, 0, 2, 0.1, [1500] * 10)
    assert_load(result, max_p95_ms=1000, max_p99_ms=2000)
