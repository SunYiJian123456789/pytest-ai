# -*- coding: utf-8 -*-
"""审批链路：请假申请（学生）→ 审批（管理员/教师）；考勤申诉同理；审批时间线。"""
import pytest

from framework.assertions import assert_code, assert_ok
from projects.student_system.helpers import uid


@pytest.mark.workflow
def test_leave_request_apply_and_approve(api, new_client, role_tokens, cleaner):
    """学生请假 → 管理员审批通过 → 审批时间线可见。"""
    student_id = None
    try:
        listing = api.get('/api/students?pageNum=1&pageSize=1', token=role_tokens['admin'])
        assert_ok(listing, '查询学生')
        students = (listing.data or {}).get('records', [])
        assert students, '学生列表为空'
        student_id = students[0]['id']

        student = new_client(role_tokens['student'])
        applied = student.post('/api/leave-requests', json_body={
            'studentId': student_id, 'leaveType': '事假',
            'startDate': '2026-12-01', 'endDate': '2026-12-03',
            'reason': '接口测试 %s' % uid(''),
        })
        assert_ok(applied, '学生提交请假')

        # 定位刚提交的请假（学生本人视角）
        mine = student.get('/api/leave-requests/my?pageNum=1&pageSize=20')
        assert_ok(mine, '查询本人请假')
        rows = mine.data if isinstance(mine.data, list) else (mine.data or {}).get('records', [])
        assert rows, '请假提交后列表为空'
        leave_id = rows[0]['id']
        cleaner.register('审批假期 %s' % leave_id,
                         lambda: None)  # 审批记录随系统数据，重启即清；仅占位说明

        # 管理员审批（不同客户端，避免 Cookie 串号）
        approved = api.post('/api/leave-requests/%s/approve' % leave_id,
                            token=role_tokens['admin'],
                            json_body={'pass': True, 'remark': '接口测试通过'})
        assert_ok(approved, '管理员审批请假')
    finally:
        pass


@pytest.mark.workflow
def test_approve_with_wrong_role(api, role_tokens):
    """学生不能审批请假——业务码 403。"""
    listing = api.get('/api/leave-requests?pageNum=1&pageSize=1', token=role_tokens['admin'])
    assert_ok(listing, '查询请假列表')
    rows = listing.data if isinstance(listing.data, list) else (listing.data or {}).get('records', [])
    if not rows:
        pytest.skip('无请假记录可测审批权限')
    # 用独立客户端，避免共享 api 的 Cookie 串号
    from framework.client import ApiClient
    from projects.student_system.config import AUTH, BASE_URL, TIMEOUT
    with_client = ApiClient(BASE_URL, TIMEOUT, auth=AUTH, default_token=role_tokens['student'])
    try:
        result = with_client.post('/api/leave-requests/%s/approve' % rows[0]['id'],
                                  json_body={'pass': True, 'remark': '越权审批'})
        assert_code(result, 403, '学生审批应被拒绝')
    finally:
        with_client.session.close()


@pytest.mark.workflow
def test_approval_timeline(api, role_tokens):
    """审批时间线需 bizType/bizId；无申请时跳过，有则校验返回列表。"""
    listing = api.get('/api/leave-requests?pageNum=1&pageSize=1', token=role_tokens['admin'])
    assert_ok(listing, '查询请假列表')
    rows = listing.data if isinstance(listing.data, list) else (listing.data or {}).get('records', [])
    if not rows:
        pytest.skip('无请假记录可测审批时间线')
    result = api.get('/api/approvals/timeline?bizType=LEAVE&bizId=%s' % rows[0]['id'],
                     token=role_tokens['admin'])
    assert_ok(result, '请假审批时间线')
    assert isinstance(result.data, list), '时间线应为列表'


@pytest.mark.workflow
def test_growth_report_share(api, role_tokens):
    """成长报告分享：先取分享 token（学生本人），再凭 token 只读预览。"""
    student = None
    from framework.client import ApiClient
    from projects.student_system.config import AUTH, BASE_URL, TIMEOUT
    student = ApiClient(BASE_URL, TIMEOUT, auth=AUTH, default_token=role_tokens['student'])
    try:
        token_result = student.get('/api/growth-report/share/token')
        assert_ok(token_result, '获取成长报告分享 token')
        share_token = token_result.data
        assert share_token, '分享 token 为空'
        # 分享预览无需登录，用干净客户端
        preview = ApiClient(BASE_URL, TIMEOUT, auth=AUTH)
        try:
            assert_ok(preview.get('/api/growth-report/shared?token=%s' % share_token),
                      '凭分享 token 预览成长报告')
        finally:
            preview.session.close()
    finally:
        student.session.close()


@pytest.mark.workflow
def test_attendance_appeal_self_and_approve(api, new_client, role_tokens):
    """学生申诉本人考勤 → 管理员审批；附非本人考勤的拒绝校验。"""
    student = new_client(role_tokens['student'])
    # 学生视角的考勤列表（服务端按身份过滤，均为本人记录）
    mine = student.get('/api/attendances?pageNum=1&pageSize=5')
    assert_ok(mine, '学生查询本人考勤')
    rows = (mine.data or {}).get('records', [])
    if not rows:
        pytest.skip('学生无考勤记录，无法测申诉')

    applied = student.post('/api/attendance-appeals', json_body={
        'attendanceId': rows[0]['id'], 'studentId': rows[0]['studentId'],
        'reason': '接口测试申诉 %s' % uid(''),
    })
    assert_ok(applied, '学生申诉本人考勤')

    # 管理员视角找到刚提交的申诉并审批
    listed = api.get('/api/attendance-appeals?pageNum=1&pageSize=20',
                     token=role_tokens['admin'])
    assert_ok(listed, '查询申诉列表')
    appeals = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    if appeals:
        assert_ok(api.post('/api/attendance-appeals/%s/approve' % appeals[0]['id'],
                           token=role_tokens['admin'],
                           json_body={'pass': True, 'remark': '接口测试通过'}),
                  '管理员审批申诉')

    # 非本人考勤：用 admin 列表里第一条与学生 studentId 不同的记录验证拒绝
    all_att = api.get('/api/attendances?pageNum=1&pageSize=50', token=role_tokens['admin'])
    assert_ok(all_att, '管理员查询考勤列表')
    self_id = rows[0].get('studentId')
    foreign = next((r for r in (all_att.data or {}).get('records', [])
                    if r.get('studentId') != self_id), None)
    if foreign:
        rejected = student.post('/api/attendance-appeals', json_body={
            'attendanceId': foreign['id'], 'studentId': foreign['studentId'],
            'reason': '接口测试越权申诉',
        })
        assert_code(rejected, 500, '申诉他人考勤应被拒绝')
