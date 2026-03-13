# 2_ARCHITECTURE.md: 架构与技术栈

## 1. 技术栈 (Tech Stack)
- 前端框架：Next.js 14 (App Router) / React
- 语言：严格使用 TypeScript
- 样式：Tailwind CSS + shadcn/ui
- 后端/BaaS：Supabase
- 部署：Vercel

## 2. 目录结构规范 (Folder Structure)

完整的项目结构如下：

```text
.
├── backend/                  # 后端项目目录 (Python FastAPI)
│   ├── app/                  # FastAPI 应用核心目录
│   │   ├── api/              # API 路由及依赖
│   │   │   └── v1/endpoints/ # 具体业务接口 (agents, avatars, voices 等)
│   │   ├── models.py         # SQLAlchemy 数据模型
│   │   ├── repositories/     # 数据访问层 (DAL)，分离数据库逻辑
│   │   ├── services/         # 业务逻辑服务层 (LLM, Agent, TTS, MQTT 等)
│   │   │   └── agent/        # Agent 核心逻辑 (决策, 执行, 感知等)
│   │   └── utils/            # 通用工具类
│   ├── db/                   # 数据库设计文件与 Schema 结构
│   ├── scripts/              # 后端维护脚本 (如生成 DDL)
│   ├── main.py               # FastAPI 启动入口
│   ├── requirements.txt      # 后端依赖配置
│   └── start.sh              # 后端启动脚本
├── docs/                     # 项目设计文档与规则说明
├── src/                      # 前端项目目录 (React + Vite)
│   ├── components/           # 公共/业务 UI 组件
│   ├── contexts/             # React Context 状态提供者
│   ├── hooks/                # 自定义 React Hooks
│   ├── pages/                # 页面级主组件 (Dashboard, Editor, Tools 等)
│   ├── services/             # API 客户端实例及第三方服务调用逻辑
│   ├── App.tsx               # 前端应用根组件
│   ├── constants.ts          # 全局常量及兜底数据
│   └── types.ts              # 前端全局 TypeScript 接口与类型
├── deploy.py                 # 部署相关脚本
├── index.html                # Vite HTML 模板入口
├── package.json              # 前端依赖配置
├── tsconfig.json             # TypeScript 编译配置
└── vite.config.ts            # Vite 构建配置
```

**前端部分 (`/src`)**:
- `/components`: 存放可复用的 UI 组件（如侧边栏、模态框）及业务组件（如 AgentRenderer）。
- `/contexts`: 存放 React Context 状态提供者（如 `LanguageContext.tsx` 多语言支持）。
- `/hooks`: 存放自定义 React Hooks（如 `useAgentSocket.ts` 封装实时 WebSocket 通信逻辑）。
- `/pages`: 存放各个页面的主入口文件（如 Dashboard、Editor、Humans、Tools 等）。
- `/services`: 存放 API 客户端实例及后端/第三方服务调用逻辑（如 `api.ts`, `geminiService.ts`）。
- `/types.ts`: 存放前端全局的 TypeScript 接口与类型定义。
- `/constants.ts`: 存放全局常量与占位/兜底（Mock）数据。

**后端部分 (`/backend`)**:
- `/app/api`: 存放 API 路由控制器（Endpoints，如 agents、avatars 等）。
- `/app/models.py`: 存放 SQLAlchemy 数据库模型定义。
- `/app/repositories`: 存放数据库操作层（Data Access Layer），分离数据库逻辑与业务逻辑。
- `/app/services`: 存放核心后端业务服务（Agent 决策与执行引擎、LLM 通信、MQTT 连接、TTS/Voice Cloning 等）。
- `/db`: 存放数据库 Schema 结构文件（`.sql` 和 `.txt`）。

## 3. 核心路由与页面 (Routes)
- `/`: 落地页 (公开)
- `/login`: 登录页 (公开)
- `/dashboard`: 核心工作台 (需要鉴权)
- `/settings`: 用户设置 (需要鉴权)

## 4. 数据流与状态管理 (State Management)
- 优先使用 React Server Components 获取数据。
- 客户端状态优先使用 React 自身状态 (useState/useReducer)，复杂状态考虑使用 Zustand。