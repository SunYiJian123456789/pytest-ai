# -*- coding: utf-8 -*-
"""学籍与教学核心：学生新增/更新/导出、课程详情/引用、考试更新、成绩更新/网格/导出、班级引用。"""
import pytest

from framework.assertions import assert_code, assert_ok, assert_status
from projects.student_system.helpers import uid


def _find(api, path, key, value):
    result = api.get('%s?pageNum=1&pageSize=100' % path)
    assert_ok(result, '查询 %s' % path)
    for row in (result.data or {}).get('records', []):
        if row.get(key) == value:
            return row['id']
    return None


@pytest.mark.academic
def test_student_create_update_and_export(api, token, cleaner):
    """学生新增 → 更新 → 导出（CSV/XLSX 二进制只判 HTTP 200）。"""
    student_no = str(20269000 + int(uid('')[:3], 16) % 900)
    name = uid('APISTU')
    created = api.post('/api/students', token=token, json_body={
        'studentNo': student_no, 'name': name, 'gender': '男',
        'classId': 1, 'major': '软件工程', 'phone': '13800000000',
        'enrollmentDate': '2026-09-01', 'status': 1,
    })
    assert_ok(created, '新增学生')
    student_id = _find(api, '/api/students', 'name', name)
    assert student_id, '新增后查询不到学生 %s' % name
    cleaner.register('删除学生 %s' % name,
                     lambda _id=student_id: api.delete('/api/students/%s' % _id, token=token))

    updated = api.put('/api/students', token=token, json_body={
        'id': student_id, 'studentNo': student_no, 'name': name,
        'gender': '男', 'classId': 1, 'major': '计算机科学',
        'phone': '13800000000', 'enrollmentDate': '2026-09-01', 'status': 1,
    })
    assert_ok(updated, '更新学生')
    assert_status(api.get('/api/students/export', token=token), 200, '导出学生')


@pytest.mark.academic
def test_course_detail_and_references(api, token):
    """课程详情 + 被引用检查（删除前置校验）。"""
    listed = api.get('/api/courses?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询课程列表')
    rows = (listed.data or {}).get('records', [])
    assert rows, '课程列表为空，无法测详情'
    course_id = rows[0]['id']
    detail = api.get('/api/courses/%s' % course_id, token=token)
    assert_ok(detail, '课程详情')
    refs = api.get('/api/courses/%s/references' % course_id, token=token)
    assert_ok(refs, '课程引用检查')


@pytest.mark.academic
def test_class_references(api, token):
    """班级被引用检查。"""
    listed = api.get('/api/classes?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询班级列表')
    rows = (listed.data or {}).get('records', [])
    assert rows, '班级列表为空'
    assert_ok(api.get('/api/classes/%s/references' % rows[0]['id'], token=token),
              '班级引用检查')


@pytest.mark.academic
def test_exam_update_and_delete(api, token, cleaner):
    """考试新增 → 更新（examType 用源码枚举）→ 删除全链路。"""
    name = uid('APIEXAM')
    created = api.post('/api/exams', token=token, json_body={
        'name': name, 'examType': '月考', 'semester': '2026-1',
        'examDate': '2026-12-31', 'remark': '接口测试',
    })
    assert_ok(created, '新增考试')
    exam_id = _find(api, '/api/exams', 'name', name)
    assert exam_id, '新增后查询不到考试 %s' % name
    cleaner.register('删除考试 %s' % name,
                     lambda _id=exam_id: api.delete('/api/exams/%s' % _id, token=token)
                     if exam_id else None)

    updated = api.put('/api/exams', token=token, json_body={
        'id': exam_id, 'name': name, 'examType': '期中',
        'semester': '2026-1', 'examDate': '2026-12-30', 'remark': '接口测试更新',
    })
    assert_ok(updated, '更新考试')

    bad_type = api.put('/api/exams', token=token, json_body={
        'id': exam_id, 'name': name, 'examType': '非法类型',
        'semester': '2026-1', 'examDate': '2026-12-30',
    })
    assert_code(bad_type, 500, '非法考试类型应被拒绝')

    assert_ok(api.delete('/api/exams/%s' % exam_id, token=token), '删除考试')


@pytest.mark.academic
def test_grade_update_grid_and_export(api, token):
    """成绩更新、网格批量保存、成绩导出。"""
    listed = api.get('/api/grades?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询成绩列表')
    rows = (listed.data or {}).get('records', [])
    assert rows, '成绩列表为空'
    row = rows[0]
    updated = api.put('/api/grades', token=token, json_body={
        'id': row['id'], 'studentId': row['studentId'], 'courseId': row['courseId'],
        'score': 91.5, 'semester': row.get('semester') or '2026-1',
        'examDate': '2026-12-31', 'remark': '接口测试',
    })
    assert_ok(updated, '更新成绩')

    grid = api.post('/api/grades/grid', token=token, json_body={
        'examId': row.get('examId') or 1, 'examName': 'API网格考试',
        'examDate': '2026-12-31', 'semester': '2026-1', 'cells': [],
    })
    assert_ok(grid, '成绩网格批量保存（空表）')
    assert_status(api.get('/api/grades/export', token=token), 200, '导出成绩')
