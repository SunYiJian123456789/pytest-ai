# -*- coding: utf-8 -*-
"""认证与账号：登录负向、坏 token、退出登录失效。

坏 token / 缺 token 用例统一用 new_client() 起干净会话——后端下发
refresh Cookie，共享 api fixture 会带着 Cookie 让 401 用例假绿。
"""
import pytest

from framework.assertions import assert_code, assert_ok
from projects.student_system.config import ACCOUNTS
from projects.student_system.data import cases
from projects.student_system.helpers import uid


@pytest.mark.auth
@pytest.mark.parametrize('username,password,expect_code',
                         cases('login_failures', 'username', 'password', 'expect_code'))
def test_login_rejects_bad_credentials(new_client, username, password, expect_code):
    """错误密码/不存在用户 401；空账号被参数校验拦为 400。"""
    client = new_client()
    result = client.post('/api/auth/login', json_body={
        'username': username, 'password': password,
    })
    assert_code(result, expect_code)


@pytest.mark.auth
@pytest.mark.parametrize('bad_token', ['not-a-token', 'Bearer', '12345'])
def test_me_rejects_malformed_token(new_client, bad_token):
    """格式错误的 token 应被拒（干净会话，不被 Cookie 覆盖）。"""
    result = new_client().get('/api/auth/me', token=bad_token)
    assert_code(result, 401)


@pytest.mark.auth
def test_me_rejects_missing_token(new_client):
    result = new_client().get('/api/auth/me')
    assert_code(result, 401)


@pytest.mark.auth
def test_valid_token_still_passes(new_client, token):
    result = new_client().get('/api/auth/me', token=token)
    assert_ok(result, '合法 token 放行')


@pytest.mark.auth
def test_logout_invalidates_token(new_client):
    """退出后递增 token_version，旧 token 立即失效。

    用临时注册的学生账号，避免 logout 递增共享 teacher/admin 的 token_version
    污染 session 级缓存的 token（真实踩过：后续教师看板用例全部 401）。
    """
    client = new_client()
    username = uid('APILOGOUT')
    registered = client.post('/api/auth/register', json_body={
        'studentNo': username, 'name': '退出测试', 'password': 'Test@123456',
    })
    assert_ok(registered, '注册临时账号')
    # 注册接口只建账号不返回 token（实测 data=null），需再登录
    token = client.login(username, 'Test@123456')
    assert token, '注册后登录未拿到 token'
    assert_ok(client.post('/api/auth/logout', token=token), '退出登录')
    assert_code(client.get('/api/auth/me', token=token), 401, '退出后旧 token 失效')


@pytest.mark.auth
def test_login_response_fields(new_client):
    """登录响应含 token/username/role 且角色正确。"""
    client = new_client()
    username, password = ACCOUNTS['admin']
    token = client.login(username, password)
    assert token, '管理员未返回 token'
    result = client.last_login
    assert_ok(result, '管理员登录')
    for field in ('token', 'username', 'realName', 'role'):
        assert field in result.data, '登录响应缺字段 %s：%s' % (field, result.data)
    assert result.data['role'] == 'ADMIN'


@pytest.mark.auth
def test_captcha_endpoint_is_public(new_client):
    """验证码接口公开可访问；H2 测试实例 enabled=false。"""
    result = new_client().get('/api/auth/captcha')
    assert_ok(result, '验证码接口')
    assert 'enabled' in result.data, result.data


@pytest.mark.auth
def test_password_change_requires_fields(api, token):
    """改密码接口对空体应报参数校验错误。"""
    result = api.post('/api/auth/password', token=token, json_body={})
    assert result.code != 200, '空请求体不该成功：%s' % result
