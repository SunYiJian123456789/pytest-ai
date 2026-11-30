# -*- coding: utf-8 -*-
"""作业教学链路：教师创建 → 学生提交 → 教师查看提交/批改/批量批改/催交 → 删除。"""
import pytest

from framework.assertions import assert_ok
from projects.student_system.helpers import uid


def _teacher_client(role_tokens):
    """用 admin 建/改作业：teacher 账号未必有目标班级的任教范围。"""
    from framework.client import ApiClient
    from projects.student_system.config import AUTH, BASE_URL, TIMEOUT
    return ApiClient(BASE_URL, TIMEOUT, auth=AUTH, default_token=role_tokens['admin'])


@pytest.mark.homework
def test_homework_full_flow(api, new_client, role_tokens, cleaner):
    """作业：教师建 → 学生交 → 教师查/批改/催交 → 删。"""
    teacher = _teacher_client(role_tokens)
    try:
        title = uid('APIHW')
        created = teacher.post('/api/homeworks', json_body={
            'title': title, 'courseId': 1, 'classId': 1,
            'teacherName': '接口测试', 'semester': '2026-1',
            'content': '接口测试作业',
        })
        assert_ok(created, '教师新增作业')
        listing = teacher.get('/api/homeworks?pageNum=1&pageSize=100')
        assert_ok(listing, '查询作业列表')
        hw_id = next((r['id'] for r in (listing.data or {}).get('records', [])
                      if r.get('title') == title), None)
        assert hw_id, '新增后查询不到作业 %s' % title
        cleaner.register('删除作业 %s' % title,
                         lambda _id=hw_id: teacher.delete('/api/homeworks/%s' % _id))

        # 学生提交
        student = new_client(role_tokens['student'])
        submitted = student.post('/api/homeworks/%s/submit' % hw_id, json_body={
            'content': '接口测试提交', 'attachmentUrl': '', 'attachmentFileKey': '',
        })
        assert_ok(submitted, '学生提交作业')

        # 教师查看提交并批改
        subs = teacher.get('/api/homeworks/%s/submissions' % hw_id)
        assert_ok(subs, '教师查看提交列表')
        submissions = subs.data if isinstance(subs.data, list) else []
        assert submissions, '学生提交后提交列表为空'
        sub_id = submissions[0]['id']
        assert_ok(teacher.put('/api/homeworks/submissions/%s/grade' % sub_id,
                              json_body={'score': 88.5, 'comment': '接口测试批改'}),
                  '教师批改作业')

        batch = teacher.put('/api/homeworks/submissions/batch-grade', json_body={
            'items': [{'submissionId': sub_id, 'score': 90, 'comment': '批量批改'}],
        })
        assert_ok(batch, '教师批量批改')

        reminded = teacher.post('/api/homeworks/%s/remind' % hw_id)
        assert_ok(reminded, '教师催交作业')

        # 学生视角：我的提交/统计
        assert_ok(student.get('/api/homeworks/my/submissions'), '我的作业提交')
        assert_ok(student.get('/api/homeworks/my/stats'), '我的作业统计')
    finally:
        teacher.session.close()


@pytest.mark.homework
def test_homework_update_and_delete(api, role_tokens, cleaner):
    """作业更新 + 删除（教师角色）。"""
    teacher = _teacher_client(role_tokens)
    try:
        title = uid('APIHW2')
        created = teacher.post('/api/homeworks', json_body={
            'title': title, 'courseId': 1, 'classId': 1,
            'teacherName': '接口测试', 'semester': '2026-1',
            'content': '接口测试',
        })
        assert_ok(created, '新增作业')
        listing = teacher.get('/api/homeworks?pageNum=1&pageSize=100')
        assert_ok(listing, '查询作业列表')
        hw_id = next((r['id'] for r in (listing.data or {}).get('records', [])
                      if r.get('title') == title), None)
        assert hw_id, '新增后查询不到作业'
        cleaner.register('删除作业 %s' % title,
                         lambda _id=hw_id: teacher.delete('/api/homeworks/%s' % _id)
                         if hw_id else None)

        assert_ok(teacher.put('/api/homeworks', json_body={
            'id': hw_id, 'title': title + '-改', 'courseId': 1, 'classId': 1,
            'teacherName': '接口测试', 'semester': '2026-1',
            'content': '接口测试更新',
        }), '更新作业')

        assert_ok(teacher.delete('/api/homeworks/%s' % hw_id), '删除作业')
        hw_id = None
    finally:
        teacher.session.close()
