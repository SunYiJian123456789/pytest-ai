# student_system 接口自动化测试

学生管理系统（Spring Boot 2.7 / JWT Bearer）的接口自动化项目，复用仓库根 `framework/` 通用内核。
由 `python -m framework.scaffold student_system` 生成骨架后按真实系统配置完成。

## 被测系统事实（来自文档包 + 8083 实例实测）

| 项 | 值 |
| --- | --- |
| 测试实例 | `http://127.0.0.1:8083`（H2 内存库，免验证码，重启数据重置） |
| 健康检查 | `GET /actuator/health` → 裸 JSON `{"status":"UP"}`，不走业务信封 |
| 鉴权 | `POST /api/auth/login` → `data.token`，请求头 `Authorization: Bearer <token>` |
| 响应信封 | `R<T>` = `{code, message, data, timestamp}`，`code=200` 成功 |
| 权限失败 | **HTTP 200 + body.code=403**（未登录为 HTTP 401），断言看 body.code |
| 测试账号 | admin / teacher / student，密码均 `123456`（H2 演示数据内置） |
| refresh token | HttpOnly Cookie `sms_refresh`，本项目不测无感刷新（用独立客户端规避串号） |
| 接口数 | `swagger-api-docs.json`：130 paths / 170 operations（覆盖率基准） |

## 配置来源

- `config.py`：`SMS_` 前缀、鉴权 `AuthSpec`、三角色账号映射、`HEALTH_PATH=/actuator/health`；
- 根 `.env` / `.env.example`：`SMS_API_BASE_URL` 等，账号密码不写进代码；
- `data/api_inventory.yaml`：按 Swagger 全量重建的 **170 条接口清单**（覆盖率的唯一基准）；
- `data/api_cases.yaml`：数据驱动集（分页边界、非法 ID、权限矩阵、登录负向、必填校验）；
- `data/contracts.yaml`：6 条 GET 接口 JSON Schema，CI 有破坏性变更门禁；
- `data/scenarios.yaml`：线性正向场景（登录后首页数据链路）；
- `data/openapi.json`：从 Postman 集合整理的 OpenAPI 文档；
- 文档包原件在 `D:/student/output/学生管理系统文档包.zip`（接口文档、配置指南、Postman 集合）。

## 用例结构（git 恢复的 17 个文件；Swagger 新增 25 条接口的设计见 `docs/学生管理系统测试用例设计.md`）

| 文件 | 覆盖 |
| --- | --- |
| `test_01_smoke.py` | 服务可达、三角色登录、核心接口无 5xx |
| `test_02_permissions.py` | 权限矩阵（YAML 数据驱动，每角色独立客户端） |
| `test_03_contract.py` | 响应契约（按 contracts.yaml 校验） |
| `test_04_scenarios.py` | 线性正向场景 |
| `test_05_crud.py` | 班级/课程/成绩/考勤/公告 CRUD（唯一名查询 + cleaner 清理） |
| `test_06_auth.py` | 登录负向、坏 token、退出登录失效 |
| `test_07_teaching.py` | 教学业务只读面 13 个接口 |
| `test_08_stats.py` | 统计报表、学生本人数据、教师看板 |
| `test_09_negative.py` | 分页边界、非法 ID、必填字段校验 |
| `test_10_users.py` | 用户 CRUD、状态切换、密码重置（弱密码拒绝） |
| `test_11_academic.py` | 学生/课程/考试/成绩 CRUD、导出、引用检查 |
| `test_12_workflow.py` | 请假/申诉审批链路、审批时间线、成长报告分享 |
| `test_13_homework.py` | 作业全链路（教师建→学生交→批改→催交→删） |
| `test_14_notifications.py` | 公告/通知已读、待办中心、认证辅助 |
| `test_15_config.py` | 字典/值周/特长/奖惩/菜单/作息/学籍异动 |
| `test_16_misc.py` | 导出/文件、系统备份/日志清理、任课、课程表、档案 |
| `test_17_remaining.py` | 考勤/课程/公告更新、单条已读、文件 inline |

## 运行

```bash
# 全量（需 8083 测试实例在跑）
python -m pytest -o testpaths=projects/student_system/testcases

# 只收集（不联网，验证配置）
python -m pytest -o testpaths=projects/student_system/testcases --collect-only -q

# 并行
python -m pytest -o testpaths=projects/student_system/testcases -n 4
```

启动体检会先检查配置 / 服务 / 登录，环境没备好直接一条 ERROR 中止。
报告在 `reports/`：HTML 仪表盘、junit.xml、覆盖率表、失败请求存档。

## 已知边界

- **覆盖现状（8081 真实库实例，配置 `SMS_CAPTCHA_OCR=1` 自动识别验证码）**：
  118 passed + 1 skipped；清单 170 条，触达 144/170（84.7%）、有效 140/170（82.3%）。
  未触达 26 条即本轮 Swagger 新发现接口，详见 `docs/学生管理系统测试用例设计.md` §5；
  清单外请求 3 条来自旧 demo 路径与批改占位符差异，待对齐后归零。
- **403 封装**：全局异常处理器把 403 包成 HTTP 200 + body.code=403，
  权限断言必须用 `expect_code`，不能用 `expect_http`。
- **注册不返回 token**：`POST /api/auth/register` 返回 `data=null`，需再登录拿 token。
- **logout 全局失效**：退出会递增 token_version，测试必须用独立注册账号，
  否则会污染 session 级缓存的其他角色 token（已踩过）。
- **列表接口文档遗漏**：`/api/students`、`/api/courses` 等 GET 列表在文档/Postman 未列，
  但服务实际存在，已实测补进清单。
- **数据隔离**：学生仅本人数据、教师按 teacher_class_course 过滤，
  多身份用例一律用 `new_client()` 独立会话。
