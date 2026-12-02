# -*- coding: utf-8 -*-
"""图形验证码登录补丁（按开关启用，属于框架内核能力）。

被测实例开启图形验证码时，登录接口除账号密码外还要求 captchaId / captchaCode。
本模块把学生系统 8081 实例上验证过的补丁做成可复用函数：项目 conftest 在
`<PREFIX>CAPTCHA_OCR=1` 时调用一次，即可让该项目所有 ApiClient.login 自动
取验证码、OCR 识别并填充，失败时连同 id 一起换新重试。

用法（项目 conftest.py 顶部，import 之后）：
    from framework.captcha import install_captcha_login

    install_captcha_login(
        enabled=CFG.get('CAPTCHA_OCR', '') in ('1', 'true', 'yes'),
        base_url=BASE_URL, timeout=TIMEOUT,
        captcha_path=CFG.get('CAPTCHA_PATH', '/api/auth/captcha'),
    )

设计要点：
- enabled=False 时完全 no-op，不 import ddddocr、不改 ApiClient（默认零副作用）；
- 只 patch 一次（幂等），多项目 conftest 并存不会层层嵌套；
- 重试必须同时换 id 与 code：旧 id + 新 code 一定失败；
- OCR 依赖按需加载，未安装时给出明确安装提示；
- 仅测试环境使用，依赖真实图像识别，不保证 100% 成功。
"""
from __future__ import annotations

import base64
from typing import Any, Callable

import requests

from framework.client import ApiClient

_TRUTHY = ('1', 'true', 'yes', 'on')
_INSTALLED: set[int] = set()


def enabled(value: Any) -> bool:
    """把环境变量值（字符串/布尔）转成是否开启。"""
    return str(value).strip().lower() in _TRUTHY


def install_captcha_login(
        *,
        enabled_flag: bool,
        base_url: str,
        timeout: float = 10.0,
        captcha_path: str = '/api/auth/captcha',
        id_field: str = 'captchaId',
        code_field: str = 'captchaCode',
        image_field: str = 'image',
        retries: int = 3,
        client_cls: type[ApiClient] = ApiClient,
        ocr_factory: Callable[[], Any] | None = None) -> bool:
    """给 ApiClient.login 安装验证码补丁；返回是否真的安装。

    enabled_flag 为 False 时不动任何东西。重复调用同一 client_cls 只安装一次。
    ocr_factory 供测试注入假 OCR；生产走 ddddocr.DdddOcr(show_ad=False)。
    """
    if not enabled_flag or id(client_cls) in _INSTALLED:
        return False

    original_login = client_cls.login

    def login_with_captcha(self, username, password, **extra):
        factory = ocr_factory or _default_ocr_factory
        ocr = factory()
        last_error: AssertionError | None = None
        for _ in range(max(1, retries)):
            payload = _fetch_captcha(base_url, captcha_path, timeout)
            extra[id_field] = payload[id_field]
            extra[code_field] = ocr.classification(_decode_image(payload[image_field]))
            try:
                return original_login(self, username, password, **extra)
            except AssertionError as exc:
                last_error = exc
        raise last_error  # type: ignore[misc]

    client_cls.login = login_with_captcha
    _INSTALLED.add(id(client_cls))
    return True


def _default_ocr_factory():
    try:
        import ddddocr  # 可选依赖，不在默认 requirements 中
    except ImportError as exc:
        raise RuntimeError(
            '已开启验证码 OCR，但缺少 ddddocr。请执行 pip install -r requirements-ocr.txt'
        ) from exc
    return ddddocr.DdddOcr(show_ad=False)


def _fetch_captcha(base_url: str, path: str, timeout: float) -> dict:
    """取验证码；兼容裸 JSON 与 {code,data} 业务信封两种响应。"""
    result = requests.get(base_url.rstrip('/') + '/' + path.lstrip('/'), timeout=timeout)
    result.raise_for_status()
    body = result.json()
    payload = body.get('data', body) if isinstance(body, dict) else None
    if not isinstance(payload, dict):
        raise ValueError('验证码接口响应不是对象：%r' % (body,))
    return payload


def _decode_image(image: str) -> bytes:
    """兼容 data URI（data:image/...;base64,xxx）与裸 base64。"""
    if ',' in image and image.lstrip().lower().startswith('data:'):
        image = image.split(',', 1)[1]
    return base64.b64decode(image)
