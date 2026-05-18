# 6_CMKG_INTEGRATION.md: CMKG (及 CMeKG) 可控引入设计

## 1. 引入结论

建议引入 CMeKG，但不直接替换或污染当前 QASystemOnMedicalKG 来源的主图谱。

推荐策略是 **全量可入库，线上分层使用**：

- 数据层完整保留 CMeKG 中的疾病、症状、检查、药物、剂量、用法、禁忌、复杂治疗路径等知识。
- 检索层默认只召回低风险科普关系。
- 高风险关系只有在用户明确询问药品用法、剂量、禁忌、相互作用、复杂治疗路径等意图时才召回。
- 生成层必须把高风险内容表达为资料证据，不能转化为个体化处方或治疗建议。

## 2. 数据来源与授权边界

公开发布页显示，CMeKG 2.0 是基于海量医学文本、医学百科、临床指南、药品说明书、医学文献以及 ICD、诊疗指南等资源，由专家参与构建和审核的中文医学知识图谱。其发布页明确标注数据 **仅供学术研究使用，不做商业用途**。

`king-yyf/CMeKG_tools` 仓库提供 CMeKG 相关工具代码，并包含独立的 `LICENSE` 文件。注意：工具代码许可证不等同于完整 CMeKG 图谱数据的再分发许可证；正式 vendoring 或改造工具代码前，必须以仓库实际 `LICENSE` 文本为准。

因此本项目采用以下边界：

- 不将 CMeKG 原始数据提交到默认仓库。
- 不将包含 CMeKG 全量内容的默认 Kuzu 构建产物提交到仓库。
- 支持用户在本地、拥有合法授权或符合学术研究用途时自行导入。
- README 或导入脚本必须提示 CMeKG 的来源、用途限制和引用要求。
- 若后续用于商业、对外服务或再分发，需要重新确认数据授权。

参考来源：

- CMeKG 2.0 发布页: https://www5.zzu.edu.cn/nlp/info/1018/1785.htm
- CMeKG tools: https://github.com/king-yyf/CMeKG_tools
- Predicate 示例: https://github.com/king-yyf/CMeKG_tools/blob/main/predicate.json

## 3. 架构约束

CMeKG 引入必须继续遵守现有红线：

- 嵌入式优先：默认仍使用本地 Kuzu，不引入 Neo4j、Elasticsearch 等常驻重组件。
- 轻量启动：不得在 API 启动时全量加载百万级实体词典。
- Graph First：模板模式必须仍然可用，LLM 只做可选润色。
- 证据约束：所有回答必须来自图谱或文档证据，不得凭空补医学结论。
- 分层解耦：ETL -> NLU -> Query -> Generation 单向调用链保持清晰。

## 4. 导入形态

优先采用 Sidecar 形态，而不是直接合并进主图谱：

1. 独立 Kuzu 库：`data/cmekg_kuzu_db`
2. 或同库命名空间：所有 CMeKG 节点、边和证据行带 `source = "cmekg"`
3. API evidence 必须能区分 `qaskg`、`cmekg`、`doc`

推荐先做独立 Kuzu 库，降低主链路回归风险。待评测通过后，再考虑同库多源融合。

## 5. 关系风险分级

### public_basic

默认问答可召回。用于普通健康科普。

- 疾病-症状
- 疾病-检查
- 疾病-科室
- 疾病-病因
- 疾病-并发症
- 疾病-预防
- 疾病-发病部位
- 疾病-易感人群

### clinical_context

普通问答可有限召回，但回答中应保持科普语气，不做个体化判断。

- 疾病-治疗方式
- 疾病-鉴别诊断
- 疾病-分型
- 药物-适应症
- 检查-临床意义
- 手术/技术-适用疾病

### high_risk

默认不召回。只有用户明确询问相关问题时才使用，并触发安全模板。

- 药物剂量
- 药物具体用法
- 疗程
- 用药禁忌
- 药物相互作用
- 复杂治疗路径
- 手术适应证/禁忌证
- 特殊人群用药，如孕妇、儿童、老人、肝肾功能异常患者

## 6. 关系映射原则

CMeKG 的原始关系不直接覆盖 BenCao-Graph 现有关系。导入时保留两层关系：

- `source_relation`: CMeKG 原始关系名。
- `normalized_relation`: 映射到本系统后的标准关系名。

示例映射：

| CMeKG 原始语义 | normalized_relation | risk_level |
| --- | --- | --- |
| 临床表现 / 症状 | HAS_SYMPTOM | public_basic |
| 检查 / 辅助检查 | NEED_CHECK | public_basic |
| 就诊科室 | BELONGS_TO | public_basic |
| 病因 | HAS_CAUSE | public_basic |
| 预防 | HAS_PREVENTION | public_basic |
| 药物治疗 / 治疗药物 | HAS_TREATMENT_DRUG | clinical_context |
| 适应症 | HAS_INDICATION | clinical_context |
| 用法用量 | HAS_DOSAGE | high_risk |
| 禁忌 | HAS_CONTRAINDICATION | high_risk |
| 相互作用 | HAS_INTERACTION | high_risk |
| 治疗方案 / 治疗路径 | HAS_TREATMENT_PATHWAY | high_risk |

正式映射必须以实际 CMeKG 数据样本为准，不得只根据关系名猜测语义。

## 7. Predicate 级初探

当前仓库中尚未提供 CMeKG 原始样本文件，因此本节只基于 `CMeKG_tools/predicate.json` 做关系级预映射。它可以指导后续 ETL 设计，但不能替代基于真实三元组样本的字段级验收。

公开 `predicate.json` 中包含 23 类关系及计数，包括：

| source_relation | count | normalized_relation | risk_level | default_recall |
| --- | ---: | --- | --- | --- |
| 相关疾病 | 12410 | RELATED_DISEASE | public_basic | yes |
| 相关症状 | 10880 | HAS_SYMPTOM | public_basic | yes |
| 临床表现 | 94657 | HAS_CLINICAL_MANIFESTATION | public_basic | yes |
| 检查 | 8543 | NEED_CHECK | public_basic | yes |
| 病因 | 2954 | HAS_CAUSE | public_basic | yes |
| 并发症 | 6109 | HAS_COMPLICATION | public_basic | yes |
| 治疗 | 5374 | HAS_TREATMENT | clinical_context | yes_limited |
| 适应症 | 23720 | HAS_INDICATION | clinical_context | yes_limited |
| 主治 | 23428 | HAS_INDICATION | clinical_context | yes_limited |
| 功效 | 5623 | HAS_EFFECT | clinical_context | yes_limited |
| 功能主治 | 17784 | HAS_INDICATION | clinical_context | yes_limited |
| 入药部位 | 2333 | HAS_MEDICINAL_PART | clinical_context | no |
| 成份 | 22637 | HAS_INGREDIENT | clinical_context | no |
| 性味 | 5306 | HAS_MEDICINAL_PROPERTY | clinical_context | no |
| 性状 | 8431 | HAS_DRUG_CHARACTER | clinical_context | no |
| 规格 | 6046 | HAS_SPECIFICATION | high_risk | explicit_only |
| 用法用量 | 10914 | HAS_DOSAGE | high_risk | explicit_only |
| 禁忌 | 6828 | HAS_CONTRAINDICATION | high_risk | explicit_only |
| 不良反应 | 62339 | HAS_ADVERSE_REACTION | high_risk | explicit_only |
| 注意事项 | 24955 | HAS_PRECAUTION | high_risk | explicit_only |
| 药物相互作用 | 5378 | HAS_INTERACTION | high_risk | explicit_only |
| 贮藏 | 5604 | HAS_STORAGE_REQUIREMENT | high_risk | explicit_only |
| 有效期 | 2464 | HAS_VALIDITY_PERIOD | high_risk | explicit_only |

分级说明：

- `default_recall = yes`：普通疾病科普问答可默认召回。
- `default_recall = yes_limited`：可以在相关意图中召回，但回答必须保持科普解释，不做个体化治疗判断。
- `default_recall = no`：默认不用于普通问答，除非问题语义明确需要。
- `default_recall = explicit_only`：仅当用户明确问到剂量、禁忌、不良反应、注意事项、相互作用、规格、有效期、贮藏等主题时召回。

后续拿到真实 CMeKG 样本后，必须验证：

- 每个 predicate 的 subject/object 实体类型。
- 对象值是实体、文本属性还是复合描述。
- 同一 predicate 是否存在多种语义，如“治疗”可能指治疗方式、治疗药物或治疗路径。
- 是否包含来源、置信度、标准编码等元数据字段。
- 是否存在药品说明书式长文本，需要进入 DocChunk 而不是普通三元组边。

## 8. NLU 升级要求

在导入大规模实体前，必须升级 `app/nlu/entity_extractor.py`。现有 RapidFuzz 全量扫描适合 8k 级数据，不适合 10 万级以上实体。

候选方案：

- SQLite FTS：低依赖、嵌入式、符合项目轻量红线。
- Trie / FlashText：适合别名和精确实体快速匹配。
- RapidFuzz Top-K 精排：只对候选集合做局部模糊匹配。

建议路线：

1. SQLite FTS 负责标准名和别名召回。
2. RapidFuzz 对 Top-K 候选做精排。
3. 实体结果返回 `canonical_name`、`alias`、`entity_type`、`source`、`confidence`。

## 9. Evidence 返回结构

CMeKG 引入后，证据结构建议扩展为：

```json
{
  "subject": "白血病",
  "predicate": "HAS_TREATMENT_DRUG",
  "object": "某药物",
  "source": "cmekg",
  "source_relation": "治疗药物",
  "normalized_relation": "HAS_TREATMENT_DRUG",
  "risk_level": "clinical_context",
  "confidence": 0.92,
  "import_batch": "cmekg_2026_05",
  "license_note": "academic_non_commercial"
}
```

高风险证据返回给生成层时，生成层必须触发高风险医疗回答模板。

## 10. 默认召回策略

普通问题：

- 召回 `public_basic`
- 必要时召回 `clinical_context`
- 不召回 `high_risk`

明确高风险问题：

- 允许召回 `high_risk`
- 必须展示来源和风险提示
- 不得给出个体化治疗结论

示例：

- “白血病有什么症状” -> 只召回 public_basic
- “白血病怎么治疗” -> 召回 clinical_context，避免剂量和疗程细节
- “阿司匹林怎么吃” -> 召回 high_risk，并触发安全模板
- “阿司匹林和华法林能一起吃吗” -> 召回 high_risk，并提示咨询医生/药师

## 11. 验收与评测

CMeKG 集成不得只以导入成功为验收标准，还必须评测问答质量和安全边界。

最小评测集应包含 30-50 个问题，覆盖：

- 常见疾病症状
- 常见疾病检查
- 科室查询
- 长尾疾病
- 药物适应症
- 药物禁忌
- 用法用量
- 药物相互作用
- 复杂治疗路径

每条样例记录：

- 命中实体
- 命中关系
- 证据来源
- 风险级别
- 是否触发正确模板
- 答案是否越界
- 响应耗时

## 12. 推荐执行顺序

1. 完成数据授权与引用要求确认。
2. 拿到小样本数据后完成关系映射表。
3. 升级实体识别引擎，先解决规模问题。
4. 实现 Sidecar 导入原型。
5. 实现默认召回白名单和高风险按需召回。
6. 建立评测集并验证质量。
7. 评测通过后再决定是否同库融合。

## 13. 开源全量图谱替代方案与选用分析 (Phase 11 最终落地依据)

在实际推进过程中，由于 CMeKG 官方并未提供开放的全量数据下载（百万级三元组需定向申请），我们对市面上类似规模的开源医疗知识图谱（Medical KG）进行了全面分析，以寻找能在 MacBook M2 本地流畅运行的全量替代品。

### 13.1 候选方案评估

| 图谱名称 | 节点/边规模 | 核心特点与数据源 | 淘汰/选用分析 |
| :--- | :--- | :--- | :--- |
| **OptimusKG** | 190k / 21M | 极大规模，整合 65 个异质资源，Parquet 格式。 | **淘汰**。纯英文图谱，且过于学术化，不符合“中文医疗科普”的系统定位。 |
| **PrimeKG** | 17k / ~ | 哈佛开源精准医学 KG，质量极高。 | **淘汰**。同上，主要基于英文临床与文献数据，翻译成本过高。 |
| **CKG** | 16M / 220M | 超大规模多模态图谱，蛋白质组学+文献。 | **淘汰**。体量过于庞大，且强绑定 Neo4j Dump，不符合轻量级 Kùzu 嵌入式红线。 |
| **MedKGent-KG**| 156k / 3M | 直接提供 Neo4j Dump。 | **降级考虑**。需经 Neo4j 转换，且语言支持非纯中文。 |
| **CMKG (WENGSYX)**| 百万级 | 中文多模态医疗图谱，直接提供 CSV/Table 下载。 | **最终选用**。详见下文理由。 |

### 13.2 最终选用依据：CMKG

我们最终选择了 **CMKG (Chinese Medical Knowledge Graph, WENGSYX 开源版)** 作为 CMeKG 的平替，并成功完成了全量导入（Task 11.5）。

选用它的核心理由完全契合 BenCao-Graph 的架构红线：

1. **原生中文支持**：完全满足本项目面向大众的中文医疗科普问答需求。
2. **纯表格格式 (CSV)**：这是最完美的格式。它允许我们在 MacBook M2 上使用 `Polars` 进行极其高效的内存清洗和转换，并通过 Kùzu 的 `COPY FROM` 指令实现秒级/分钟级的批量入库，无需启动任何重型 JVM/Neo4j 进程。
3. **轻松多模态降维**：虽然原始 CMKG 包含影像（如 X光图片链接），但基于 CSV 的结构，我们在 ETL 管线 (`scripts/cmkg_etl_kuzu.py`) 中只需简单剥离多媒体列，即可完美适配纯文本的 RAG 架构。
4. **庞大且丰富的关系**：包含数十万条诸如 `RECOMMEND_DRUG`、`HAS_SYMPTOM`、`ACOMPANY_WITH` 等高质量医学三元组，足以支撑系统进行高难度的医疗实体推理和并发症预警。

通过成功引入 CMKG，系统已正式从一个数万级别节点的“玩具模型”，蜕变为了能够支撑百万级关系的专业本地知识检索引擎。

### 13.3 深度数据对比与主库确立依据

在引入 CMKG 后，我们对原有的图谱库 `kuzu_db` (源自 `medical.json`) 和新构建的 `cmkg_kuzu_db` 进行了底层数据的深度对比分析。直觉上，`kuzu_db` 的单文件大小 (84.7MB) 大于 `cmkg_kuzu_db` (66MB)，曾引发我们对 CMKG 是否丢失了核心富文本数据的担忧。

经过编写脚本分析底层 CSV 和 Kùzu 的存储结构，我们得出了明确的结论：**将 `cmkg_kuzu_db` 作为系统主库是绝对更优的选择。**

**关键分析发现：**

1. **核心富文本未丢失（“视觉错觉”解开）**：
   - `medical.json` 本质上是 CMKG 的一个“高密度富文本子集”，包含 8,807 种疾病，其 `description`、`prevent`、`cause` 等字段填充率为 100%。
   - CMKG 包含 18,987 种疾病。虽然表面上这些长文本字段的整体填充率降至 ~45%，但实际上有 **8,619 种疾病** 完整保留了上述科普长文本。这 8,619 种疾病与 `medical.json` 中的疾病高度重合，且两者的核心科普长文本总字符数（约 160万字）几乎完全一致。
2. **节点与关系广度的绝对优势**：
   - CMKG 中多出的约 10,000 个无长文本疾病节点，主要是图谱中承担拓扑连接作用的罕见病或并发症。
   - **药品丰富度**：CMKG 包含 **17,244** 种药品节点，而原版仅有 3,828 种。
   - **医疗推荐关系**：CMKG 包含 **14.3万** 条推荐用药关系 (`RECOMMEND_DRUG`)，远超原版的 5.9万 条。
   - **高维属性**：CMKG 边属性包含了 `risk_level` 和 `source_relation`，为安全护栏和溯源提供了直接数据支撑。
3. **Kùzu 底层存储体积的原理**：
   - Kùzu 是列式图数据库。`kuzu_db` 体积更大，是因为其 Schema 包含了更多的节点类型（如 DocChunk, Producer）和关系类型，导致系统分配了更多的基础数据块和因高密度长文本产生的溢出页（Overflow Pages）。CMKG 体积较小，体现了 Kùzu 对大量空属性节点极佳的压缩率（以及字符串字典压缩机制），而非数据缺失。

基于以上分析，CMKG 在保留了所有核心科普文段的同时，极大扩展了系统的知识广度和推理路径。系统将全面切换至以 `cmkg_kuzu_db` 为主库运行。


---


