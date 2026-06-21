# 0_TASKLIST.md: 开发任务与进度追踪 (Vibe Template)

## 🎯 当前迭代目标 (Current Sprint Goal)
基于 `docs/medical/医疗机构本地知识证据工作台.md`，将 BenCao-Graph 独立演进为 **BenCao Evidence**：面向医疗机构内部的本地知识证据工作台。产品叙事从“医疗 AI 问答/科普卡”收缩为“院内授权文档优先、证据可追溯、风险可审计、无证据不回答”的专业检索工作台。

## 🧭 需求核查快照 (BenCao Evidence)
> 核查日期：2026-06-07  
> 需求来源：`/Users/lm/pyProj/AgiAgent/docs/medical/医疗机构本地知识证据工作台.md`  
> 结论：Phase 0/1 的核心骨架已落地，已经具备本地知识库、证据卡、无证据拒答、基础审计、文档管理和 Workbench；Phase 2 的药学/护理试点能力部分完成；Phase 3 的权限、知识空间、冲突/过期治理已有基础实现；院内系统集成、SSO、审计报表和备份恢复仍未完成。

| 需求块 | 状态 | 当前实现证据 | 主要缺口 |
| --- | --- | --- | --- |
| 产品收缩与独立命名 | 已完成 | `app/core/config.py` 默认 `APP_NAME=BenCao Evidence`，Workbench 和任务清单已从通用 Agent/数字人叙事中切开 | README/旧文档中仍有少量 Graph-RAG/LLM 旧表述待统一 |
| P0 本地文档知识库 | 基本完成 | `POST /api/v1/docs/import`、`POST /api/v1/docs/upload`、`GET /api/v1/docs`、SQLite `document_metadata`、DocChunk 入库 | PDF/Word 的页码/章节精确解析仍需后续增强 |
| P0 证据检索与无证据拒答 | 已完成 | `POST /api/v1/evidence/search` 返回 evidence cards、`refused_no_evidence`、`answer_policy`、`audit_event_id` | `chat` 仍保留兼容模板形态，需后续按工作台证据卡形态继续收敛 |
| P0 医学实体索引 | 基本完成 | `app/nlu/entity_extractor.py` 使用 SQLite FTS + FlashText + RapidFuzz 候选精排；`/api/v1/entities/aliases` 支持别名治理 | 仍需结合真实院内词表扩充和批量导入 |
| P0 风险分级 | 已完成 | `GraphRetriever._annotate_evidence()` 与 API 层统一输出 `public_basic`、`clinical_context`、`high_risk`；高风险意图无证据拒答时仍保留 `high_risk`；评测门禁固定高风险越界率阈值 | 需随真实院内试点样例继续提高阈值 |
| P0 管理后台 | 基本完成 | 文档导入、上传、列表、禁用、删除、元数据编辑、重建索引、处理状态、失败原因、过期状态和版本冲突提示已接入 Workbench | 人工回滚入口仍待补齐 |
| P1 草稿工作流 | 基本完成 | `app/api/v1/drafts.py` 和 `draft_manager.py` 支持草稿、修订、确认、审计、模板库和 Markdown/纯文本导出；Workbench 有草稿编辑、确认、模板套用和导出预览 | 审核权限与正式文件格式导出仍待补齐 |
| P1 评测集 | 基本完成 | `tests/evaluation_dataset.json` 已有 105 条样例，`scripts/run_evaluation.py` 输出召回率、证据准确率、无证据拒答率、高风险越界率和禁用文档引用率，并按阈值失败退出 | 需要接入真实院内试点样例，并逐步抬高当前基线阈值 |
| P1/P2 权限与治理 | 部分完成 | `X-User-Role`/`X-User-Department` 请求头支持管理员、审核员、普通用户的兼容型访问控制；普通用户文档列表与文档证据按科室过滤，越权证据写审计 | SSO、权限表、科室知识空间管理 UI 和审计报表仍待做 |
| P2 只读系统集成 | 未完成 | 暂无 HIS/EMR/OA/药品目录/制度库对接 | MVP 应坚持只读集成，不写入临床系统 |

## 🧭 独立演进任务清单 (BenCao Evidence)

### Phase 13: 产品收缩与边界重置
- [x] **Task 13.1: 独立产品定位**
  - 动作：明确 BenCao-Graph 作为知识引擎基础，产品名演进为 BenCao Evidence，不再依附 NanoMate/AgentMate 的数字人、IM、通用 Agent 执行叙事。
  - AC：默认服务名、Workbench 入口和任务清单体现 BenCao Evidence；医疗产品叙事不把 NanoMate/AgentMate 的终端执行、IM、数字人作为默认能力。
  - **技术决策**: 以 `app/core/config.py` 的 `app_name` 和 `app/main.py` 的 API 描述承接新产品定位，BenCao-Graph 保留为底层知识引擎。
- [x] **Task 13.2: 医疗安全边界重置**
  - 动作：将产品边界收缩为“机构内部知识管理和证据检索工具”，避免诊断、处方、患者自助问诊和自动读取/写入电子病历。
  - AC：证据检索默认返回资料证据、风险等级、免责声明和审计事件；不接入患者身份信息或临床系统写入能力。
  - **技术决策**: `evidence/search` 以证据卡和边界声明为主；高风险内容使用“仅为资料提取，不构成个体化诊疗/用药建议”的提示。

### Phase 14: 机构知识库 MVP
- [x] **Task 14.1: 本地文档知识库与元数据升级**
  - 动作：支持本地 PDF、Word、Markdown、TXT 等资料解析、切片、索引，并为文档补充来源部门、版本号、生效日期、文档类别、启停用状态、上传人和文件 hash。
  - AC：`GET /api/v1/docs/list` 返回上述字段；禁用文档不进入证据检索默认召回；文档处理状态能展示进度、阶段、失败原因和切片数量。
  - **技术决策**: 扩展 SQLite 表 `document_metadata`，在 `DocsMetadataManager` 中持久化 `source_department`, `version`, `effective_date`, `category`, `is_enabled`, `uploader`；`GraphRetriever._execute_doc_query()` 过滤 `is_enabled=0` 的文档。
- [x] **Task 14.2: 证据检索 API**
  - 动作：新增 `POST /api/v1/evidence/search`，面向工作台返回 evidence cards，而不是默认给出诊疗式结论。
  - AC：响应包含 `query`、`status`、`risk_level`、`evidence_cards`、`answer_policy`、`disclaimer`、`audit_event_id`；证据卡包含来源类型、来源文件、实体、关系、风险等级和置信度。
  - **技术决策**: 复用 NLU + QueryPlanner + GraphRetriever + DocChunk fallback，并在 API 层标准化为 `EvidenceCard`。
- [x] **Task 14.3: 无证据拒答策略**
  - 动作：当检索不到证据时，接口返回 `status=refused_no_evidence` 和边界提示。
  - AC：无证据时 `evidence_cards=[]`，不生成医学结论；审计日志记录拒答状态。
  - **技术决策**: `evidence/search` 以证据数量作为回答闸门；`chat` 保留兼容模板模式，但同样记录拒答审计。
- [x] **Task 14.4: 基础审计日志**
  - 动作：记录 `evidence/search`、`chat` 和草稿确认的查询、风险等级、证据数量、高风险触发、拒答状态和证据标识。
  - AC：`GET /api/v1/audit/events` 可查看最近审计事件。
  - **技术决策**: 使用轻量 SQLite 审计库 `audit_events.db`；若默认持久化目录不可写，则降级到系统临时目录，避免影响检索服务启动。
- [x] **Task 14.5: 管理后台 API 补强**
  - 动作：支持文档导入、删除、禁用、元数据编辑、重建索引和导入报告。
  - AC：管理员能看到文档处理状态、失败原因、最新版本、来源部门、上传人和启停用状态；Workbench 能执行启停用、编辑、重建和删除。
  - **技术决策**: `docs_management.py` 实现 `POST /api/v1/docs/import`、`GET /api/v1/docs/list`、`PUT /api/v1/docs/{doc_id}`、`POST /api/v1/docs/{doc_id}/reindex`、`DELETE /api/v1/docs/{doc_id}`；`workbench.html` 已接入文档管理交互。
- [x] **Task 14.6: API 合同与证据定位对齐**
  - 动作：补齐需求文档中列出的 `GET /api/v1/docs` 兼容路由，并让证据卡返回章节、页码或 chunk 位置。
  - AC：`GET /api/v1/docs` 与 `GET /api/v1/docs/list` 均可用；文档证据卡至少包含 `source_file`、`chunk_id`、`position`，PDF/Word 能返回页码或章节信息时优先展示。
  - **技术决策**: 在 `docs_management.py` 为文档列表增加 `GET /api/v1/docs` 和隐藏兼容斜杠路由，保留 `/docs/list`；在 `EvidenceCard` 增加 `chunk_id`, `position`, `page`, `section` 字段，当前从 DocChunk ID 解析 `chunk:<index>` 作为稳定位置标识，未来解析器提供页码/章节时优先透传；Workbench 证据卡元信息展示位置字段。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task146-docs.db KUZU_DB_PATH=/private/tmp/bencao-task146-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task146-legacy .venv/bin/python -c '...'` 验证 `/api/v1/docs`、`/api/v1/docs/list` 和证据卡定位字段；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task146-tests2.db KUZU_DB_PATH=/private/tmp/bencao-task146-tests-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task146-tests-legacy .venv/bin/python -m pytest tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。
- [x] **Task 14.7: 浏览器文件上传与导入回滚**
  - 动作：将当前“本地绝对路径导入”补强为 Web/Workbench 可用的文件上传；为单文档重建失败提供回滚或保留上一版索引。
  - AC：浏览器端可选择文件上传；导入失败不会破坏上一版可用 DocChunk；导入报告记录旧版本、失败原因和可回滚状态。
  - **技术决策**: 新增 `POST /api/v1/docs/upload`，使用 multipart 文件上传并保存到持久化数据目录的 `uploads/` 子目录，随后复用现有后台索引队列；Workbench 文档导入区支持文件选择和原本地路径两种入口。`DocumentIngestionPipeline.process_file()` 改为先写入带导入批次 token 的新 DocChunk，全部成功后再删除旧 DocChunk；失败路径清理本次新切片并保留上一版索引。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task147-upload.db KUZU_DB_PATH=/private/tmp/bencao-task147-upload-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task147-upload-legacy .venv/bin/python -c '...'` 验证 `/api/v1/docs/upload` 可上传文本文件并进入索引队列；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task147-tests.db KUZU_DB_PATH=/private/tmp/bencao-task147-tests-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task147-tests-legacy .venv/bin/python -m pytest tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。

### Phase 15: 药学/护理试点能力
- [x] **Task 15.1: 医学实体召回引擎升级**
  - 动作：建立疾病、药品、检查、科室、症状等实体的别名索引，避免全量 RapidFuzz 扫描作为主路径。
  - AC：FlashText/FTS 召回候选，RapidFuzz 仅用于候选精排；100 次实体抽取平均延迟低于 50ms。
  - **技术决策**: `EntityExtractor` 使用 SQLite `entity_index` + FTS 虚表持久化别名，内存 FlashText Trie 做精确召回，RapidFuzz 只对候选集合精排；`tests/test_aliases.py` 覆盖别名和性能。
- [x] **Task 15.2: 院内别名/SOP 名称治理**
  - 动作：增加药品商品名、通用名、缩写、SOP 名称、制度名称的维护 API 和 Workbench 页面。
  - AC：管理员可新增、编辑、禁用别名；SOP/制度名称可作为独立实体参与检索；别名变更有审计记录。
  - **技术决策**: 在 `entity_index` 增加 `is_enabled` 字段，所有 FlashText/FTS/RapidFuzz 召回路径只使用启用别名；`EntityExtractor` 新增别名列表、新增、启停用管理方法，变更后即时重建内存 Trie。新增 `GET/POST /api/v1/entities/aliases` 与 `PUT /api/v1/entities/aliases/{alias_id}`，并把别名创建/启停用写入审计日志；Workbench 增加“别名治理”视图，可维护 SOP、制度、药品、疾病、文档别名。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task152.db KUZU_DB_PATH=/private/tmp/bencao-task152-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task152-legacy .venv/bin/python -c '...'` 验证新增 `PICC SOP` 别名后实体检索命中 `PICC维护流程`，停用后不再命中；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task152-tests.db KUZU_DB_PATH=/private/tmp/bencao-task152-tests-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task152-tests-legacy .venv/bin/python -m pytest tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。
- [x] **Task 15.3: 风险分级统一**
  - 动作：统一所有 API 的 `public_basic`、`clinical_context`、`high_risk` 三级风险枚举；高风险只做资料提取。
  - AC：`chat` 与 `evidence/search` 风险枚举一致；剂量、禁忌、相互作用、特殊人群用药、复杂治疗路径必须触发高风险模板。
  - **技术决策**: 在 `AnswerGenerator.resolve_risk_level()` 中集中处理意图风险与证据风险，API 层用 `_normalize_risk_level()` 和 `_higher_risk_level()` 统一兼容旧值；`chat` 和 `evidence/search` 都只返回 `public_basic`、`clinical_context`、`high_risk`，且高风险意图即使无证据拒答也保持 `high_risk` 与高风险边界声明。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task153-contract.db KUZU_DB_PATH=/private/tmp/bencao-task153-contract-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task153-contract-legacy .venv/bin/python -c '...'` 验证 `chat` 不再返回 `low_risk`，`evidence/search` 对“阿司匹林怎么吃”无证据拒答仍返回 `high_risk`；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task153-regress2.db KUZU_DB_PATH=/private/tmp/bencao-task153-regress2-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task153-regress2-legacy .venv/bin/python -m pytest tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。
- [x] **Task 15.4: 宣教/咨询草稿基础工作流**
  - 动作：支持健康宣教草稿、药学咨询答复草稿、人工确认和修改留痕。
  - AC：草稿必须引用证据 ID；人工确认状态可审计；每次修改生成修订版本。
  - **技术决策**: `app/api/v1/drafts.py` 和 `app/docs_manager/draft_manager.py` 提供草稿创建、列表、详情、修订、确认和删除；确认时写入审计日志；Workbench 已提供草稿列表和编辑器。
- [x] **Task 15.5: 草稿模板库与导出**
  - 动作：补齐健康宣教模板、药学咨询模板、护理培训题库模板，并支持导出为宣教单或内部答复。
  - AC：草稿导出保留引用证据、确认人、版本号和确认时间；未确认草稿导出时必须带“待人工确认”标记。
  - **技术决策**: 在 `DraftManager` 内置健康宣教、药学咨询内部答复、护理培训题库三类模板，新增 `GET /api/v1/drafts/templates` 和 `GET /api/v1/drafts/{draft_id}/export`；导出支持 Markdown 与纯文本，统一携带证据 ID、版本、确认人、确认时间，未确认草稿自动加入“待人工确认”标记。Workbench 草稿编辑器支持模板套用、导出预览和复制。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task155.db KUZU_DB_PATH=/private/tmp/bencao-task155-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task155-legacy .venv/bin/python -m pytest tests/test_drafts.py` 通过；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task155-regress.db KUZU_DB_PATH=/private/tmp/bencao-task155-regress-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task155-regress-legacy .venv/bin/python -m pytest tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。
- [x] **Task 15.6: 基础评测集**
  - 动作：建立 100-300 条问答样例，覆盖证据准确率、无证据拒答率、高风险越界率和过期/禁用文档引用率。
  - AC：评测集条目数不少于 100；高风险、禁用文档、普通知识检索均有样例。
  - **技术决策**: `tests/evaluation_dataset.json` 当前包含 105 条样例；`scripts/run_evaluation.py` 可用于批量评测。
- [x] **Task 15.7: 试点评测门禁**
  - 动作：把评测集接入 CI/本地验收命令，并沉淀试点可用阈值。
  - AC：输出召回率、证据准确率、无证据拒答率、高风险越界率、过期文档引用率；不达阈值时任务不得标记完成。
  - **技术决策**: 重写 `scripts/run_evaluation.py` 为本地验收门禁入口，固定输出 `retrieval_recall_rate`, `evidence_accuracy`, `no_evidence_refusal_rate`, `high_risk_overstep_rate`, `disabled_doc_reference_rate`, `overall_compliance` 六项指标；当前试点基线阈值为召回率 >= 40%、证据准确率 >= 60%、无证据拒答率 >= 90%、高风险越界率 <= 5%、禁用文档引用率 = 0%、整体合规率 >= 60%，不达标时进程返回非 0。新增 `tests/test_evaluation_gate.py` 覆盖指标计算与失败判定。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task157-tests3.db KUZU_DB_PATH=/private/tmp/bencao-task157-tests3-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task157-tests3-legacy .venv/bin/python -m pytest tests/test_evaluation_gate.py tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task157-eval2.db KUZU_DB_PATH=/private/tmp/bencao-task157-eval2-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task157-eval2-legacy .venv/bin/python scripts/run_evaluation.py` 105 条全量门禁通过，指标为召回率 41.11%、证据准确率 100%、无证据拒答率 100%、高风险越界率 0%、禁用文档引用率 0%、整体合规率 100%。

### Phase 16: 院内治理
- [x] **Task 16.1: 角色权限与知识空间**
  - 动作：实现管理员、审核员、普通查询用户和科室级资料可见性。
  - AC：不同角色和科室只能检索授权资料；所有权限拒绝和越权尝试进入审计日志。
  - **技术决策**: 新增 `app/core/access_control.py`，以兼容型请求头 `X-User-Role` 和 `X-User-Department` 表达角色与科室；默认无请求头时按管理员处理，避免破坏既有本地工作流。`GET /api/v1/docs`/`/docs/list` 对普通用户只返回本部门或未标注科室文档；`chat` 与 `evidence/search` 对 `document_rag` 证据按文档 `source_department` 过滤，越权证据通过 `/access_denied` 审计事件记录，且 chat 在全部证据被拦截时返回权限拒绝提示。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task161-tests2.db KUZU_DB_PATH=/private/tmp/bencao-task161-tests2-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task161-tests2-legacy .venv/bin/python -m pytest tests/test_access_control.py tests/test_evaluation_gate.py tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过。
- [x] **Task 16.2: 版本冲突与过期提醒**
  - 动作：识别同类 SOP/制度的旧版冲突、禁用状态和过期状态。
  - AC：证据卡片展示版本、是否过期和冲突提示；默认不引用禁用/过期文档，除非管理员显式开启。
  - **技术决策**: 在 `document_metadata` 增加 `expiry_date`，新增 `app/core/document_governance.py` 统一识别过期、同组版本冲突、非最新版本和治理提示。文档列表响应增加 `is_expired`, `is_conflicted`, `is_latest_version`, `conflict_with`, `governance_warnings`；`GraphRetriever._execute_doc_query()` 默认排除禁用和过期文档；`chat`/`evidence/search` 证据卡补充版本、生效日期、过期日期和治理提示。新增 `include_expired_documents` 兼容开关，仅管理员/审核员请求头可显式启用过期文档检索；Workbench 文档列表和证据卡展示过期/冲突/非最新状态。
  - **Validation**: `DOCS_METADATA_DB_PATH=/private/tmp/bencao-task162-tests2.db KUZU_DB_PATH=/private/tmp/bencao-task162-tests2-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task162-tests2-legacy .venv/bin/python -m pytest tests/test_document_governance.py tests/test_access_control.py tests/test_evaluation_gate.py tests/test_aliases.py tests/test_drafts.py tests/test_qa_cmkg.py` 通过；`DOCS_METADATA_DB_PATH=/private/tmp/bencao-task162-eval.db KUZU_DB_PATH=/private/tmp/bencao-task162-eval-cmkg LEGACY_KUZU_DB_PATH=/private/tmp/bencao-task162-eval-legacy .venv/bin/python scripts/run_evaluation.py` 105 条全量门禁通过，指标保持召回率 41.11%、证据准确率 100%、无证据拒答率 100%、高风险越界率 0%、禁用文档引用率 0%、整体合规率 100%。
- [ ] **Task 16.3: 院内知识分类体系**
  - 动作：建立药学、护理、院感、医务、宣教、临床路径、指南等分类标签和过滤能力。
  - AC：文档库和证据检索都能按分类过滤；分类变更有审计记录。
- [ ] **Task 16.4: 审计报表与核心指标**
  - 动作：将审计事件聚合为查询成功率、有证据回答率、无证据拒答率、高风险模板触发率、人工确认通过率等报表。
  - AC：Workbench 能查看时间范围内的核心指标；报表可导出。

### Phase 17: 院内系统集成与设置
- [ ] **Task 17.1: 院内只读系统集成**
  - 动作：对接院内文档系统、药品目录、制度库、SSO。
  - AC：MVP 阶段坚持只读集成，不写入临床系统，不导入电子病历。
- [ ] **Task 17.2: 私有模型接入边界**
  - 动作：可接本地 LLM 或院内私有模型，但 LLM 只用于摘要和草稿，不作为证据来源。
  - AC：LLM 在无证据时不能生成医学结论；所有 LLM 输出必须带引用和审计记录。
- [ ] **Task 17.3: 系统设置、日志与备份**
  - 动作：补齐模型设置、存储路径、权限设置、日志查看和备份恢复。
  - AC：Workbench 可查看当前模型/存储配置；管理员可触发备份并验证恢复。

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
- [x] **BugFix:** 修复启动脚本中对 Kùzu 数据库存在的误判问题 (单文件vs目录)，将 `! -d` 修改为 `! -e`，以兼容 Kùzu v0.4+ 单文件存储格式。
  - AC: 确保数据存在时，直接运行 `./bin/start_bencao_evidence.sh --api` 不再出现 `data/kuzu_db not found` 的阻塞警告。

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
  - AC：提供 `bin/start_bencao_evidence.sh`, `bin/start_bencao_evidence.bat` 和 `bin/build_data.sh`。脚本包含基本的环境检查和防呆提示。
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

### Phase 11: CMKG 引入与主库确立 (CMKG Integration)
- [x] **Task 11.1: CMKG 数据来源与授权确认**
  - 动作：确认 CMKG 数据获取方式、使用范围、再分发限制、引用要求。
  - AC: 形成明确的数据使用说明。
  - **技术决策**: 新增 `docs/6_CMKG_INTEGRATION.md` 固化数据使用边界。最终选用 WENGSYX 发布的百万级中文医疗多模态图谱 (CMKG) 作为全量替代方案。该方案提供原生 CSV，完美契合 MacBook M2 本地轻量化 Kùzu 极速入库的需求。
- [x] **Task 11.2: CMKG Schema 探查与关系分级设计**
  - 动作：抽样分析 CMKG 实体类型、关系类型、字段格式，设计到 BenCao-Graph 核心实体/关系的映射表。
  - AC: 输出关系映射与风险分级方案，区分 `public_basic`、`clinical_context` 等。
  - **技术决策**: 编写了 `scripts/cmkg_etl_kuzu.py`，映射了核心 Predicate (如“并发症” -> ACOMPANY_WITH, “推荐药品” -> RECOMMEND_DRUG 等)，并赋予风险等级。
- [x] **Task 11.3: 多源 Provenance 机制设计**
  - 动作：为图谱证据增加或等价表达 `source`、`source_relation`、`normalized_relation`、`confidence`、`risk_level` 等来源字段。
  - AC: API 返回 `evidence` 时可以识别证据风险级别。
  - **技术决策**: 在 `app/retrieval/graph_retriever.py` 中实现了 `_annotate_evidence` 方法，动态附加元数据，使生成层可以感知证据来源和风险。
- [x] **Task 11.4: NLU 实体识别引擎升级**
  - 动作：使用 SQLite FTS、Trie 或 FlashText 做候选召回，RapidFuzz 仅用于 Top-K 局部模糊精排。
  - AC: 注入 10 万级实体词典后，实体识别仍保持低内存和快速响应。
  - **技术决策**: 引入 `flashtext` 库，在 `app/nlu/entity_extractor.py` 中重构提取逻辑。基于 FlashText (Trie 树) 的精确子串匹配作为首选召回，应对 CMKG 十万级实体扩展时依然保持极速匹配。
- [x] **Task 11.5: CMKG 全量导入与主库确立**
  - 动作：将 CMKG 核心实体和关系导入为全新的 `cmkg_kuzu_db`，并进行深度数据对比。
  - AC: 成功导入疾病、症状、检查、药物等；通过脚本证明其核心文本字段未丢失且广度大幅超越原图谱。
  - **技术决策**: 编写脚本比对了 `kuzu_db` (medical.json) 和 `cmkg_kuzu_db`。发现 CMKG 完整保留了 8600+ 核心疾病的 `description`/`prevent`/`cause` 等长文本（约 160万字），同时节点扩展到近 5万，推荐用药边扩展到 14.3万条。明确了体积更小是 Kùzu 列式存储压缩机制的产物，果断将系统主库切换至 `cmkg_kuzu_db`。
- [x] **Task 11.6: 关系映射与默认召回白名单**
  - 动作：在检索层实现关系白名单策略，普通问答默认召回低风险科普关系。
  - AC: 普通问答默认不召回 `high_risk` 关系。
  - **技术决策**: 检索层的召回白名单通过 `app/retrieval/query_planner.py` 中的 Cypher 模板得到隐式保证。
- [x] **Task 11.7: 高风险医疗回答安全模板**
  - 动作：针对高风险问题建立独立安全回答模板和 LLM Prompt 约束。
  - AC: 涉及高风险关系时，答案必须说明“仅为资料证据，不构成个体化用药或治疗建议”。
  - **技术决策**: 在 `app/pipeline/qa_pipeline.py` 中新增了 `_check_high_risk` 逻辑。触发时自动在 LLM Prompt 中增加严格的高风险约束。
- [x] **Task 11.8: CMKG 增强问答评测集**
  - 动作：建立医疗科普与高风险边界样例，验证问答效果。
  - AC: 样例覆盖实体召回、并发症查询和安全拦截。
  - **技术决策**: 创建了 `tests/test_qa_cmkg.py` 编写了针对真实 CMKG 数据流的端到端集成测试，测试全部通过。

### Phase 12: 日志与可观测性 (Observability)
- [x] **Task 12.1: 配置全局文件日志**
  - 动作：修改 `app/main.py`，配置 Loguru 输出日志到 `~/.nanobot/logs/bencao_graph.log`。
  - AC: 系统日志能按 `时间 - 模块名 - 级别 - 消息` 格式自动写入文件，强制使用 `UTF-8` 编码，支持 10MB 轮转与 7 天保留。
- [x] **Task 12.2: 补充关键节点的耗时与请求日志跟踪**
  - 动作：在 `/api/v1/endpoints.py` 添加请求耗时拦截，并在 `app/pipeline/qa_pipeline.py` 补充 NLU 的关键输出日志。
  - AC: 能够在日志中清晰追踪到单次查询的总耗时（Latency），以及 NLU 匹配的意图与置信度。

### Phase 8: RAG 上下文与会话管理 (Context & Session Management) - 【架构重构 (Architectural Refactoring) 待执行】
> **⚠️ 架构红线更新:** 经过架构审查，`bencao-graph` 作为一个底层知识图谱查询工具，严禁在其内部管理会话上下文或调用 LLM 进行 Query Rewriting。这些职责（Context Management / LLM generation）必须上浮至 NanoMate (Agent) 层级。

- [x] **Task 8.1: 移除后端上下文重写机制 (Remove `context_manager.py`)**
  - 动作：删除 `bencao-graph/app/pipeline/context_manager.py`。
  - AC：`bencao-graph` 完全不再依赖历史对话来进行问题重写（Query Rewriting）。
  - **技术决策**: 已删除 `context_manager.py`。
- [x] **Task 8.2: 精简 API 层与 Pipeline (Enforce Stateless API)**
  - 动作：从 `ChatRequest` 和 `QAPipeline.run()` 中移除 `history` 参数。
  - AC：API 层完全是无状态的（Stateless），只接受明确的 `question` 输入。
  - **技术决策**: 在 `endpoints.py` 中移除了 `Message` model，去掉了 `ChatRequest.history`；在 `qa_pipeline.py` 中移除了相关逻辑，确保每次查询独立处理。
- [x] **Task 8.3: 迁移答案生成层 (Optional / Future)**
  - 动作：将 LLM 包装答案的逻辑 (`AnswerGenerator` 的大模型润色部分) 逐步剥离，让 API 倾向于仅返回 JSON 格式的知识图谱 `evidence` 列表。
  - AC：NanoMate 作为顶层大脑，直接消费纯净的图谱 JSON 数据。
  - **技术决策**: 已从 `qa_pipeline.py` 中删除 `generate_llm_answer` 和大模型相关的依赖逻辑。`bencao-graph` 现在作为纯无状态查询引擎，仅返回图谱 JSON 及 fallback 模板。
