# -*- coding: utf-8 -*-
"""低频接口：导出/文件预览、系统备份/日志清理、任课范围、课程表 CRUD、个人资料。"""
import pytest

from framework.assertions import assert_ok, assert_status


@pytest.mark.export
def test_exports_are_binary(api, token):
    """各导出接口返回文件流——只判 HTTP 200 + Content-Type。"""
    for path in [
        '/api/stats/report/export', '/api/attendances/export',
        '/api/grades/export', '/api/students/export',
    ]:
        result = api.get(path, token=token)
        assert_status(result, 200, '导出 %s' % path)


@pytest.mark.export
def test_import_templates_and_file_demo(api, token):
    """导入模板下载 + 文件预览（demo 文件可能初始不存在，按实际状态断言）。"""
    for path in [
        '/api/duties/import/template',
        '/api/specialties/import/template',
        '/api/timetable/import/template',
        '/api/students/import/template',
    ]:
        assert_status(api.get(path, token=token), 200, '导入模板 %s' % path)
    # demo 文件接口：存在则 200，不存在则业务码 500「文件不存在」
    result = api.get('/api/files/demo', token=token)
    assert result.status == 200, '文件 demo 应返回 HTTP 200'


@pytest.mark.export
def test_system_backup_and_log_cleanup(api, token):
    """数据库备份（SQL 文本）与操作日志清理。"""
    backup = api.get('/api/system/database/backup', token=token)
    assert_status(backup, 200, '数据库备份')
    assert_ok(api.delete('/api/operation-logs/cleanup', token=token), '清理操作日志')


@pytest.mark.config
def test_teacher_scope_create_delete(api, token, cleaner):
    """教师任课：需有效教师账号（role=TEACHER 的 user id）。"""
    users = api.get('/api/users?pageNum=1&pageSize=50', token=token)
    assert_ok(users, '查询用户列表')
    teacher_rows = [r for r in (users.data or {}).get('records', [])
                    if r.get('role') == 'TEACHER']
    assert teacher_rows, '无教师账号可测任课范围'
    # 教师+班级+课程+学期唯一，动态找未占用组合
    existing = api.get('/api/teacher-scope/teachers', token=token)
    assert_ok(existing, '查询已有任课教师')
    current = api.get('/api/teacher-scope?pageNum=1&pageSize=100', token=token)
    assert_ok(current, '查询任课列表')
    rows = current.data if isinstance(current.data, list) else (current.data or {}).get('records', [])
    occupied = {(r.get('teacherId'), r.get('classId'), r.get('courseId'), r.get('semester'))
                for r in rows}
    # 班级/课程 ID 以系统实际数据为准（H2 与真实 MySQL 不一致）
    classes = api.get('/api/classes?pageNum=1&pageSize=100', token=token)
    assert_ok(classes, '查询班级')
    class_ids = [r['id'] for r in (classes.data or {}).get('records', [])]
    courses = api.get('/api/courses?pageNum=1&pageSize=100', token=token)
    assert_ok(courses, '查询课程')
    course_ids = [r['id'] for r in (courses.data or {}).get('records', [])]
    assert class_ids and course_ids, '无班级或课程可测任课范围'
    chosen = None
    for teacher_row in teacher_rows:
        for class_id in class_ids:
            for course_id in course_ids:
                key = (teacher_row['id'], class_id, course_id, '接口测试学期')
                if key not in occupied:
                    chosen = key
                    break
            if chosen:
                break
        if chosen:
            break
    assert chosen, '无空闲任课组合'
    teacher_id, class_id, course_id, semester = chosen

    created = api.post('/api/teacher-scope', token=token, json_body={
        'teacherId': teacher_id, 'classId': class_id, 'courseId': course_id,
        'semester': semester,
    })
    assert_ok(created, '新增教师任课')
    scope_id = created.data
    assert scope_id, '新增任课未返回 ID'
    cleaner.register('删除教师任课 %s' % scope_id,
                     lambda _id=scope_id: api.delete('/api/teacher-scope/%s' % _id, token=token))
    assert_ok(api.delete('/api/teacher-scope/%s' % scope_id, token=token), '删除教师任课')


@pytest.mark.config
def test_timetable_create_update_delete(api, token, cleaner):
    """课程表：班级+星期(1-7)+节次(1-12) 唯一，动态找空位。"""
    listed = api.get('/api/timetable?pageNum=1&pageSize=100', token=token)
    assert_ok(listed, '查询课程表')
    rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    occupied = {(r.get('classId'), r.get('dayOfWeek'), r.get('period')) for r in rows}

    chosen = None
    for class_id in [1, 2, 3]:
        for day in range(1, 8):
            for period in range(1, 13):
                if (class_id, day, period) not in occupied:
                    chosen = (class_id, day, period)
                    break
            if chosen:
                break
        if chosen:
            break
    assert chosen, '无空闲课程表时段'
    class_id, day, period = chosen

    created = api.post('/api/timetable', token=token, json_body={
        'classId': class_id, 'courseId': 1, 'dayOfWeek': day, 'period': period,
        'teacherName': '接口测试', 'room': '测试教室', 'semester': '2026-1',
    })
    assert_ok(created, '新增课程表')
    listed = api.get('/api/timetable?pageNum=1&pageSize=100', token=token)
    assert_ok(listed, '复核课程表')
    rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    current = next((r for r in rows if r.get('classId') == class_id
                    and r.get('dayOfWeek') == day and r.get('period') == period), None)
    assert current, '新增后查询不到课程表记录'
    tt_id = current['id']
    cleaner.register('删除课程表 %s' % tt_id,
                     lambda _id=tt_id: api.delete('/api/timetable/%s' % _id, token=token))

    assert_ok(api.put('/api/timetable', token=token, json_body={
        'id': tt_id, 'classId': class_id, 'courseId': 1,
        'dayOfWeek': day, 'period': period, 'teacherName': '接口测试改',
        'room': '测试教室2', 'semester': '2026-1',
    }), '更新课程表')

    bad = api.post('/api/timetable', token=token, json_body={
        'classId': class_id, 'courseId': 1, 'dayOfWeek': 13, 'period': 1,
    })
    assert_status(bad, 200, '非法星期请求仍有 HTTP 响应')

    assert_ok(api.delete('/api/timetable/%s' % tt_id, token=token), '删除课程表')


@pytest.mark.config
def test_student_profile_update(api, token):
    """学生档案扩展信息更新（管理员/教师权限）。"""
    listed = api.get('/api/students?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询学生')
    students = (listed.data or {}).get('records', [])
    assert students, '无学生可测档案更新'
    result = api.put('/api/profile/student', token=token, json_body={
        'id': students[0]['id'], 'phone': '13900000000',
        'email': 'api@example.com', 'address': '接口测试地址',
    })
    assert_ok(result, '更新学生档案')
