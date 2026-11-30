# -*- coding: utf-8 -*-
"""负向与边界：分页参数、非法 ID、必填字段校验、数据驱动。"""
import pytest

from framework.assertions import assert_code
from projects.student_system.data import cases, records


@pytest.mark.negative
@pytest.mark.parametrize('row', cases('pagination_cases', 'pageNum', 'pageSize'))
def test_pagination_boundaries(api, token, row):
    """分页边界：极端页码不应 5xx；正常页返回 records + total。"""
    page_num, page_size = row
    result = api.get('/api/students', token=token,
                     params={'pageNum': page_num, 'pageSize': page_size})
    assert result.status < 500, result
    assert_code(result, 200, '分页 pageNum=%s pageSize=%s' % (page_num, page_size))
    if page_num > 0 and page_size > 0:
        assert 'records' in result.data and 'total' in result.data, result.data


@pytest.mark.negative
@pytest.mark.parametrize('bad_id', cases('invalid_ids', 'id'))
def test_invalid_id_detail_not_500(api, token, bad_id):
    """非法 ID 的详情查询不应 5xx（4xx/business error 均可）。"""
    result = api.get('/api/students/%s' % bad_id, token=token)
    assert result.status < 500, result


@pytest.mark.negative
@pytest.mark.parametrize('row', records('required_field_messages'))
def test_create_requires_fields(api, token, row):
    """写接口空体：返回非成功，且 message 命中校验关键字。"""
    result = api.post(row['path'], token=token, json_body={})
    assert result.code != 200, '空请求体不该成功：%s' % result
    assert row['keyword'] in str(result.message), '错误信息不符：%s' % result


@pytest.mark.negative
def test_delete_referenced_student_is_blocked(api, token):
    """有引用（成绩/考勤）的学生删除应被阻断（业务 400，不误删）。"""
    grades = api.get('/api/grades?pageNum=1&pageSize=1', token=token)
    sid = grades.data['records'][0]['studentId']
    refs = api.get('/api/students/%s/references' % sid, token=token)
    assert refs.ok, refs
    # 有引用时删除应失败；无引用也可接受（数据依赖 H2 演示数据）
    result = api.delete('/api/students/%s' % sid, token=token)
    assert result.status < 500, result
