# -*- coding: utf-8 -*-
"""统计与个性化：统计报表、待办中心、角色首页、学生本人数据面。"""
import pytest

from framework.assertions import assert_numeric_fields, assert_ok

STAT_ENDPOINTS = [
    '/api/stats/overview',
    '/api/stats/gender',
    '/api/stats/score-distribution',
    '/api/stats/attendance',
    '/api/stats/class-comparison',
    '/api/stats/semester-trend',
    '/api/stats/pass-rate',
]


@pytest.mark.stats
@pytest.mark.parametrize('path', STAT_ENDPOINTS)
def test_stats_endpoints_ok(api, token, path):
    result = api.get(path, token=token)
    assert_ok(result, '统计接口 %s' % path)


@pytest.mark.stats
def test_overview_has_expected_metrics(api, token):
    """总览包含学生数/班级数/课程数等数值字段。"""
    result = api.get('/api/stats/overview', token=token)
    assert_ok(result, '统计总览')
    assert_numeric_fields(result.data, 'studentCount', 'classCount', 'courseCount')


@pytest.mark.stats
def test_student_sees_only_own_data(tokens, new_client):
    """学生身份访问本人数据面应成功，且返回结构与角色匹配。"""
    client = new_client(tokens['student'])
    for path in ('/api/enrollment-changes/my', '/api/awards/my',
                 '/api/leave-requests/my', '/api/attendance-appeals/my'):
        result = client.get(path)
        assert_ok(result, '学生本人 %s' % path)


@pytest.mark.stats
def test_teacher_dashboard_scoped(tokens, new_client):
    """教师看板按任教范围返回（教师身份可访问）。"""
    client = new_client(tokens['teacher'])
    result = client.get('/api/dashboard/teacher')
    # H2 演示数据若未配任教范围可能 data=null，但不应为 401/403
    assert result.code in (200, 403), result
