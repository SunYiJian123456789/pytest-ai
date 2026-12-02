# -*- coding: utf-8 -*-
"""framework.captcha 的可选登录补丁测试（全部离线，用假 OCR 与假 HTTP）。"""
import base64

from framework import captcha
from framework.client import ApiClient


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _payload(seq):
    img = base64.b64encode(('img-%d' % seq).encode()).decode()
    return {'data': {'captchaId': 'id-%d' % seq, 'image': 'data:image/png;base64,' + img}}


def test_enabled_values():
    assert captcha.enabled('1')
    assert captcha.enabled('TRUE')
    assert captcha.enabled('yes')
    assert captcha.enabled('on')
    assert not captcha.enabled('0')
    assert not captcha.enabled('')
    assert not captcha.enabled(None)


def test_install_is_noop_when_disabled(monkeypatch):
    original = ApiClient.login
    monkeypatch.setattr(captcha.requests, 'get', lambda *a, **k: 1 / 0)
    assert captcha.install_captcha_login(enabled_flag=False, base_url='http://x') is False
    assert ApiClient.login is original


def test_decodes_data_uri_and_plain_base64():
    raw = base64.b64encode(b'abc').decode()
    assert captcha._decode_image('data:image/png;base64,' + raw) == b'abc'
    assert captcha._decode_image(raw) == b'abc'


def test_login_retries_with_fresh_id_and_code(monkeypatch):
    """重试必须同时换 id 与 code；第三次成功。"""
    calls = []

    class _FakeClient:
        def login(self, username, password, **extra):
            calls.append(dict(extra))
            if len(calls) < 3:
                raise AssertionError('验证码错误')
            return 'TOKEN'

    original = _FakeClient.login
    seq = {'n': 0}

    def fake_get(url, timeout):
        seq['n'] += 1
        assert url == 'http://x/api/auth/captcha'
        assert timeout == 3
        return _FakeResponse(_payload(seq['n']))

    class _FakeOcr:
        def classification(self, image):
            return 'code-' + image.decode()

    monkeypatch.setattr(captcha.requests, 'get', fake_get)
    monkeypatch.setattr(captcha, '_INSTALLED', set())
    ok = captcha.install_captcha_login(
        enabled_flag=True, base_url='http://x/', timeout=3,
        client_cls=_FakeClient, ocr_factory=_FakeOcr,
    )
    assert ok is True
    assert _FakeClient.login is not original
    assert _FakeClient().login('u', 'p') == 'TOKEN'
    assert [c['captchaId'] for c in calls] == ['id-1', 'id-2', 'id-3']
    assert [c['captchaCode'] for c in calls] == [
        'code-img-1', 'code-img-2', 'code-img-3',
    ]


def test_install_is_idempotent(monkeypatch):
    class _FakeClient:
        def login(self, username, password, **extra):
            return 'OK'

    monkeypatch.setattr(captcha, '_INSTALLED', set())
    first = captcha.install_captcha_login(
        enabled_flag=True, base_url='http://x', client_cls=_FakeClient,
        ocr_factory=lambda: type('O', (), {'classification': lambda self, b: 'c'})(),
    )
    patched = _FakeClient.login
    second = captcha.install_captcha_login(
        enabled_flag=True, base_url='http://x', client_cls=_FakeClient,
        ocr_factory=lambda: type('O', (), {'classification': lambda self, b: 'c'})(),
    )
    assert (first, second) == (True, False)
    assert _FakeClient.login is patched


def test_raises_last_error_after_retries(monkeypatch):
    class _FakeClient:
        def login(self, username, password, **extra):
            raise AssertionError('始终错误')

    monkeypatch.setattr(captcha.requests, 'get', lambda *a, **k: _FakeResponse(_payload(1)))
    monkeypatch.setattr(captcha, '_INSTALLED', set())
    captcha.install_captcha_login(
        enabled_flag=True, base_url='http://x', retries=2, client_cls=_FakeClient,
        ocr_factory=lambda: type('O', (), {'classification': lambda self, b: 'c'})(),
    )
    try:
        _FakeClient().login('u', 'p')
    except AssertionError as exc:
        assert '始终错误' in str(exc)
    else:
        raise AssertionError('应抛出最后一次登录错误')
