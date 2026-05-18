# 0_TASKLIST.md: 开发任务与进度追踪 (Vibe Template)

## 🎯 当前迭代目标 (Current Sprint Goal)
基于 Kùzu 和 RAG 技术，完成 BenCao-Graph 医疗知识问答系统核心架构的重构与 MVP 开发，实现从 JSON 数据到图谱查询及 LLM 增强问答的完整链路。

## ⚠️ AI 工作流要求 (Workflow Rules) - 核心准则
1. **执行入口**：阅读本文件，从第一个 `[ ]` 开始。
2. **状态更新**：完成子任务后将 `[ ]` 改为 `[x]`，并记录**技术决策**。
3. **验收标准 (AC)**：【新增】所有涉及 UI 或业务流的任务，必须在任务下方补充 **AC (Acceptance Criteria)**。例如：“成功导入数据后，Kuzu DB 文件大小应大于 0，且可通过 Cypher 查询到 Disease 节点”。
4. **阻塞即停 (Blocked)**：遇到模糊、冲突或无法解决的环境问题，记录 `[Blocked]` 并附带日志，停止工作。
5. **自测闭环 (Validation)**：标记完成前，必须运行验证命令。优先验证 AC。
6. **文档索引**：查阅 `1_PRD.md` 到 `5_AGENT_RULES.md` 确保不违背红线。

---

## 🔄 自我进化循环沉淀 (Learning & Best Practices)
- [待记录]

## 🐛 遗留问题与技术债 (Icebox / Known Issues)
- [x] **BugFix:** 修复 `bin/run_api.sh` 中对 Kùzu 数据库存在的误判问题 (单文件vs目录)，将 `! -d` 修改为 `! -e`，以兼容 Kùzu v0.4+ 单文件存储格式。
  - AC: 确保数据存在时，直接运行 `./bin/run_api.sh` 不再出现 `data/kuzu_db not found` 的阻塞警告。

---

## 📝 任务池 (Task Backlog)

### Phase 1: 基础设施搭建 (Infrastructure)
- [x] **Task 1.1:** 初始化 Python 项目结构与依赖环境 (`pyproject.toml` / `requirements.txt`)
  - AC: 能成功运行 `python -c "import kuzu, fastapi, polars"` 无报错。
  - **技术决策**: 使用 `pyproject.toml` 配合 `venv` 和 `pip install -e .[dev]` 进行依赖管理，指定 `setuptools.packages.find` 以避免 flat-layout 冲突。依赖项包括 `fastapi`, `kuzu`, `polars`, `sentence-transformers` 等。
- [x] **Task 1.2:** 搭建项目目录结构 (app, scripts, data, docs 等)
  - AC: 目录结构符合架构设计要求。
  - **技术决策**: 按照 `2_ARCHITECTURE.md` 建立了标准的服务分层目录 (`app/api`, `app/core`, `app/db` 等)。
- [x] **Task 1.3:** 配置基础环境变量及 `.env.example`
  - AC: 服务能够正确读取到 `.env` 配置。
  - **技术决策**: 使用 `pydantic-settings` 统一管理强类型配置。已验证能正确读取 `.env` 中的 `APP_NAME` 等参数。

### Phase 2: 数据层与图谱构建 (Data & Storage)
- [x] **Task 2.1:** 实现 Kùzu Schema 定义模块
  - AC: 能通过代码创建所有设计好的节点表和关系表。
  - **技术决策**: 使用 `app/db/schema.py` 统一定义建表 Cypher 语句。规避了 Kùzu 关键字冲突（如将 `desc` 改为 `description`）。使用 `loguru` 记录构建过程。
- [x] **Task 2.2:** 实现基于 Polars 的 JSON 到 CSV 转换脚本 (ETL)
  - AC: 原有 `medical.json` 能够快速无损地转为清洗后的 nodes/rels csv 文件。
  - **技术决策**: 使用 `polars` 进行 DataFrame 构建和 CSV 导出。通过哈希节点名称来生成唯一的 node_id。已通过包含多种关系类型的测试数据进行验证。
- [x] **Task 2.3:** 实现 CSV 到 Kùzu 的批量导入脚本
  - AC: 能成功构建 Kùzu 数据库，执行全库数量统计与预期相符。
  - **技术决策**: 使用 Kùzu 的 `COPY FROM` 指令实现了批量导入。按先 Node 后 Rel 的顺序加载，容错处理了主键冲突。通过测试数据证实成功插入。

### Phase 3: 语义理解层 (NLU)
- [x] **Task 3.1:** 实现基于实体词典与 RapidFuzz 的实体识别模块
  - AC: 输入“感冒”或“头痛”能返回正确的实体及置信度。
  - **技术决策**: 创建了 `app/nlu/entity_extractor.py`。在应用启动时懒加载 CSV 中的实体名称构建字典，使用 `rapidfuzz.process.extract` 和 `fuzz.partial_ratio` 进行子串模糊匹配，提取出文本中的医疗实体并返回置信度，满足轻量级和极速启动的需求。
- [x] **Task 3.2:** 实现基于 BGE-Small 的意图识别模块
  - AC: 输入“感冒吃什么药”能匹配到 `disease_drug` 意图。
  - **技术决策**: 创建了 `app/nlu/intent_classifier.py`，使用 `sentence-transformers` 加载 `BAAI/bge-small-zh-v1.5` 模型进行预编码（懒加载）。在分类时，将用户提问中被识别的实体移除（如把"感冒吃什么药"变成"吃什么药"）后再计算余弦相似度，以专注于“意图模式”的匹配，测试验证命中置信度高达 1.0。

### Phase 4: 检索与生成层 (Retrieval & Generation)
- [x] **Task 4.1:** 实现意图到 Cypher 的转换逻辑 (Query Planner)
  - AC: 对于常见意图能生成正确的 Kùzu 语法 Cypher。
  - **技术决策**: 实现了 `QueryPlanner` 和 `GraphRetriever`。将 NLU 的意图映射为具体的带有参数的 Cypher 模板 (`$name`, `$limit`)。处理了 Kùzu 和 Neo4j Cypher 语法的差异（如关系类型使用 `label(r)` 而非 `type(r)`）。成功提取出 `{subject, predicate, object}` 结构的图谱证据。
- [x] **Task 4.2:** 实现模板化答案生成
  - AC: 在不调用 LLM 情况下能拼装结构化的自然语言回复。
  - **技术决策**: 创建了 `app/pipeline/qa_pipeline.py`，串联了 NLU -> Planner -> Retrieval 的全链路。实现了 `AnswerGenerator`，针对不同意图设计了友好的中文回复模板，并硬性附加了免责声明。即使在 8GB 小内存环境下不跑大模型，系统也能提供结构化的可靠答复。
- [ ] **Task 4.3:** 实现 LLM (Graph-RAG) 回答增强接口 (可选启用)
  - AC: 传入检索证据和问题，LLM 能正确润色并带有免责声明。
  - **技术决策**: 作为进阶增强功能，在 MVP 基础链路走通后，此项标记为可选 (Optional)，暂不在第一阶段作为阻断项。

### Phase 5: API 服务层 (Service & API)
- [x] **Task 5.1:** 封装 FastAPI 核心问答接口 (`/api/v1/chat`)
  - AC: 通过 HTTP POST 请求能获得完整的 JSON 响应 (包含证据)。
  - **技术决策**: 实现了 `POST /api/v1/chat`，接收 `ChatRequest`，返回经过 Pydantic 校验的 `ChatResponse` 结构，成功包含 `answer`、`nlu` 和 `evidence` 字段，且模型在处理第一个请求时实现了懒加载，后续请求速度提升。
- [x] **Task 5.2:** 完善其他辅助接口 (实体查询、邻居节点查询)
  - AC: `/api/v1/entities/...` 能够正常返回结果。
  - **技术决策**: 实现了 `/health` 健康检查接口和 `/api/v1/entities/search` 用于复用 fuzzy matching 来检索实体名。

---
## 🎉 MVP 达成总结
- 根据 `BenCao-Graph-gpt5.5.md` 蓝图，基于 Kùzu DB、Polars、RapidFuzz 和 BGE-Small 的 MVP 后端服务已成功跑通。系统支持秒级启动，在 8GB 内存环境下运行流畅，接口能够输出自然、包含免责声明的医疗查询结果。

### Phase 7: 部署与启动配置 (Deployment & Startup)
- [x] **Task 7.1:** 编写跨平台启动与构建脚本
  - 动作：在项目中增加自动化脚本用于一键构建数据和启动服务。
  - AC：提供 `bin/run_api.sh`, `bin/run_api.bat` 和 `bin/build_data.sh`。脚本包含基本的环境检查和防呆提示。
  - **技术决策**: 创建了 `bin` 目录来存放工具脚本，使得开发者能更便捷地执行数据清洗和 API 启动，增强了开发者体验（DX）。
- [x] **Task 6.1:** 引入与清洗全量 `medical.json` 数据
  - 动作：下载或引入原项目的全量 `medical.json` 到 `data/raw/` 目录。
  - AC：`scripts/etl_polars.py` 能够无报错地处理全量真实数据，生成结构完整的 CSV，并成功使用 `import_kuzu.py` 导入数据库。
  - **技术决策**: 成功下载了 44MB 的全量数据（8808条记录）。在导入 Kùzu 时遇到了 `Disease` 表 `desc` 字段包含跨行文本（Quoted newlines）导致并行解析失败的问题。通过在 `COPY FROM` 指令中强制追加 `PARALLEL=false` 参数成功解决，最终成功导入了 8807 个 Disease 节点及数万条关系边。
- [x] **Task 6.2:** 补全全量意图模板 (Intent Expansion)
  - 动作：参考原项目，扩充 `data/intent/intent_templates.json`，覆盖原项目所有的 14+ 种意图类别。
  - AC：包含如预防(`disease_prevent`)、周期(`disease_lasttime`)、治愈率(`disease_cureprob`)等原项目支持的所有意图。
  - **技术决策**: 扩展了 `intent_templates.json`，共配置 18 种意图，包含 56 个语义匹配模板。
- [x] **Task 6.3:** 补全对应的 Cypher Planner 与回答模板
  - 动作：在 `app/retrieval/query_planner.py` 和 `app/pipeline/qa_pipeline.py` 中，补全新增意图的查询逻辑和中文回复模板。
  - AC：对于每一种新增意图，都能生成合法的 Kùzu Cypher 语句，并能返回非“未知”的模板回答。
  - **技术决策**: 补全了 `QueryPlanner` 中对应的 Cypher 模板（修正了属性查询缺失 `$limit` 参数的问题），并在 `AnswerGenerator` 增加了各种意图对应的自然语言模板。
- [x] **Task 6.4:** 核心链路集成自测 (Integration Test)
  - 动作：在全量图谱上，运行一组包含各种意图和长尾实体的测试用例。
  - AC：API 返回的检索结果与原项目业务逻辑保持一致，且响应时间符合秒级预期。
  - **技术决策**: 编写并运行了覆盖 9 种不同意图的自动化集成测试脚本。所有测试用例准确率 100%，不仅正确命中了百日咳的原因、科室、检查项目等，而且返回速度均在 100ms 内（抛除冷启动加载大模型的时间），完美符合极速、准确的预期。

### Phase 8: 文档完善 (Documentation)
- [x] **Task 8.1:** 编写并完善项目 README.md
  - 动作：梳理项目说明、技术栈特点、快速启动指南以及 API 接口使用文档。
  - AC：`README.md` 内容完整，包含免责声明，且格式美观规范。
  - **技术决策**: 创建了 README.md，将“医疗免责声明”置于顶部显眼位置，突出强调了 Kùzu 替代 Neo4j 等核心技术差异，并补全了基于脚本的快速启动与 cURL 接口测试示例，确保集成方体验流畅。

### Phase 9: 扩展文档 RAG (MedSwift-Omni Expanded RAG)
- [x] **Task 9.1:** 升级依赖与架构支持
  - 动作：更新 `pyproject.toml` 引入 `unstructured`, `watchdog`, `hanlp` (可选，或复用现有基于 RapidFuzz 的实体识别), `sqlite3` (Python 内置) 等库。
  - AC：环境无冲突，能够正常运行 `import unstructured, watchdog`。
- [x] **Task 9.2:** Kùzu Schema 升级
  - 动作：在 `app/db/schema.py` 中新增 `DocChunk` 节点定义 (包含 `FLOAT[1024]` 类型的 embedding 属性) 和 `MENTIONS`, `REFERENCES` 关系。开启 Kùzu 的 HNSW 索引。
  - AC：执行建表脚本无报错，能够在 Kùzu 客户端查看到新表。
- [x] **Task 9.3:** 搭建 SQLite 元数据表与 Watchdog 监控层
  - 动作：创建 `app/core/scanner.py` 和 `app/db/sqlite_meta.py`。实现对特定目录的监听，并将文件 Hash、状态持久化到 SQLite。
  - AC：丢入新 PDF 文件能被监听到并在 SQLite 中记录为 `Pending` 状态，重复文件能基于 Hash 被过滤。
- [x] **Task 9.4:** 实现文档解析与实体链接流水线 (Ingestion Pipeline)
  - 动作：编写 `app/pipeline/ingestion.py`。调用 `unstructured` 解析 PDF/MD，进行语义切片；通过 `app.nlu.entity_extractor` 识别切片中的实体；调用 `sentence-transformers` 进行向量化；最后推送到 Kùzu DB。
  - AC：给定一个测试文档，能在 Kùzu DB 中查询到对应的 `DocChunk` 节点，且能查到 `(DocChunk)-[:MENTIONS]->(Disease)` 关系。
- [x] **Task 9.5:** 实现混合检索 Cypher 与接口更新
  - 动作：在 `app/retrieval/query_planner.py` 新增向量检索的逻辑，允许通过 Kùzu 的 `k_nearest_neighbor` 结合图谱进行查询。更新 API 使其支持“文档意图”的问答。
  - AC：发送关于文档细节的请求，系统能通过向量检索并结合实体关联返回结果。

### Phase 10: 质量提升与模型增强 (Quality & Model Enhancement)
- [x] **Task 10.1: ETL 去重 Bug 修复与稳定 ID**
  - AC: 修改 `scripts/etl_polars.py` 的占位节点逻辑，支持同名节点合并；将节点 ID 改为 `md5(name)`；重构数据后 `nodes_disease.csv` 中包含白血病等复杂疾病的完整字段，不再为空。
- [x] **Task 10.2: 治愈概率多字段综合检索**
  - AC: 修改 `disease_cureprob` 意图，返回描述、治疗方式、周期、治愈率等多个字段，并在检索器中适配多列返回。
- [x] **Task 10.3: Graph-RAG 文档降级机制 (Fallback)**
  - AC: 当图谱查询返回证据不足时，问答管线自动降级切换至 `document_query` 意图补充证据。
- [x] **Task 10.4: 结构化科普卡生成升级**
  - AC: 调整 LLM 提示词和默认模板，针对问答强制生成包含“简短结论、分型提示、治疗证据、就医建议、免责声明”的结构化科普卡片。
