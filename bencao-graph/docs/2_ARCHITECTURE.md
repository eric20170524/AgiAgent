# 2_ARCHITECTURE.md: 架构红线与技术栈 (Vibe Template)

## 1. 技术栈 (Tech Stack)
- 数据处理：Polars, Pydantic
- 数据库：Kùzu (嵌入式图数据库)
- NLP核心：RapidFuzz (匹配), sentence-transformers (BGE-Small 向量), 可选的 HanLP
- 后端：FastAPI (Async)
- 通信：REST API, SSE (Server-Sent Events)

## 2. 架构红线 (Architectural Redlines)
- **嵌入式优先**：默认不依赖外部数据库服务，使用本地 Kùzu 文件数据库。
- **轻量启动**：模型必须支持懒加载，确保核心 API 秒级拉起。
- **Graph First, LLM Optional**：系统必须能够在未配置或无法连接 LLM 的情况下，使用“模板模式”正常回答。LLM 仅用于润色增强。
- **证据约束**：大语言模型的 Prompt 必须强制要求“仅依据给定知识库片段回答”，并要求追加免责声明。
- **分层解耦**：严格遵守数据 ETL -> NLU (意图/实体) -> Query (Cypher) -> Generation (回答) 的单向调用链。

## 3. 目录结构规范 (Folder Structure)
```text
bencao-graph/
├── app/
│   ├── api/            # FastAPI 路由层
│   ├── core/           # 核心配置 (config.py, dependencies)
│   ├── db/             # Kùzu 数据库连接与 Schema 维护
│   ├── nlu/            # 实体提取与意图识别逻辑
│   ├── retrieval/      # Query Planner 与检索执行
│   └── pipeline/       # 统筹 NLU-Retrieval-Generation 的核心问答流水线
├── scripts/
│   └── build_graph.py  # 构建 Kùzu 的 ETL 脚本
├── data/               # 存放原始 json、生成的 csv 及 kuzu db 目录
└── docs/               # 设计与规则文档
```

## 4. 🛠️ 自测与验证命令 (Verification Hub)
> **AI 必读：** 在打勾任务前，必须根据任务类型运行以下命令进行自测。

**后端 (Back-end):**
- 运行主服务：`uvicorn app.main:app --reload`
- 静态检查：`ruff check .`
- 执行数据构建：`python scripts/build_graph.py`
- 接口验证：启动服务后运行 `curl http://127.0.0.1:18010/health` 或对应的业务接口测试。

## 5. 统一响应格式 (Common Response)
成功响应应当包含答案文本 (`answer`)，如果启用了证据返回 (`return_evidence`)，则需要带出图谱证据和实体意图识别结果，格式详见 PRD 示例。