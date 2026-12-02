# -*- coding: utf-8 -*-
"""用户管理：创建 → 更新 → 列表查询 → 删除；含未关联学生账号查询。

账号相关接口作用于全局状态，这里统一用唯一用户名并在 teardown 精确删除，
不触碰 admin/teacher/student 三个共享账号（避免会话间污染）。
"""
import pytest

from framework.assertions import assert_code, assert_ok
from projects.student_system.helpers import uid


def _find_user(api, username):
    result = api.get('/api/users?pageNum=1&pageSize=100')
    assert_ok(result, '查询用户列表')
    for row in (result.data or {}).get('records', []):
        if row.get('username') == username:
            return row['id']
    return None


@pytest.mark.users
def test_user_create_update_delete(api, token, cleaner):
    """用户新增 → 改真实姓名 → 删除全链路。"""
    username = uid('APIUSR')
    created = api.post('/api/users', token=token, json_body={
        'username': username, 'password': 'Test@123456',
        'realName': '接口测试', 'role': 'STUDENT', 'studentId': None,
    })
    assert_ok(created, '新增用户')
    user_id = _find_user(api, username)
    assert user_id, '新增后查询不到用户 %s' % username
    cleaner.register('删除用户 %s' % username,
                     lambda: api.delete('/api/users/%s' % user_id, token=token))

    updated = api.put('/api/users', token=token, json_body={
        'id': user_id, 'realName': '接口测试改名', 'role': 'STUDENT',
        'status': 1, 'studentId': None,
    })
    assert_ok(updated, '更新用户')
    listed = api.get('/api/users?pageNum=1&pageSize=100', token=token)
    assert_ok(listed, '复核用户列表')
    row = next((r for r in listed.data['records'] if r['id'] == user_id), None)
    assert row and row['realName'] == '接口测试改名', '用户更新未生效'

    assert_ok(api.delete('/api/users/%s' % user_id, token=token), '删除用户')
    assert not _find_user(api, username), '删除后仍能查到用户 %s' % username


@pytest.mark.users
def test_unused_student_accounts(api, token):
    """供创建 STUDENT 账号时下拉选择的学生列表。"""
    result = api.get('/api/users/students', token=token)
    assert_ok(result, '查询未关联学生账号')
    assert isinstance(result.data, list), '返回应为列表'


@pytest.mark.users
def test_cannot_delete_initial_admin(api, token):
    """初始管理员不可删除——业务码 400。"""
    users = api.get('/api/users?pageNum=1&pageSize=100', token=token)
    assert_ok(users, '查询用户列表')
    admins = [r for r in (users.data or {}).get('records', []) if r.get('role') == 'ADMIN']
    assert admins, '无管理员账号可测删除保护'
    result = api.delete('/api/users/%s' % admins[0]['id'], token=token)
    assert_code(result, 400, '初始管理员不可删除')


@pytest.mark.users
def test_toggle_status_and_reset_password(api, token, cleaner):
    """状态切换 + 重置密码：作用于临时账号，不碰共享角色。"""
    username = uid('APISTS')
    created = api.post('/api/users', token=token, json_body={
        'username': username, 'password': 'Test@123456',
        'realName': '状态测试', 'role': 'STUDENT', 'studentId': None,
    })
    assert_ok(created, '新增临时用户')
    user_id = _find_user(api, username)
    assert user_id, '新增后查询不到用户 %s' % username
    cleaner.register('删除状态测试用户 %s' % username,
                     lambda: api.delete('/api/users/%s' % user_id, token=token))

    # status 用 query 参数（源码 @RequestParam Integer status）
    assert_ok(api.put('/api/users/%s/status?status=0' % user_id, token=token),
              '停用用户')
    assert_ok(api.put('/api/users/%s/status?status=1' % user_id, token=token),
              '启用用户')

    # 重置密码：必须 8 位且字母数字混合（PasswordPolicy）
    reset = api.put('/api/users/%s/password' % user_id, token=token,
                    json_body={'password': 'Reset@2026'})
    assert_ok(reset, '重置密码')
    weak = api.put('/api/users/%s/password' % user_id, token=token,
                   json_body={'password': '123456'})
    assert_code(weak, 400, '弱密码应被密码策略拒绝')
