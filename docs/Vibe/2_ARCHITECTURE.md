# 2_ARCHITECTURE.md: 架构红线与技术栈 (Vibe Template)

## 1. 技术栈 (Tech Stack)
- 前端：React 19 / Next.js (Vite 驱动)
- 后端：FastAPI / Node.js
- 通信：REST API / SSE (流式) / WebSocket (实时)
- 数据库：SQLite (开发) / MySQL (生产)

## 2. 架构红线 (Architectural Redlines)
- **网关原则 (Gateway)**：所有前端请求必须通过后端 API 转发，禁止直连大模型或第三方私有接口。
- **模块职责 (Responsibility)**：`backend/app/api/` 仅负责路由，具体逻辑写在 `services/`，数据库操作封装在 `repositories/`。
- **租户隔离 (Tenant Isolation)**：所有涉及数据的 Repository 必须包含 `user_id` 过滤。

## 3. 目录结构规范 (Folder Structure)
[在此描述 backend/ 和 src/ 的具体目录规划。]

## 4. 🛠️ 自测与验证命令 (Verification Hub)
> **AI 必读：** 在打勾任务前，必须根据任务类型运行以下命令进行自测。

**前端 (Front-end):**
- 类型检查：`npm run typecheck` (或 `npx tsc --noEmit`)
- 编译检查：`npm run build`
- 语法纠正：`npm run lint`

**后端 (Back-end):**
- 静态检查：`ruff check .`
- 单元测试：`pytest`
- 接口验证：启动服务后运行 `curl` 或测试脚本。

## 5. 统一响应格式 (Common Response)
[定义成功和失败的 API JSON 结构。]
