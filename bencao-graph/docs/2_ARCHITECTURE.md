# 2_ARCHITECTURE.md: 架构红线与技术栈 (BenCao Evidence)

## 1. 技术栈 (Tech Stack)
- 数据处理与ETL：Polars, Pydantic
- 知识存储与图检索：Kùzu (列式嵌入式图数据库)
- 语言处理与NLU：FlashText (主召回), RapidFuzz (对齐与精排), sentence-transformers (意图向量匹配)
- 后端：FastAPI (Async)
- 日志：Loguru

## 2. 架构红线 (Architectural Redlines)
- **嵌入式优先**：默认不依赖外部 Neo4j 等重量级数据库服务，使用本地 Kùzu 数据库。
- **轻量启动**：模型支持懒加载（Lazy Loading），确保核心 API 秒级拉起。
- **无状态查询引擎**：BenCao Evidence 后端定位为纯净的、无状态的（Stateless）证据检索接口，不维护会话上下文历史，不做大语言模型 Query Rewriting（这些职责由顶层 Agent 自行承担）。
- **无证据拒答**：当库中检索不到对应实体/文档证据时，系统强制返回拒答状态 `refused_no_evidence`，禁止大模型凭空幻觉捏造建议。
- **高风险拦截**：涉及特殊用药、用药剂量及用药禁忌等场景，检索层自动触发高风险评级 `high_risk`，返回安全提示。

## 3. 目录结构规范 (Folder Structure)
```text
bencao-graph/
├── app/
│   ├── api/            # FastAPI 路由层
│   ├── core/           # 核心配置 (config.py, scanner.py)
│   ├── db/             # Kùzu / SQLite 数据库 Schema 与元数据连接层
│   ├── nlu/            # FlashText 实体识别与 sentence-transformers 意图分类
│   ├── retrieval/      # Query Planner 转换意图为 Kùzu Cypher
│   └── pipeline/       # 整合 NLU-Retrieval 并实施无证据拦截、风险审计的工作流管线
├── scripts/
│   └── build_graph.py  # 原始 ETL 及图数据构建脚本
├── data/               # 存放 CSV, Kùzu 文件数据库和 Ingestion 缓存
└── docs/               # 设计、PRD 与规则文档
```

## 4. 🛠️ 自测与验证命令 (Verification Hub)
> **AI 必读：** 标记任务前必须在本地验证：
- 运行主服务：`python run_bencao_evidence.py`
- 静态检查：`ruff check .`
- 执行测试用例：`pytest tests/`

## 5. 统一响应格式 (Common Response)
核心证据检索接口返回 `status`（如 ok, refused_no_evidence, error）、`risk_level`、`evidence_cards`、`answer_draft`、`audit_event_id`，满足工作台对证据可溯源及风险可审计的要求。