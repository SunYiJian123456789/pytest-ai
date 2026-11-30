# -*- coding: utf-8 -*-
"""补漏：考勤/课程/公告的 UPDATE、公告/通知单条已读、文件 inline 预览。"""
import pytest

from framework.assertions import assert_ok


def _first_row(api, path, token):
    result = api.get('%s?pageNum=1&pageSize=5' % path, token=token)
    assert_ok(result, '查询 %s' % path)
    rows = result.data if isinstance(result.data, list) else (result.data or {}).get('records', [])
    return rows[0] if rows else None


@pytest.mark.crud
def test_attendance_update(api, token):
    """考勤更新：取现有记录原样回写（改备注），验证 PUT 链路。"""
    row = _first_row(api, '/api/attendances', token)
    if not row:
        pytest.skip('无考勤记录')
    body = {k: row[k] for k in ('id', 'studentId', 'courseId', 'status')
            if k in row and row[k] is not None}
    body.update({'semester': row.get('semester') or '2026-1',
                 'attendDate': str(row.get('attendDate') or '2026-12-01'),
                 'remark': '接口测试更新'})
    assert_ok(api.put('/api/attendances', token=token, json_body=body), '更新考勤')


@pytest.mark.crud
def test_course_update(api, token):
    """课程更新：取现有记录原样回写。"""
    row = _first_row(api, '/api/courses', token)
    if not row:
        pytest.skip('无课程记录')
    body = {k: row[k] for k in ('id', 'courseNo', 'courseName', 'credit', 'hours')
            if k in row and row[k] is not None}
    body['teacherName'] = row.get('teacherName') or '接口测试'
    body['remark'] = '接口测试更新'
    assert_ok(api.put('/api/courses', token=token, json_body=body), '更新课程')


@pytest.mark.crud
def test_notice_update_and_single_read(api, token):
    """公告更新 + 单条已读（用新建公告，避免动共享数据）。"""
    created = api.post('/api/notices', token=token, json_body={
        'title': '接口测试公告', 'content': '接口测试内容', 'noticeType': '通知',
        'targetRoles': 'ALL',
    })
    assert_ok(created, '新增公告')
    listed = api.get('/api/notices?pageNum=1&pageSize=50', token=token)
    assert_ok(listed, '查询公告列表')
    notice_id = next((r['id'] for r in (listed.data or {}).get('records', [])
                      if r.get('title') == '接口测试公告'), None)
    assert notice_id, '新增后查询不到公告'
    assert_ok(api.put('/api/notices', token=token, json_body={
        'id': notice_id, 'title': '接口测试公告改', 'content': '接口测试内容改',
        'noticeType': '通知', 'targetRoles': 'ALL',
    }), '更新公告')
    assert_ok(api.post('/api/notices/%s/read' % notice_id, token=token), '标记公告已读')


@pytest.mark.notification
def test_notification_single_read(api, token):
    """站内通知单条已读：列表为空时先触发作业催交造通知。"""
    listed = api.get('/api/notifications?pageNum=1&pageSize=10', token=token)
    assert_ok(listed, '查询通知列表')
    rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    if not rows:
        # 作业催交会向未提交学生推送站内通知
        homework = api.get('/api/homeworks?pageNum=1&pageSize=1', token=token)
        assert_ok(homework, '查询作业')
        items = (homework.data or {}).get('records', [])
        if not items:
            pytest.skip('无作业可触发通知')
        api.post('/api/homeworks/%s/remind' % items[0]['id'], token=token)
        listed = api.get('/api/notifications?pageNum=1&pageSize=10', token=token)
        assert_ok(listed, '复核通知列表')
        rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    if not rows:
        pytest.skip('触发催交后仍无站内通知')
    assert_ok(api.post('/api/notifications/%s/read' % rows[0]['id'], token=token),
              '标记通知已读')


@pytest.mark.export
def test_file_inline_preview(api, token):
    """文件 inline 预览：Demo 文件不存在时返回 404，接口本身可达。"""
    result = api.get('/api/files/inline/demo', token=token)
    assert result.status in (200, 404), 'inline 预览应返回 200 或 404'
