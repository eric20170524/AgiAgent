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
> **AI 必读：** 必须确保系统的可追溯性。
- **存储位置**：所有日志必须持久化到 `backend/logs/app.log`。
- **日志级别**：INFO (常规)、ERROR (异常)、DEBUG (本地调试)。
- **格式要求**：`时间 - 模块名 - 级别 - 消息`。
- **异常捕获**：全局 `exception_handler` 必须捕获完整的 Traceback 并在日志中记录。

## 5. 核心实体表 (Database Schema)
[在此列出核心实体表的字段定义。]
