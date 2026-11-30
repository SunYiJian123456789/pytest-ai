# -*- coding: utf-8 -*-
"""学生系统冒烟：服务可达 + 三角色登录 + 登录后核心接口无 5xx。
数据来源：8083 测试实例（H2）；403 封装在 body.code，用 assert_code 断言。
"""
import pytest

from framework.assertions import assert_ok
from projects.student_system.config import BASE_URL
from projects.student_system.data import cases


@pytest.mark.smoke
def test_service_reachable(api):
    """健康检查：Actuator 返回 2xx 即可，不绑定具体响应结构。"""
    result = api.get('/actuator/health')
    assert 200 <= result.status < 300, result


@pytest.mark.smoke
def test_authenticated_request(api, token):
    """登录后读取当前用户信息：信封与 role 字段校验。"""
    result = api.get('/api/auth/me', token=token)
    assert_ok(result, '读取当前用户')
    assert result.data['role'] in ('ADMIN', 'TEACHER', 'STUDENT'), result.data


@pytest.mark.smoke
@pytest.mark.parametrize('username,password', [
    ('admin', '123456'), ('teacher', '123456'), ('student', '123456'),
])
def test_all_roles_can_login(new_client, username, password):
    """三角色均可用同一密码登录（H2 演示数据）。"""
    client = new_client()
    token = client.login(username, password)
    assert token, '登录未返回 token：%s' % username
    me = client.get('/api/auth/me', token=token)
    assert_ok(me, '登录后读取本人信息')
    assert me.data['username'] == username, me.data


@pytest.mark.smoke
@pytest.mark.parametrize('path', cases('smoke_paths', 'path'))
def test_core_paths_have_no_server_error(api, token, path):
    """登录后的核心 GET 接口不应 5xx（业务 403 不算，只看 HTTP 层）。"""
    result = api.get(path, token=token)
    assert result.status < 500, result


@pytest.mark.smoke
def test_config_points_to_expected_host():
    assert BASE_URL.startswith(('http://', 'https://'))
