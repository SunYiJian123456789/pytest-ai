#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 OpenAPI/Swagger JSON 生成框架接口清单 api_inventory.yaml。

不使用 Postman。路径占位符（如 ``{id}``、``{fileKey}``、``{submissionId}``）
原样保留，覆盖率按运行期真实请求与清单比对，不依赖 covered_by。

用法：
    python tools/swagger_to_inventory.py D:/student/output/swagger-api-docs.json \
        --output projects/student_system/data/api_inventory.yaml \
        --group-map tools/group_map.yaml \
        --allowed-unexpected "GET /api/students/-1" \
        --force

group-map 是可选的 YAML/JSON 映射（Swagger tag -> 中文分组），未列出的 tag 原样使用。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

METHODS = ('get', 'post', 'put', 'delete', 'patch')

# 默认分组映射：覆盖常见 Spring Controller tag，可用 --group-map 覆盖或扩展。
DEFAULT_GROUP_MAP = {
    'homework-controller': '作业管理',
    'student-controller': '学生管理',
    'notice-controller': '公告管理',
    'course-controller': '课程管理',
    'auth-controller': '认证与账户',
    'grade-controller': '成绩管理',
    'duty-controller': '值日管理',
    'stats-controller': '统计分析',
    'user-controller': '用户管理',
    'specialty-controller': '特长管理',
    'clazz-controller': '班级管理',
    'student-award-controller': '奖惩管理',
    'attendance-controller': '考勤管理',
    'timetable-controller': '课表管理',
    'menu-controller': '菜单管理',
    'exam-controller': '考试管理',
    'enrollment-change-controller': '学籍异动',
    'dict-controller': '数据字典',
    'growth-report-controller': '成长报告',
    'teacher-scope-controller': '任教范围',
    'notification-controller': '站内通知',
    'leave-request-controller': '请假管理',
    'attendance-appeal-controller': '考勤申诉',
    'school-schedule-controller': '校历管理',
    'file-controller': '文件管理',
    'student-profile-controller': '学生档案',
    'database-controller': '数据库备份',
    'operation-log-controller': '操作日志',
    'my-controller': '个人中心',
    'dashboard-controller': '首页看板',
    'approval-controller': '审批管理',
    'academic-controller': '学籍画像',
}

# 健康探针会被 ApiClient 记录，但通常不在 Swagger 里；默认登记为已知例外。
DEFAULT_ALLOWED = ('GET /actuator/health', 'GET /api/health')


def load_group_map(path: str | None) -> dict[str, str]:
    """读 tag -> 分组映射，与内置映射合并；用户映射优先。"""
    result = dict(DEFAULT_GROUP_MAP)
    if not path:
        return result
    source = Path(path)
    text = source.read_text(encoding='utf-8')
    data = yaml.safe_load(text) if source.suffix.lower() in ('.yaml', '.yml') else json.loads(text)
    if not isinstance(data, dict):
        raise ValueError('group-map 必须是映射：%s' % source)
    result.update({str(key): str(value) for key, value in data.items()})
    return result


def iter_operations(doc: dict):
    """遍历所有受支持的 operation，保留 Swagger 原始路径。"""
    paths = doc.get('paths') or {}
    if not isinstance(paths, dict):
        raise ValueError('Swagger 文档缺少 paths 映射')
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method in METHODS:
            operation = item.get(method)
            if isinstance(operation, dict):
                yield method.upper(), str(path), operation


def build_inventory(doc: dict, group_map: dict[str, str], allowed: list[str]) -> dict:
    endpoints = []
    seen = set()
    for method, path, operation in iter_operations(doc):
        key = (method, path)
        if key in seen:
            raise ValueError('Swagger 中重复登记：%s %s' % key)
        seen.add(key)
        tags = operation.get('tags') or []
        tag = str(tags[0]) if isinstance(tags, list) and tags else 'untagged'
        name = (operation.get('operationId') or operation.get('summary')
                or '%s %s' % (method, path))
        endpoints.append({
            'method': method,
            'path': path,
            'group': group_map.get(tag, tag),
            'name': str(name),
            'covered_by': [],
        })
    endpoints.sort(key=lambda row: (row['group'], row['path'], row['method']))
    return {
        'version': 2,
        'allowed_unexpected': list(allowed),
        'endpoints': endpoints,
    }


def render_inventory(data: dict, source: str) -> str:
    paths = len({row['path'] for row in data['endpoints']})
    header = (
        '# 接口清单 —— 覆盖率基准（由 tools/swagger_to_inventory.py 导出）\n'
        '# 输入：%s\n'
        '# 共 %d paths / %d operations；路径占位符保持 Swagger 原样。\n'
        '# 覆盖率按运行期真实请求比对，不依赖 covered_by；正式列出端口请补登。\n\n'
        % (source, paths, len(data['endpoints']))
    )
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    return header + body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('swagger', help='OpenAPI/Swagger JSON 文件')
    parser.add_argument('-o', '--output', default='api_inventory.yaml', help='输出 YAML 路径')
    parser.add_argument('--group-map', help='tag -> 分组映射，YAML 或 JSON')
    parser.add_argument('--allowed-unexpected', action='append', default=[],
                        metavar='METHOD /path', help='已知清单外请求，可重复传入')
    parser.add_argument('--no-default-allowed', action='store_true',
                        help='不写入默认的两条健康探针例外')
    parser.add_argument('--force', action='store_true', help='覆盖已存在的输出文件')
    args = parser.parse_args(argv)

    source = Path(args.swagger)
    try:
        doc = json.loads(source.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        print('[swagger] 读取失败：%s：%s' % (source, exc))
        return 2
    if not isinstance(doc, dict):
        print('[swagger] 顶层必须是 JSON 对象：%s' % source)
        return 2

    allowed = [] if args.no_default_allowed else list(DEFAULT_ALLOWED)
    for item in args.allowed_unexpected:
        if ' ' not in item:
            print('[swagger] allowed-unexpected 格式应为 "METHOD /path"：%r' % item)
            return 2
        allowed.append(item)

    try:
        group_map = load_group_map(args.group_map)
        data = build_inventory(doc, group_map, allowed)
    except (OSError, ValueError) as exc:
        print('[swagger] 生成失败：%s' % exc)
        return 2

    output = Path(args.output)
    if output.exists() and not args.force:
        print('[swagger] 输出已存在：%s（加 --force 覆盖）' % output)
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_inventory(data, str(source)), encoding='utf-8')

    groups = len({row['group'] for row in data['endpoints']})
    print('[swagger] 已写入 %s：%d paths / %d operations / %d 分组 / %d 例外'
          % (output, len({row['path'] for row in data['endpoints']}),
             len(data['endpoints']), groups, len(allowed)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
