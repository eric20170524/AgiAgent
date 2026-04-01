# 4_BACKEND_DB.md: 数据与后端规范 (Vibe Template)

## 1. 认证与授权 (Authentication)
- 基于 JWT Token 机制实现。
- API 路由和敏感逻辑通过 `Depends(get_current_user)` 进行拦截。

## 2. 数据库结构与迁移 (DB & Migrations)
- **迁移规范 (Alembic/Prisma)**：严禁手动修改数据库表结构。所有变更必须通过生成迁移脚本完成并同步。
- **ID 生成规则**：优先使用时间戳字符串或 UUID 作为主键 ID。

## 3. 租户安全与隔离 (Data Security & RLS)
- **Repo 层拦截**：Repository (数据访问层) 必须在查询中显式加入 `WHERE user_id = current_user_id`。
- **敏感字段保护**：密码必须哈希存储，API 响应时必须排除 `password_hash` 等敏感字段。

## 4. 📝 日志规范 (Logging Standards)
...

## 5. 测试数据与环境隔离 (Testing & Seeding)
- **环境隔离**：在 `NODE_ENV=test` 或启动 E2E 模式时，优先使用独立的测试数据库 (如 `test.sqlite`)，严禁污染开发/生产环境。
- **数据种子 (Seeding)**：必须提供 `seed_test_data` 脚本，用于自动化初始化测试账号和预设业务数据。
- **状态清理 (Teardown)**：建议在测试环境下开放 `/api/v1/test/teardown` 接口，以便在测试用例结束后一键清除产生的脏数据，确保测试的幂等性。

## 6. 核心实体表 (Database Schema)
[在此列出核心实体表的字段定义。]
