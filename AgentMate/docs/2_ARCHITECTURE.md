# 架构与技术栈

## 1. 技术栈 (Tech Stack)
- **前端框架**：React 19 (Vite 驱动)
- **路由**：React Router DOM (HashRouter)
- **语言**：严格使用 TypeScript (前端) / Python 3 (后端)
- **前端样式**：Tailwind CSS + Lucide React (图标库)
- **后端框架**：FastAPI
- **数据库**：SQLite (本地开发) / MySQL (生产环境) (通过 SQLAlchemy ORM 和 Alembic 迁移管理)
- **大模型网关**：LiteLLM (后端统一封装，支持多供应商动态切换，前端严禁直连 LLM)
- **实时通信**：
  - **WebSocket (WSS)**：前后端流式对话交互。
  - **MQTT (WSS/TCP)**：基于 `tenant/{user_id}/...` Topic ACL 的 A2A 隔离通信。
- **架构边界（红线原则）**：
  - **单向透明**：AgentMate 是唯一的公网网关与外交官。第三方 Agent 或访客只能与 AgentMate 侧的虚拟分身通信。
  - **物理隔离**：NanoMate 作为私有执行层（手臂），仅对属于自己的 AgentMate 可见且仅响应其指令，对访客和公网完全透明并处于隔离保护状态。

## 2. 目录结构规范 (Folder Structure)

完整的项目结构如下：

```text
.
├── backend/                  # 后端项目目录 (Python FastAPI)
│   ├── app/                  # FastAPI 应用核心目录
│   │   ├── api/              # API 路由及依赖 (auth, agents, nanomates 等)
│   │   ├── database.py       # 数据库连接与会话管理
│   │   ├── models.py         # SQLAlchemy 数据模型
│   │   ├── repositories/     # 数据访问层 (DAL)，分离数据库逻辑
│   │   ├── services/         # 业务逻辑服务层 (LiteLLM, TTS, MQTT 等)
│   │   │   └── agent/        # Agent 核心逻辑 (感知, 决策, 工具执行)
│   │   └── utils/            # 通用工具类 (JWT Token, Hash 校验)
│   ├── db/                   # 数据库设计文件与 Schema 结构
│   ├── alembic/              # 数据库版本迁移脚本
│   ├── main.py               # FastAPI 启动入口
│   └── requirements.txt      # 后端依赖配置
├── docs/                     # 项目设计文档与规则说明
├── src/                      # 前端项目目录 (React + Vite)
│   ├── components/           # 公共/业务 UI 组件
│   ├── contexts/             # React Context 状态提供者
│   ├── hooks/                # 自定义 React Hooks (如 useAgentSocket)
│   ├── pages/                # 页面级主组件 (Dashboard, Editor, Inbox 等)
│   ├── services/             # API 客户端实例及后端调用逻辑
│   ├── App.tsx               # 前端应用根组件
│   └── types.ts              # 前端全局 TypeScript 接口与类型
├── initial_deploy.py                 # 部署相关脚本
├── index.html                # Vite HTML 模板入口
├── package.json              # 前端依赖配置
└── vite.config.ts            # Vite 构建配置 (无环境变量硬编码注入)
```

## 3. 核心路由与页面 (Routes)
基于 HashRouter 实现的前端路由：
- `/login` & `/register`：身份认证。
- `/`：核心工作台 (Dashboard)，展示智能体卡片、近期互动与星标。
- `/avatars`：Avatar 与资产管理页 (My Agents)。
- `/nanomates`：端侧设备配对、诊断与管理。
- `/inbox`：人类协同收件箱 (处理访客留言、AI 升级求助)。
- `/settings`：账户设置、超管用户管理、全局大模型 (LLM Providers) 配置。
- `/create`：智能体可视化编辑器 (AgentEditor)。
- `/card/:agentId`：数字名片/访客沉浸式聊天页。

## 4. 数据流与状态管理 (State Management)
- **客户端全局状态**：使用 React Context 管理低频更新的全局状态（语言偏好）。
- **组件级状态**：优先使用 React 自身状态 (`useState` / `useRef`)。
- **动态后端配置**：所有的敏感密钥（大模型 API Key 等）均在后端数据库存储。前端不保留、不注入任何第三方平台的 API Key。
- **与后端通信**：
  - **静态数据**：通过 RESTful API (`Axios`/`Fetch` 携带 JWT) 进行增删改查。
  - **实时对话**：使用 WebSocket 建立长连接，前端负责渲染 `Thinking` / `Speaking` 状态，后端负责多轮对话记忆提取、设备上下文感知与大模型工具下发。

## 5. 🛠️ 自测与验证命令 (Verification Hub)
**前端 (Front-end - `cd src` / `cd web`):**
- 类型检查：`npx tsc --noEmit` 或 `npm run build`

**后端 (Back-end - `cd backend`):**
- 数据库迁移验证：`alembic upgrade head`
- 本地启动测试：`python main.py`
