# 4_BACKEND_DB.md: 数据与后端规范 (Vibe Template)

## 1. 认证与授权 (Authentication)
- MVP 阶段暂不强制开启认证鉴权，保证接口的开放查询可用性。

## 2. 数据库结构与迁移 (DB & Migrations)
- **无状态重建**：Kùzu 作为嵌入式分析型数据库，其表结构变更优先采用“修改 ETL 脚本并全量重建库”的方式，而不依赖复杂的 Migration 工具。
- **主键设计**：所有图节点必须拥有稳定的唯一 `id` (例如类型前缀加递增或 Hash，如 `disease_1001`)，而不是仅依赖名称，以规避重名节点或属性更新时的错误。

## 3. 租户安全与隔离 (Data Security & RLS)
- 本项目的数据源属于公开医疗知识库（读多写少），不需要严格的租户行级隔离。但所有基于外部输入的 Cypher 查询必须参数化处理 (`WHERE d.name = $name`)，防范 Cypher 注入。

## 4. 📝 日志规范 (Logging Standards)
> **AI 必读：** 必须确保系统的可追溯性。
- **记录原则**：使用 Python 标准库 `logging` 或 `loguru`，系统启动耗时、数据库连接状态、用户输入的查询耗时、检索命中的意图等关键节点，都必须输出到控制台。
- **格式要求**：`时间 - 模块名 - 级别 - 消息`。
- **异常捕获**：API 顶层必须有全局 Exception 捕获，不崩溃，并返回结构化的错误给前端。

## 5. 测试数据与环境隔离 (Testing & Seeding)
- 在自动化测试或验证期间，可以指定 Kùzu 建立在一个临时的内存路径或 tmp 目录下，保证不污染生产的 DB 文件。

## 6. 核心实体表 (Database Schema)
参考 `BenCao-Graph-gpt5.5.md` 提供的 Schema 规范：
- `Disease`: id, name, desc, prevent, cause...
- `Symptom`: id, name, aliases
- `Drug`: id, name, aliases
等节点表及 `HAS_SYMPTOM`, `RECOMMEND_DRUG` 等关联表。