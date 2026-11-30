# -*- coding: utf-8 -*-
"""教学业务只读面：成绩/考试/考勤/作业/请假/申诉/课程表/值日/审批。
以管理员身份遍历各模块列表接口，确认信封成功、分页/列表结构正确。
"""
import pytest

from framework.assertions import assert_ok

# (分组, GET 路径) —— 均来自接口文档与 Postman 集合
READ_ENDPOINTS = [
    ('成绩', '/api/grades?pageNum=1&pageSize=5'),
    ('考试', '/api/exams/all'),
    ('考勤', '/api/attendances?pageNum=1&pageSize=5'),
    ('考勤申诉', '/api/attendance-appeals/my?pageNum=1&pageSize=5'),
    ('请假', '/api/leave-requests/my?pageNum=1&pageSize=5'),
    ('作业', '/api/homeworks?pageNum=1&pageSize=5'),
    ('课程表', '/api/timetable?pageNum=1&pageSize=5'),
    ('值日', '/api/duties/today'),
    ('作息', '/api/school-schedule?pageNum=1&pageSize=5'),
    ('学籍异动', '/api/enrollment-changes/my?pageNum=1&pageSize=5'),
    ('教师任教范围', '/api/teacher-scope/teachers'),
    ('综评', '/api/awards?pageNum=1&pageSize=5'),
    ('通知', '/api/notifications/summary'),
]


@pytest.mark.teaching
@pytest.mark.parametrize('group,path', READ_ENDPOINTS, ids=[g for g, _ in READ_ENDPOINTS])
def test_teaching_read_endpoints(api, token, group, path):
    """各教学模块列表接口返回业务成功，data 为 list 或分页对象。"""
    result = api.get(path, token=token)
    assert_ok(result, '%s 列表' % group)
    assert result.data is not None, '%s 返回 data 为空：%s' % (group, result)


@pytest.mark.teaching
def test_export_templates_are_available(api, token):
    """导入模板下载接口均可访问（HTTP 2xx，非 JSON 也接受）。"""
    for path in ('/api/students/import/template', '/api/courses/import/template',
                 '/api/grades/import/template', '/api/attendances/import/template'):
        result = api.get(path, token=token)
        assert 200 <= result.status < 300, '%s 模板下载失败：%s' % (path, result)
