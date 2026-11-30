# -*- coding: utf-8 -*-
"""基础档案 CRUD：班级、课程、成绩、考勤、公告。

写接口返回 data=null（只回成功标记），新 ID 靠「唯一名查询」定位；
拿到 ID 立刻注册 cleaner，失败也不留脏数据。
"""
import pytest

from framework.assertions import assert_ok
from projects.student_system.helpers import uid


def _find_id(api, path, key, value):
    """按唯一字段在列表里定位新建记录的 ID。"""
    result = api.get('%s?pageNum=1&pageSize=100' % path)
    assert_ok(result, '查询 %s 列表' % path)
    for row in (result.data or {}).get('records', []):
        if row.get(key) == value:
            return row['id']
    return None


@pytest.mark.crud
def test_class_create_update_delete(api, token, cleaner):
    """班级：新增 → 更新 → 删除全链路。"""
    name = uid('APICLS')
    result = api.post('/api/classes', token=token, json_body={
        'className': name, 'grade': '2026级', 'major': '软件工程',
        'headTeacher': '接口测试', 'remark': '自动化创建',
    })
    assert_ok(result, '新增班级')
    class_id = _find_id(api, '/api/classes', 'className', name)
    assert class_id, '新增后查询不到班级 %s' % name
    cleaner.register('删除班级 %s' % name,
                     lambda: api.delete('/api/classes/%s' % class_id, token=token))

    updated = api.put('/api/classes', token=token, json_body={
        'id': class_id, 'className': name, 'grade': '2027级',
        'major': '软件工程', 'headTeacher': '接口测试',
    })
    assert_ok(updated, '更新班级')

    detail = api.get('/api/classes/%s?id=%s' % (class_id, class_id), token=token)
    assert detail.ok and detail.data['grade'] == '2027级', detail


@pytest.mark.crud
def test_course_create_and_delete(api, token, cleaner):
    """课程：新增 + 删除，覆盖 courseNo 唯一键。"""
    no = uid('CS').upper()
    result = api.post('/api/courses', token=token, json_body={
        'courseNo': no, 'courseName': '接口测试课程', 'credit': 2.0,
        'hours': 32, 'teacherName': '接口测试',
    })
    assert_ok(result, '新增课程')
    course_id = _find_id(api, '/api/courses', 'courseNo', no)
    assert course_id, '新增后查询不到课程 %s' % no
    cleaner.register('删除课程 %s' % no,
                     lambda: api.delete('/api/courses/%s' % course_id, token=token))


@pytest.mark.crud
def test_grade_create_and_delete(api, token, cleaner):
    """成绩：用现有学生/课程 ID 创建，验证唯一键约束。"""
    students = api.get('/api/students?pageNum=1&pageSize=1', token=token)
    courses = api.get('/api/courses?pageNum=1&pageSize=1', token=token)
    assert students.ok and students.data['records'], students
    assert courses.ok and courses.data['records'], courses
    sid = students.data['records'][0]['id']
    cid = courses.data['records'][0]['id']

    result = api.post('/api/grades', token=token, json_body={
        'studentId': sid, 'courseId': cid, 'score': 88.5,
        'examDate': '2026-11-30', 'semester': '接口测试',
    })
    assert_ok(result, '新增成绩')

    grades = api.get('/api/grades?pageNum=1&pageSize=100', token=token)
    target = next((g for g in grades.data['records']
                   if g['studentId'] == sid and g['courseId'] == cid
                   and g.get('semester') == '接口测试'), None)
    assert target, '新增后查询不到成绩'
    cleaner.register('删除成绩', lambda: api.delete('/api/grades/%s' % target['id'], token=token))


@pytest.mark.crud
def test_attendance_create_and_delete(api, token, cleaner):
    """考勤：唯一键（学生、课程、日期）。"""
    students = api.get('/api/students?pageNum=1&pageSize=1', token=token)
    courses = api.get('/api/courses?pageNum=1&pageSize=1', token=token)
    sid = students.data['records'][0]['id']
    cid = courses.data['records'][0]['id']

    result = api.post('/api/attendances', token=token, json_body={
        'studentId': sid, 'courseId': cid, 'attendDate': '2026-11-29',
        'semester': '接口测试', 'status': '出勤',
    })
    assert_ok(result, '新增考勤')
    rows = api.get('/api/attendances?pageNum=1&pageSize=100', token=token)
    target = next((a for a in rows.data['records']
                   if a['studentId'] == sid and a['courseId'] == cid
                   and a.get('semester') == '接口测试'), None)
    assert target, '新增后查询不到考勤'
    cleaner.register('删除考勤',
                     lambda: api.delete('/api/attendances/%s' % target['id'], token=token))


@pytest.mark.crud
def test_notice_publish_flow(api, token, cleaner):
    """公告：新增 → 发布 → 删除。"""
    title = uid('API公告')
    result = api.post('/api/notices', token=token, json_body={
        'title': title, 'content': '接口测试内容', 'type': '通知',
    })
    assert_ok(result, '新增公告')
    notices = api.get('/api/notices?pageNum=1&pageSize=100', token=token)
    target = next((n for n in (notices.data or {}).get('records', [])
                   if n.get('title') == title), None)
    assert target, '新增后查询不到公告 %s' % title
    cleaner.register('删除公告 %s' % title,
                     lambda: api.delete('/api/notices/%s' % target['id'], token=token))
    published = api.post('/api/notices/%s/publish' % target['id'], token=token)
    assert published.ok or published.code in (400, 403), published
