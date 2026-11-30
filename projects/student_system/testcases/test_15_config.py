# -*- coding: utf-8 -*-
"""基础配置与字典：字典 CRUD、值周 CRUD、特长 CRUD、奖惩评选/CRUD、菜单配置、作息表、学籍异动。"""
import pytest

from framework.assertions import assert_code, assert_ok, assert_status
from projects.student_system.helpers import uid


def _find(api, path, key, value):
    result = api.get('%s?pageNum=1&pageSize=100' % path)
    assert_ok(result, '查询 %s' % path)
    rows = result.data if isinstance(result.data, list) else (result.data or {}).get('records', [])
    for row in rows:
        if row.get(key) == value:
            return row['id']
    return None


@pytest.mark.config
def test_dict_crud_and_options(api, token):
    """字典：选项查询（需 type）、新增 → 更新 → 删除。"""
    assert_ok(api.get('/api/dicts/options?type=week_type', token=token), '字典选项')
    assert_code(api.get('/api/dicts/options', token=token), 500, '缺 type 应被拒绝')

    code = uid('DICT')
    created = api.post('/api/dicts', token=token, json_body={
        'dictType': 'api_test', 'dictCode': code, 'dictLabel': '接口测试',
        'sort': 99, 'remark': '接口测试',
    })
    assert_ok(created, '新增字典项')
    item_id = _find(api, '/api/dicts', 'dictCode', code)
    assert item_id, '新增后查询不到字典项 %s' % code

    assert_ok(api.put('/api/dicts', token=token, json_body={
        'id': item_id, 'dictType': 'api_test', 'dictCode': code,
        'dictLabel': '接口测试改', 'sort': 98, 'remark': '接口测试更新',
    }), '更新字典项')
    assert_ok(api.delete('/api/dicts/%s' % item_id, token=token), '删除字典项')


@pytest.mark.config
def test_duty_create_update_delete(api, token, cleaner):
    """值周：班级+学生+星期(1-7)+周类型(字典值)；学生+星期唯一，动态找空位。"""
    student_result = api.get('/api/students?pageNum=1&pageSize=20', token=token)
    assert_ok(student_result, '查询学生')
    students = [s for s in (student_result.data or {}).get('records', [])
                if s.get('classId') and s.get('id')]
    assert students, '无带班级的学生可测值周'
    listed = api.get('/api/duties?pageNum=1&pageSize=100', token=token)
    assert_ok(listed, '查询值周列表')
    duty_rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    occupied = {(r.get('studentId'), r.get('dayOfWeek')) for r in duty_rows}

    chosen = None
    for stu in students:
        for day in range(1, 8):
            if (stu['id'], day) not in occupied:
                chosen = (stu, day)
                break
        if chosen:
            break
    assert chosen, '所有学生+星期组合已被占用，无法新增值周'
    student, day = chosen

    created = api.post('/api/duties', token=token, json_body={
        'classId': student['classId'], 'studentId': student['id'],
        'dayOfWeek': day, 'weekType': '每周', 'semester': '2026-1', 'remark': '接口测试',
    })
    assert_ok(created, '新增值周')
    listed = api.get('/api/duties?pageNum=1&pageSize=100', token=token)
    assert_ok(listed, '查询值周列表')
    duty_rows = listed.data if isinstance(listed.data, list) else (listed.data or {}).get('records', [])
    duty_id = next((r['id'] for r in duty_rows
                    if r.get('studentId') == student['id'] and r.get('dayOfWeek') == day), None)
    assert duty_id, '新增后查询不到值周记录'
    cleaner.register('删除值周 %s' % duty_id,
                     lambda _id=duty_id: api.delete('/api/duties/%s' % _id, token=token))

    assert_ok(api.put('/api/duties', token=token, json_body={
        'id': duty_id, 'classId': student['classId'], 'studentId': student['id'],
        'dayOfWeek': day, 'weekType': '单周', 'semester': '2026-1', 'remark': '接口测试改',
    }), '更新值周')

    bad = api.post('/api/duties', token=token, json_body={
        'classId': student['classId'], 'studentId': student['id'],
        'dayOfWeek': day, 'weekType': '非法周类型',
    })
    assert_code(bad, 500, '非法周类型应被拒绝')

    assert_ok(api.delete('/api/duties/%s' % duty_id, token=token), '删除值周')


@pytest.mark.config
def test_specialty_create_update_delete(api, token, cleaner):
    """特长：需学生 + 名称。"""
    listed = api.get('/api/students?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询学生')
    students = (listed.data or {}).get('records', [])
    assert students, '无学生可测特长'
    name = uid('APISPC')
    created = api.post('/api/specialties', token=token, json_body={
        'studentId': students[0]['id'], 'name': name, 'level': '校级',
        'certificate': '接口测试证书', 'remark': '接口测试',
    })
    assert_ok(created, '新增特长')
    spec_id = _find(api, '/api/specialties', 'name', name)
    assert spec_id, '新增后查询不到特长 %s' % name
    cleaner.register('删除特长 %s' % name,
                     lambda _id=spec_id: api.delete('/api/specialties/%s' % _id, token=token))

    assert_ok(api.put('/api/specialties', token=token, json_body={
        'id': spec_id, 'studentId': students[0]['id'], 'name': name,
        'level': '省级', 'certificate': '接口测试证书', 'remark': '接口测试改',
    }), '更新特长')
    assert_status(api.get('/api/specialties/import/template', token=token), 200, '特长导入模板')
    assert_ok(api.delete('/api/specialties/%s' % spec_id, token=token), '删除特长')


@pytest.mark.config
def test_enrollment_change_crud(api, token, cleaner):
    """学籍异动：需学生 + 类型 + 日期。"""
    listed = api.get('/api/students?pageNum=1&pageSize=1', token=token)
    assert_ok(listed, '查询学生')
    students = (listed.data or {}).get('records', [])
    assert students, '无学生可测学籍异动'
    reason = uid('APIENC')
    created = api.post('/api/enrollment-changes', token=token, json_body={
        'studentId': students[0]['id'], 'changeType': '转班',
        'beforeValue': '1班', 'afterValue': '2班', 'reason': reason,
        'changeDate': '2026-12-01', 'remark': '接口测试',
    })
    assert_ok(created, '新增学籍异动')
    result = api.get('/api/enrollment-changes?pageNum=1&pageSize=100', token=token)
    assert_ok(result, '查询学籍异动列表')
    change_id = next((r['id'] for r in (result.data or {}).get('records', [])
                      if r.get('reason') == reason), None)
    assert change_id, '新增后查询不到学籍异动'
    cleaner.register('删除学籍异动 %s' % change_id,
                     lambda _id=change_id: api.delete('/api/enrollment-changes/%s' % _id, token=token))

    assert_ok(api.put('/api/enrollment-changes', token=token, json_body={
        'id': change_id, 'studentId': students[0]['id'], 'changeType': '转专业',
        'beforeValue': '软件工程', 'afterValue': '计算机科学', 'reason': reason,
        'changeDate': '2026-12-02', 'remark': '接口测试改',
    }), '更新学籍异动')
    assert_ok(api.delete('/api/enrollment-changes/%s' % change_id, token=token),
              '删除学籍异动')


@pytest.mark.config
def test_menu_groups_config_and_save(api, token):
    """菜单分组、配置查询与保存（保存前先取现值，避免破坏配置）。"""
    assert_ok(api.get('/api/menus/groups', token=token), '菜单分组')
    current = api.get('/api/menus/config', token=token)
    assert_ok(current, '菜单配置查询')
    # 原样回写，验证保存链路但不改变配置
    assert_ok(api.put('/api/menus/config', token=token,
                      json_body={'config': current.data or {}}), '菜单配置保存')


@pytest.mark.config
def test_school_schedule_save_and_reset(api, token):
    """作息表：PUT 整表替换（List body）+ reset 恢复默认。"""
    listed = api.get('/api/school-schedule', token=token)
    assert_ok(listed, '查询作息表')
    items = listed.data or []
    if items:
        assert_ok(api.put('/api/school-schedule', token=token, json_body=items),
                  '作息表整表保存')
    assert_ok(api.post('/api/school-schedule/reset', token=token), '恢复默认作息')


@pytest.mark.config
def test_award_evaluate_and_crud(api, new_client, role_tokens, cleaner):
    """奖惩：学生自评 → 管理员创建/更新/删除/导出。"""
    student = new_client(role_tokens['student'])
    students = api.get('/api/students?pageNum=1&pageSize=1', token=role_tokens['admin'])
    assert_ok(students, '查询学生')
    student_id = (students.data or {}).get('records', [{}])[0].get('id')
    evaluated = student.post('/api/awards/evaluate', json_body={
        'raterType': '自评', 'category': '学习', 'title': '接口测试自评',
        'level': '校级', 'awardType': '表现', 'remark': '接口测试',
    })
    assert_ok(evaluated, '学生自评奖惩')

    name = uid('APIAWD')
    created = api.post('/api/awards', token=role_tokens['admin'], json_body={
        'studentId': student_id, 'category': '学习', 'awardType': '奖学金',
        'title': name, 'level': '校级', 'awardDate': '2026-12-01',
        'issuingUnit': '接口测试', 'remark': '接口测试',
    })
    assert_ok(created, '新增奖惩')
    listed = api.get('/api/awards?pageNum=1&pageSize=100', token=role_tokens['admin'])
    assert_ok(listed, '查询奖惩列表')
    award_id = next((r['id'] for r in (listed.data or {}).get('records', [])
                     if r.get('title') == name), None)
    assert award_id, '新增后查询不到奖惩 %s' % name
    cleaner.register('删除奖惩 %s' % name,
                     lambda: api.delete('/api/awards/%s' % award_id,
                                        token=role_tokens['admin']))

    assert_ok(api.put('/api/awards', token=role_tokens['admin'], json_body={
        'id': award_id, 'studentId': student_id, 'category': '学习', 'awardType': '奖学金',
        'title': name + '-改', 'level': '省级', 'awardDate': '2026-12-01',
        'issuingUnit': '接口测试', 'remark': '接口测试改',
    }), '更新奖惩')
    assert_status(api.get('/api/awards/export', token=role_tokens['admin']), 200, '导出奖惩')
    assert_ok(api.delete('/api/awards/%s' % award_id, token=role_tokens['admin']),
              '删除奖惩')
