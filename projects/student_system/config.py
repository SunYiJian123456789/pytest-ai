# -*- coding: utf-8 -*-
"""student_system 项目配置：换系统时主要改这里。"""
from framework.auth import AuthSpec
from framework.config import Settings

CFG = Settings('SMS_')

BASE_URL = CFG.get('API_BASE_URL', 'http://127.0.0.1:8083').rstrip('/')
TIMEOUT = CFG.floating('API_TIMEOUT', 10.0)
# 启动体检探活单独用短超时：服务没起时快速失败，不拖慢每条用例
PREFLIGHT_TIMEOUT = CFG.floating('PREFLIGHT_TIMEOUT', 3.0)
# 健康端点按系统而异：本系统用 Spring Boot Actuator（/actuator/health）
HEALTH_PATH = CFG.get('HEALTH_PATH', '/actuator/health')

# 鉴权通配：模式/登录路径/字段/token 嵌套路径等全部由 <前缀>AUTH_* 环境变量决定
# 常用模式：bearer | header | cookie | auto | none
# JWT Bearer：登录 POST /api/auth/login，响应 data.token；403 被封装为
# HTTP 200 + body.code=403，断言权限要看 body.code（框架信封断言已覆盖）。
AUTH = AuthSpec.from_settings(CFG)
AUTH_USERNAME = CFG.get('USERNAME', 'admin')
AUTH_PASSWORD = CFG.get('PASSWORD', '123456')
SUCCESS_CODE = CFG.integer('SUCCESS_CODE', 200)

# 三角色演示账号（H2 测试实例内置，密码均为 123456）。
# 账号名可由环境变量覆盖，便于换到 MySQL 实例或自定义数据。
ACCOUNTS = {
    'admin': (CFG.get('ADMIN_USER', 'admin'), CFG.get('ADMIN_PASSWORD', '123456')),
    'teacher': (CFG.get('TEACHER_USER', 'teacher'), CFG.get('TEACHER_PASSWORD', '123456')),
    'student': (CFG.get('STUDENT_USER', 'student'), CFG.get('STUDENT_PASSWORD', '123456')),
}

# 启动校验：机器相关、没有合理默认值的键用 CFG.require() 登记。
# 它**不在 import 期抛错**（否则 --collect-only 也会崩），缺失项交给 conftest 里
# 的启动体检一次性汇总报出；确需旧行为时设 API_CONFIG_STRICT=1。例如：
# CFG.require('UPLOAD_DIR')

# 报告展示（可选，不配置也能生成报告）
PROJECT_LABEL = 'STUDENT_SYSTEM · API REGRESSION'
DATA_SOURCE = CFG.get('DATA_SOURCE', '真实数据源')
MODULE_LABELS = {
    'test_01_smoke.py': '冒烟检查',
    'test_02_permissions.py': '权限矩阵',
    'test_03_contract.py': '响应契约',
    'test_04_scenarios.py': '场景链路',
    'test_05_crud.py': '基础档案 CRUD',
    'test_06_auth.py': '认证与账号',
    'test_07_teaching.py': '教学业务',
    'test_08_stats.py': '统计与个性化',
    'test_09_negative.py': '负向与边界',
}
REPORT_NOTES = ['测试实例 8083 / H2 内存库，重启数据重置；403 封装在 body.code']
