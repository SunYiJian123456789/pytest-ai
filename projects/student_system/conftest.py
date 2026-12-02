# -*- coding: utf-8 -*-
"""student_system 的 pytest fixtures（业务层）。

换系统时只改本文件与 config.py / helpers.py：内核 framework.* 无需改动。
本模板已接好五套机制（与 shopping 项目能力基线对齐）：

1. 启动体检：后端不可达时一条 ERROR 中止，不让每条用例各报一次 ConnectionRefused；
2. 必填配置：CFG.require() 只登记，缺失项由体检一次性汇总（--collect-only 不受影响）；
3. 缺陷台账：known_defects.yaml + 收集清单双向校验，CI 可加 --check 门禁；
4. 清理：注册式 cleaner + 兜底 sweep（内核二次校验前缀，仅主进程执行）；
5. 多身份隔离：new_client 给每个身份独立 cookie jar，避免 Cookie 优先的后端串号。

标有「按需」的部分按被测系统实际情况补充即可，不补也能 collect / 跑示例用例。
"""
import os
from pathlib import Path

import pytest

from framework import coverage, defects, hooks
from framework.cleanup import CleanupRegistry
from framework.client import ApiClient, Envelope
from framework.config import missing_required
from framework.extract import CaseContext
from framework.preflight import Check, Preflight, Skipped
from framework.state import state
from projects.student_system.config import (
    ACCOUNTS, AUTH, AUTH_USERNAME, BASE_URL, DATA_SOURCE, HEALTH_PATH,
    MODULE_LABELS, PREFLIGHT_TIMEOUT, PROJECT_LABEL, REPORT_NOTES,
    SUCCESS_CODE, TIMEOUT,
)
from projects.student_system.helpers import uid

# 8081 默认实例开启图形验证码；设置 SMS_CAPTCHA_OCR=1 时用本地 OCR 自动填
# captchaId/captchaCode。仅测试环境使用，登录仍走框架 ApiClient.login。
if os.getenv('SMS_CAPTCHA_OCR', '').lower() in ('1', 'true', 'yes'):
    import base64

    import requests

    _CAPTCHA_OCR = __import__('ddddocr').DdddOcr(show_ad=False)
    _ORIGINAL_LOGIN = ApiClient.login

    def _login_with_captcha(self, username, password, **extra):
        last_error = None
        for _ in range(3):
            payload = requests.get(BASE_URL + '/api/auth/captcha',
                                   timeout=TIMEOUT).json()['data']
            image = base64.b64decode(payload['image'].split(',', 1)[1])
            # 每次重试必须同时换 id 与 code，否则旧 id + 新 code 必失败
            extra['captchaId'] = payload['captchaId']
            extra['captchaCode'] = _CAPTCHA_OCR.classification(image)
            try:
                return _ORIGINAL_LOGIN(self, username, password, **extra)
            except AssertionError as exc:
                last_error = exc
        raise last_error

    ApiClient.login = _login_with_captcha


def pytest_configure(config):
    """把项目信息注入报告钩子，并登记覆盖率 / 缺陷台账基准文件。"""
    hooks.configure_report(
        title='STUDENT_SYSTEM 接口自动化测试报告',
        project_label=PROJECT_LABEL,
        module_labels=MODULE_LABELS,
        base_url=BASE_URL,
        data_source=DATA_SOURCE,
        notes=REPORT_NOTES,
        success_code=SUCCESS_CODE,
    )
    # 接口覆盖率基准：data/api_inventory.yaml 登记被测接口（method + path）
    coverage.configure(Path(__file__).parent / 'data' / 'api_inventory.yaml')
    # xfail 缺陷台账：data/known_defects.yaml，project 名隔离收集清单
    defects.configure(Path(__file__).parent / 'data' / 'known_defects.yaml',
                      project='student_system')
    _register_sweeps()


def _register_sweeps():
    """按需：兜底清理，收尾时按本轮测试标识扫描残留。

    与注册式 cleaner 的区别：cleaner 只收用例主动登记的数据；sweep 负责补
    「用例中途异常 / 新人忘了 register」留下的脏数据。内核会在 clean 前二次
    校验 prefixes，discover 扫宽了也删不到真实数据。

    需要时按被测系统的存储方式提供 discover / clean（例如业务 db 模块）：
        register_sweep('测试用户', discover=db.scan_test_keys,
                       clean=db.delete_test_keys,
                       fallback='按前缀扫描的残留删除失败', prefixes=('API',))
    新项目若没有可扫的存储，留空即可——不影响注册式清理。
    """


# ---------- 启动体检 ----------

# 会话态私有槽位：体检登录与 fixture 共用，避免重复登录；名字带项目名防串扰。
_TOKENS: dict = state.namespace('student_system.tokens')


def _client() -> ApiClient:
    """统一构造客户端；响应包装由 Envelope(success_code=...) 适配。"""
    return ApiClient(BASE_URL, TIMEOUT, auth=AUTH,
                     envelope=Envelope(success_code=SUCCESS_CODE))


def _fill_tokens() -> None:
    """三角色各用独立客户端登录一次，写入会话态槽位。

    全部成功才写入，避免留下半套 token 掩盖真正原因；每个角色独立
    ApiClient（独立 Cookie jar），避免 JWT + refresh Cookie 场景串号。
    """
    fresh: dict = {}
    failures = []
    for role, (username, password) in ACCOUNTS.items():
        client = _client()
        try:
            client.login(username, password)
        except AssertionError as exc:
            failures.append('%s（%s）— %s' % (role, username, exc))
            continue
        fresh[role] = client.default_token
        fresh[role + '_info'] = client.last_login.data if client.last_login else None
    if failures:
        raise AssertionError('；'.join(failures))
    fresh['token'] = fresh.get('admin')  # tokens 主身份沿用 admin
    _TOKENS.update(fresh)


def _preflight_checks() -> list:
    """体检项：配置齐备 → 服务可达 → 健康自检 → 登录可用。

    全部只读、快速失败；某项挂掉不影响其余项跑完（一轮把问题说全）。
    前置不满足时抛 Skipped，把「没测」与「测了不通过」分开。
    有数据库的项目可再加一项：用业务 db 模块执行 SELECT 1，
    required 由 config 的 DB_STRICT 决定（本地无库可跳过，CI 必须可用）。
    """
    probe: dict = {}

    def health():
        if 'result' not in probe:
            # 诊断请求不重试、不注入 trace：服务没起时重试只会翻倍等待
            probe_client = ApiClient(BASE_URL, PREFLIGHT_TIMEOUT,
                                     retry_enabled=False, trace_enabled=False)
            probe['result'] = probe_client.get(HEALTH_PATH)
        return probe['result']

    def service_up():
        result = health()
        # Actuator 健康端点是裸 JSON {status:UP}，不走业务信封，只判 HTTP 200
        return result.status == 200

    def config_complete():
        """CFG.require 只登记不抛错，缺项在这里一次性说清。"""
        missing = missing_required()
        if missing:
            raise AssertionError('缺少必填配置：%s（请在 .env 或进程环境变量中补充）'
                                 % '、'.join('%s[%s]' % (key, env)
                                            for key, env in sorted(missing.items())))
        return '必填键齐备'

    def service_reachable():
        result = health()
        if result.status == 0:
            raise AssertionError('无法连接 %s：%s' % (BASE_URL, result.message or '无响应'))
        if result.status != 200:
            raise AssertionError('GET %s → HTTP %s / code %s'
                                 % (HEALTH_PATH, result.status, result.code))
        return 'HTTP 200 · %d ms' % result.elapsed_ms

    def service_healthy():
        if not service_up():
            raise Skipped('后端不可达（见上一项），未执行健康自检')
        data = health().data
        status = data.get('status') if isinstance(data, dict) else None
        if status != 'UP':
            raise AssertionError('健康自检 status=%r，期望 UP' % (status,))
        return 'status=UP'

    def login_ready():
        if not service_up():
            raise Skipped('后端不可达（见上一项），未执行登录校验')
        _fill_tokens()
        return '%s 登录成功' % AUTH_USERNAME

    return [
        Check('必填配置', config_complete,
              hint='照 .env.example 补齐缺项；CI 从 .env.example 生成 .env 即为此项服务'),
        Check('后端可达', service_reachable,
              hint='先启动被测服务，并确认 .env 的 SMS_API_BASE_URL=%s' % BASE_URL),
        Check('服务自检', service_healthy, required=False,
              hint='/api/health 的 status 不是 UP：检查被测服务依赖'),
        Check('登录可用', login_ready,
              hint='核对 .env 的 SMS_USERNAME / SMS_PASSWORD'),
    ]


def pytest_sessionstart(session):
    """收集用例前体检：环境没备好就一条 ERROR 中止，用例零执行。

    --collect-only 不联网；API_PREFLIGHT_ENABLED=0 关闭；
    API_PREFLIGHT_STRICT=0 只告警不中止。
    """
    if session.config.getoption('collectonly', False):
        return
    Preflight(_preflight_checks()).run_or_exit()


# ---------- fixtures ----------

@pytest.fixture(scope='session')
def auth_state():
    """登录态（session 级）：体检时已登录则复用，未体检则在此登录。"""
    if 'token' not in _TOKENS:
        _fill_tokens()
    return dict(_TOKENS)


@pytest.fixture(scope='session')
def token(auth_state):
    return auth_state['token']


@pytest.fixture(scope='session')
def tokens(auth_state):
    """角色 → token 映射：三角色分别登录，互不串号。"""
    return {
        'anonymous': None,
        'admin': auth_state.get('admin'),
        'teacher': auth_state.get('teacher'),
        'student': auth_state.get('student'),
    }


@pytest.fixture
def api(extras, auth_state):
    client = _client()
    if auth_state.get('cookies'):
        client.session.cookies.update(auth_state['cookies'])
    client.default_token = auth_state['token']
    client.extras = extras  # pytest-html 4.x 的 extras fixture
    return client


@pytest.fixture
def new_client():
    """工厂：每次创建独立 cookie jar，给「同时存在多个身份」的用例用。

    越权 / 会话隔离用例不要复用共享的 api fixture——它的 Session 会累积 Set-Cookie。
    用法：a = new_client(token_a); b = new_client(token_b)，各自请求互不串号。
    """
    created = []

    def factory(token=None):
        client = ApiClient(BASE_URL, TIMEOUT, auth=AUTH, default_token=token)
        created.append(client)
        return client

    yield factory
    for client in created:
        client.session.close()


@pytest.fixture
def cleaner(api):
    """注册式清理：业务动作按需登记，teardown 统一执行并写入报告汇总。"""
    instance = CleanupRegistry()
    yield instance
    instance.run()


@pytest.fixture
def ctx(extras):
    """用例内依赖链：remember 记录上游响应值，render 渲染下游请求参数。"""
    return CaseContext(extras=extras)


@pytest.fixture
def scenario_variables(token):
    """场景编排初始变量：${token} 登录态、${uid} 场景唯一串。

    function 作用域保证每条场景独立（xdist 并行不串值）；
    需要多角色时在这里补对应 token 变量。
    """
    return {'token': token, 'uid': uid('SCEN')}


@pytest.fixture(scope='session')
def role_tokens(tokens):
    """权限矩阵的角色 → token 映射；按被测系统角色增减键即可。

    真实多角色项目：把 tokens 拆成独立登录后，这里返回各自的 token。
    """
    return {
        'anonymous': None,
        'admin': tokens.get('admin'),
        'teacher': tokens.get('teacher'),
        'student': tokens.get('student'),
    }
