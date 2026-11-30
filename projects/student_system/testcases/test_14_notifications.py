# -*- coding: utf-8 -*-
"""通知/公告已读、待办中心、认证辅助（刷新凭证、清空头像）。"""
import pytest

from framework.assertions import assert_code, assert_ok


@pytest.mark.notification
def test_notice_read_flow(api, token):
    """公告未读数 → 标记单条已读 → 全部已读。"""
    assert_ok(api.get('/api/notices/unread-count', token=token), '查询未读公告数')
    listed = api.get('/api/notices?pageNum=1&pageSize=5', token=token)
    assert_ok(listed, '查询公告列表')
    rows = (listed.data or {}).get('records', [])
    if rows:
        assert_ok(api.post('/api/notices/%s/read' % rows[0]['id'], token=token),
                  '标记公告已读')
    assert_ok(api.post('/api/notices/read-all', token=token), '全部公告已读')


@pytest.mark.notification
def test_notification_read_flow(api, token):
    """站内通知已读 → 全部已读。"""
    listed = api.get('/api/notifications?pageNum=1&pageSize=5', token=token)
    assert_ok(listed, '查询通知列表')
    rows = (listed.data or {}).get('records', [])
    if rows:
        assert_ok(api.post('/api/notifications/%s/read' % rows[0]['id'], token=token),
                  '标记通知已读')
    assert_ok(api.post('/api/notifications/read-all', token=token), '全部通知已读')


@pytest.mark.notification
def test_todo_center(api, role_tokens):
    """学生待办中心（学生角色）。"""
    from framework.client import ApiClient
    from projects.student_system.config import AUTH, BASE_URL, TIMEOUT
    student = ApiClient(BASE_URL, TIMEOUT, auth=AUTH, default_token=role_tokens['student'])
    try:
        assert_ok(student.get('/api/my/todo-center'), '学生待办中心')
    finally:
        student.session.close()


@pytest.mark.auth
def test_refresh_without_cookie(new_client):
    """无刷新凭证时 refresh 返回业务码 401。"""
    client = new_client()
    result = client.post('/api/auth/refresh')
    assert_code(result, 401, '无刷新凭证应返回 401')


@pytest.mark.auth
def test_clear_avatar(api, token):
    """清空当前用户头像。"""
    assert_ok(api.delete('/api/auth/avatar', token=token), '清空头像')
