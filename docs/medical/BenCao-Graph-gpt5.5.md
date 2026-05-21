# BenCao-Graph
 **仓库名称** ：`bencao-graph`   
 **项目来源** ：基于 [`liuhuanyong/QASystemOnMedicalKG`](https://github.com/liuhuanyong/QASystemOnMedicalKG) 的二次开发与深度优化   
 **一句话简介** ： **BenCao-Graph 是一个基于 Kùzu 嵌入式图数据库与 Graph-RAG 技术重构的轻量级医疗知识问答系统，在保留 QASystemOnMedicalKG 核心知识图谱逻辑的基础上，显著降低资源占用并增强语义理解与答案生成能力。**   
 **Tagline** ： **古今本草，一图智医** / **Timeless Herbal Wisdom, Graph-Powered Intelligence.** 
---

## 0. 项目定位

BenCao-Graph 是对 `liuhuanyong/QASystemOnMedicalKG` 的现代化重构项目，核心目标不是完全推翻原项目，而是在保留其医疗知识图谱数据结构、问答意图体系和查询逻辑的基础上，进行以下升级：

- 使用 **Kùzu 嵌入式图数据库** 替代 Neo4j，降低部署复杂度和内存占用。
- 使用 **RapidFuzz + 轻量级 NER/规则策略** 替代 AC 自动机的刚性实体匹配。
- 使用 **Embedding 语义匹配** 替代朴素贝叶斯意图分类，提高泛化能力。
- 使用 **Graph-RAG** 替代纯模板回答，使答案更自然、更可解释。
- 使用 **FastAPI** 封装服务接口，支持本地部署、API 调用和后续 Web 前端接入。

本项目主要面向：

- 医疗知识图谱学习与研究
- 健康科普问答
- 图数据库与 RAG 结合实践
- 低资源环境下的本地知识问答系统

> **重要声明** ：BenCao-Graph 仅用于医疗知识科普与技术研究，不构成诊断、处方或治疗建议，不能替代医生诊疗。

---

# 1. 背景与问题分析

## 1.1 原项目概述

`liuhuanyong/QASystemOnMedicalKG` 是一个经典的中文医疗知识图谱问答系统，核心特点包括：

- 使用医疗 JSON 数据构建疾病、症状、药品、检查、食物、科室等实体。
- 使用 Neo4j 存储医疗知识图谱。
- 使用 AC 自动机进行实体匹配。
- 使用朴素贝叶斯或规则进行问题分类。
- 使用 Cypher 查询图谱。
- 使用模板化方式生成答案。

原项目主要模块包括：

| 原模块 | 作用 |
| --- | --- |
| `build_medicalgraph.py` | 构建 Neo4j 医疗知识图谱 |
| `question_classifier.py` | 问题分类与实体识别 |
| `question_parser.py` | 将问题类型转换为 Cypher 查询 |
| `answer_search.py` | 执行 Cypher 查询并组织答案 |
| `chatbot_graph.py` | 命令行问答入口 |

---

## 1.2 原项目主要问题

| 问题 | 具体表现 | 优化方向 |
| --- | --- | --- |
| Neo4j 部署较重 | 需要独立服务、JVM、较高内存 | 替换为 Kùzu 嵌入式图数据库 |
| 启动链路复杂 | 数据库服务、Python 服务分离 | 本地文件数据库，随应用启动 |
| 实体识别死板 | AC 自动机只能匹配词典已有实体 | 引入模糊匹配、别名、轻量 NER |
| 意图识别泛化弱 | 依赖规则或传统分类器 | 使用 Embedding 语义相似度 |
| 回答模板生硬 | 固定模板缺乏解释性 | 使用 Graph-RAG 生成自然回答 |
| 扩展成本较高 | 新数据集需要改动多处脚本 | 标准化 ETL、Schema 和导入流程 |
| 资源占用偏高 | 对 8GB RAM 机器不友好 | 控制模型大小，采用懒加载和可选 LLM |

---

# 2. 设计目标

## 2.1 核心目标

BenCao-Graph 的目标是构建一个：

> **低内存、快启动、易扩展、可解释的轻量级 Graph-RAG 医疗知识问答系统。** 
---

## 2.2 非功能约束

本项目需要重点满足以下环境要求：

| 约束 | 目标 |
| --- | --- |
| 低内存占用 | 核心系统在 8GB RAM 机器上流畅运行 |
| 极速启动 | 数据库与核心模型加载时间控制在秒级 |
| 高可扩展性 | 支持后续接入更大规模医疗数据集 |
| 本地优先 | 不强依赖远程数据库服务 |
| 可降级运行 | 即使未启用本地 LLM，也能基于图谱返回结构化答案 |

---

## 2.3 关键设计原则

为满足 8GB RAM 和秒级启动要求，本项目采用以下原则：

1. **嵌入式优先**    - 使用 Kùzu 文件型嵌入式图数据库。
   - 避免 Neo4j、Elasticsearch 等重型常驻服务作为默认依赖。

2. **轻模型优先**    - 默认使用 `BAAI/bge-small-zh-v1.5` 或同级别小模型。
   - 优先支持 ONNX / INT8 量化。
   - HanLP、LLM 等较重组件作为可选增强，不作为启动必需项。

3. **预计算优先**    - 实体词典、别名表、意图模板向量提前构建。
   - 启动时只加载必要索引。
   - 向量模型支持懒加载。

4. **Graph First，LLM Optional**    - 图谱检索是核心。
   - LLM 用于润色和解释，不作为系统正确性的唯一来源。
   - 未启用 LLM 时，系统仍可使用证据模板回答。

5. **证据约束生成**    - LLM 必须基于图谱证据回答。
   - 证据不足时明确说明，不编造医疗建议。

---

# 3. 功能需求 PRD

## 3.1 核心功能

### 3.1.1 数据导入与图谱构建

系统应支持从原始 `QASystemOnMedicalKG` 数据中构建 Kùzu 图数据库。

功能要求：

- 支持读取原始医疗 JSON 数据。
- 支持清洗疾病、症状、药物、检查、食物、科室等实体。
- 支持生成节点表和关系表。
- 支持使用 Kùzu `COPY FROM` 批量导入。
- 支持重复构建和增量扩展。
- 支持导入统计报告。

---

### 3.1.2 实体识别与实体链接

系统应从用户问题中识别医疗实体。

功能要求：

- 支持疾病、症状、药品、检查、食物、科室等实体识别。
- 支持实体别名识别。
- 支持错别字和近似表达识别。
- 支持模糊匹配。
- 支持实体置信度评分。
- 支持多候选实体返回。
- 支持必要时追问澄清。

示例：

```json
{
  "question": "感冒头痛吃啥药",
  "entities": [
    {
      "name": "感冒",
      "type": "Disease",
      "confidence": 0.96
    },
    {
      "name": "头痛",
      "type": "Symptom",
      "confidence": 0.91
    }
  ]
}
```

---

### 3.1.3 意图识别

系统应判断用户问题的咨询意图。

保留原项目常见问题类型，并升级为语义意图识别。

主要意图包括：

| 意图 ID | 含义 | 示例 |
| --- | --- | --- |
| `disease_desc` | 疾病简介 | 什么是感冒 |
| `disease_cause` | 疾病病因 | 感冒是什么原因引起的 |
| `disease_prevent` | 预防方式 | 怎么预防感冒 |
| `disease_symptom` | 疾病症状 | 感冒有什么症状 |
| `symptom_disease` | 症状可能疾病 | 头痛可能是什么病 |
| `disease_acompany` | 并发症 | 感冒会引起什么并发症 |
| `disease_drug` | 疾病用药 | 感冒吃什么药 |
| `drug_disease` | 药品适应疾病 | 布洛芬能治什么 |
| `disease_check` | 疾病检查 | 感冒需要做什么检查 |
| `check_disease` | 检查相关疾病 | 血常规能检查什么 |
| `disease_department` | 推荐科室 | 感冒挂什么科 |
| `disease_cureway` | 治疗方式 | 感冒怎么治疗 |
| `disease_lasttime` | 治疗周期 | 感冒多久能好 |
| `disease_cureprob` | 治愈概率 | 感冒能治好吗 |
| `disease_easyget` | 易感人群 | 哪些人容易感冒 |
| `disease_do_food` | 推荐饮食 | 感冒适合吃什么 |
| `disease_not_food` | 忌口饮食 | 感冒不能吃什么 |
| `food_do_disease` | 食物适宜疾病 | 小米粥适合什么病 |
| `food_not_disease` | 食物禁忌疾病 | 辣椒不适合什么病 |

---

### 3.1.4 图谱检索

系统应根据实体和意图生成 Kùzu Cypher 查询。

功能要求：

- 支持单实体查询。
- 支持多实体查询。
- 支持 1 跳和 2 跳关系检索。
- 支持查询结果去重、排序、截断。
- 支持返回结构化证据。

示例证据：

```json
{
  "source": "graph",
  "triples": [
    ["感冒", "HAS_SYMPTOM", "头痛"],
    ["感冒", "RECOMMEND_DRUG", "感冒灵颗粒"]
  ]
}
```

---

### 3.1.5 Graph-RAG 答案生成

系统应将图谱检索结果作为证据，生成自然语言答案。

生成模式分为两级：

| 模式 | 说明 | 资源占用 |
| --- | --- | --- |
| `template` | 基于证据模板直接回答 | 极低，默认可用 |
| `llm` | 使用 LLM 基于证据润色生成 | 较高，可选启用 |

默认策略：

- 默认启用 `template` 模式。
- 如果配置了 Ollama、llama.cpp、OpenAI-compatible API 或其他 LLM 服务，则启用 `llm` 模式。
- LLM 不建议作为主进程内强制加载组件。

---

### 3.1.6 API 服务

系统应提供标准 HTTP API。

功能要求：

- 基于 FastAPI 实现。
- 支持问答接口。
- 支持流式回答接口。
- 支持实体查询接口。
- 支持图谱邻居查询接口。
- 支持健康检查接口。
- 支持配置化启用或关闭 LLM。

---

# 4. 技术选型

## 4.1 总体技术栈

| 模块 | 默认选型 | 说明 |
| --- | --- | --- |
| 数据处理 | Polars | 高性能 ETL，替代大量 Python 循环 |
| 数据校验 | Pydantic | 校验原始 JSON 结构 |
| 图数据库 | Kùzu | 嵌入式图数据库，替代 Neo4j |
| 实体匹配 | RapidFuzz | 模糊匹配、错别字容错 |
| 中文分词 | jieba / pkuseg 可选 | 轻量分词辅助 |
| NER | HanLP 可选 | 默认不强制加载，避免启动慢和占用高 |
| 意图识别 | BGE-small + Cosine Similarity | 轻量语义识别 |
| 向量推理 | sentence-transformers / ONNX Runtime | 优先支持轻量化和懒加载 |
| LLM | Ollama / llama.cpp / OpenAI-compatible API | 可选增强，不作为核心必需 |
| API | FastAPI | Web 服务 |
| 日志 | Loguru / 标准 logging | 运行日志 |
| 测试 | pytest | 单元测试和集成测试 |

---

## 4.2 为什么选择 Kùzu

相比 Neo4j，Kùzu 更适合本项目默认部署环境：

| 对比项 | Neo4j | Kùzu |
| --- | --- | --- |
| 部署方式 | 独立服务 | 嵌入式库 |
| 运行依赖 | JVM | Python 包 + 本地文件 |
| 内存占用 | 相对较高 | 相对较低 |
| 启动速度 | 依赖服务启动 | 应用内连接数据库文件 |
| 适合场景 | 大型图数据库服务 | 轻量本地 Graph 应用 |
| 本项目默认适配度 | 中 | 高 |

---

# 5. 总体架构设计 TDD

## 5.1 架构总览

```mermaid
flowchart TD
    A[原始 medical.json] --> B[Polars ETL]
    B --> C[节点 CSV / 关系 CSV]
    C --> D[Kùzu Graph DB]

    E[用户问题] --> F[问题预处理]
    F --> G[实体识别与实体链接]
    F --> H[意图识别]

    G --> I[Cypher 查询生成]
    H --> I
    I --> D

    D --> J[图谱证据]
    J --> K[证据融合与排序]
    K --> L{是否启用 LLM}

    L -->|否| M[模板化证据回答]
    L -->|是| N[Graph-RAG Prompt]
    N --> O[LLM 生成回答]

    M --> P[安全检查与免责声明]
    O --> P
    P --> Q[API 返回]
```

---

## 5.2 分层架构

| 层级 | 模块 | 说明 |
| --- | --- | --- |
| 数据层 | ETL、Schema、Kùzu | 负责数据清洗、图谱构建和存储 |
| 语义层 | 实体识别、实体链接、意图识别 | 负责理解用户问题 |
| 检索层 | Query Planner、Kùzu Retriever | 负责将意图转换为图查询 |
| 生成层 | Template Answer、LLM RAG | 负责基于证据生成答案 |
| 服务层 | FastAPI、SSE | 对外提供 API |
| 运维层 | 配置、日志、测试、Docker | 保证可部署和可维护 |

---

# 6. 与 QASystemOnMedicalKG 的继承和改造关系

## 6.1 保留内容

本项目保留原项目的核心资产：

| 原项目内容 | 是否保留 | 说明 |
| --- | --- | --- |
| 医疗 JSON 数据结构 | 保留 | 继续作为初始数据来源 |
| 疾病、症状、药品等实体类型 | 保留 | 扩展为 Kùzu Schema |
| 疾病-症状、疾病-药品等关系 | 保留 | 转换为 Kùzu 关系表 |
| 原始问题类型体系 | 基本保留 | 升级为语义意图体系 |
| Cypher 查询思想 | 保留 | 查询语法适配 Kùzu |
| 问答主流程 | 保留 | 重构为模块化 Pipeline |

---

## 6.2 替换内容

| 原项目模块 | 原实现 | 新实现 |
| --- | --- | --- |
| 图数据库 | Neo4j | Kùzu |
| 图谱构建 | `py2neo` 写入 | CSV + Kùzu `COPY FROM` |
| 实体识别 | AC 自动机 | RapidFuzz + 别名表 + 可选 NER |
| 意图分类 | 规则 / 朴素贝叶斯 | Embedding 相似度 + 规则兜底 |
| 查询执行 | Neo4j Driver | Kùzu Python API |
| 答案生成 | 固定模板 | 模板回答 + 可选 LLM RAG |
| 服务入口 | CLI | CLI + FastAPI |

---

## 6.3 原模块重构映射

| 原文件 | 新模块 | 说明 |
| --- | --- | --- |
| `build_medicalgraph.py` | `scripts/build_graph.py`、`app/db/schema.py` | 数据清洗、Schema 建立、Kùzu 导入 |
| `question_classifier.py` | `app/nlu/entity_extractor.py`、`app/nlu/intent_classifier.py` | 实体识别和意图识别拆分 |
| `question_parser.py` | `app/retrieval/query_planner.py` | 意图到 Cypher 的映射 |
| `answer_search.py` | `app/retrieval/graph_retriever.py` | Kùzu 查询和证据组织 |
| `chatbot_graph.py` | `app/main.py`、`app/pipeline/qa_pipeline.py` | API 和问答主流程 |

---

# 7. 数据模型设计

## 7.1 节点类型

本项目优先兼容原始 QASystemOnMedicalKG 数据结构。

| 节点 | 含义 | 示例 |
| --- | --- | --- |
| `Disease` | 疾病 | 感冒、肺炎、糖尿病 |
| `Symptom` | 症状 | 头痛、咳嗽、发热 |
| `Drug` | 药品 | 布洛芬、感冒灵颗粒 |
| `Food` | 食物 | 小米粥、辣椒 |
| `Check` | 检查项目 | 血常规、胸片 |
| `Department` | 科室 | 呼吸内科、消化内科 |
| `Producer` | 药品生产商 | 某某制药厂 |

后续可扩展：

| 节点 | 含义 |
| --- | --- |
| `Herb` | 中药材 |
| `Formula` | 方剂 |
| `Crowd` | 特殊人群 |
| `Contraindication` | 禁忌事项 |
| `DocumentChunk` | 文本知识片段 |

---

## 7.2 关系类型

兼容原项目主要关系：

| 关系 | 含义 | 示例 |
| --- | --- | --- |
| `HAS_SYMPTOM` | 疾病具有症状 | 感冒 -> 头痛 |
| `ACOMPANY_WITH` | 疾病并发疾病 | 感冒 -> 支气管炎 |
| `COMMON_DRUG` | 常用药品 | 感冒 -> 感冒灵颗粒 |
| `RECOMMEND_DRUG` | 推荐药品 | 感冒 -> 板蓝根颗粒 |
| `DO_EAT` | 推荐食物 | 感冒 -> 小米粥 |
| `NO_EAT` | 忌食食物 | 感冒 -> 辣椒 |
| `RECOMMEND_EAT` | 推荐食谱 | 感冒 -> 姜汤 |
| `NEED_CHECK` | 需要检查 | 肺炎 -> 胸片 |
| `BELONGS_TO` | 所属科室 | 感冒 -> 呼吸内科 |
| `DRUG_PRODUCED_BY` | 药品生产商 | 布洛芬 -> 某制药厂 |

---

## 7.3 Disease 节点属性

原项目中疾病通常包含较多属性，建议保留。

| 字段 | 含义 |
| --- | --- |
| `id` | 稳定 ID |
| `name` | 疾病名称 |
| `desc` | 疾病简介 |
| `prevent` | 预防方式 |
| `cause` | 病因 |
| `easy_get` | 易感人群 |
| `cure_department` | 治疗科室文本 |
| `cure_way` | 治疗方式 |
| `cure_lasttime` | 治疗周期 |
| `cured_prob` | 治愈概率 |
| `aliases` | 别名，JSON 字符串或分隔字符串 |

---

## 7.4 Kùzu Schema 示例

```cypher
CREATE NODE TABLE Disease(
    id STRING,
    name STRING,
    desc STRING,
    prevent STRING,
    cause STRING,
    easy_get STRING,
    cure_department STRING,
    cure_way STRING,
    cure_lasttime STRING,
    cured_prob STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Symptom(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Drug(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Food(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Check(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Department(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE NODE TABLE Producer(
    id STRING,
    name STRING,
    aliases STRING,
    PRIMARY KEY (id)
);

CREATE REL TABLE HAS_SYMPTOM(FROM Disease TO Symptom);
CREATE REL TABLE ACOMPANY_WITH(FROM Disease TO Disease);
CREATE REL TABLE COMMON_DRUG(FROM Disease TO Drug);
CREATE REL TABLE RECOMMEND_DRUG(FROM Disease TO Drug);
CREATE REL TABLE DO_EAT(FROM Disease TO Food);
CREATE REL TABLE NO_EAT(FROM Disease TO Food);
CREATE REL TABLE RECOMMEND_EAT(FROM Disease TO Food);
CREATE REL TABLE NEED_CHECK(FROM Disease TO Check);
CREATE REL TABLE BELONGS_TO(FROM Disease TO Department);
CREATE REL TABLE DRUG_PRODUCED_BY(FROM Drug TO Producer);
```

---

# 8. 数据导入设计

## 8.1 导入流程

```mermaid
flowchart TD
    A[medical.json] --> B[Pydantic 数据校验]
    B --> C[Polars 清洗与标准化]
    C --> D[生成实体 ID]
    D --> E[节点去重]
    E --> F[关系去重]
    F --> G[导出 CSV]
    G --> H[创建 Kùzu Schema]
    H --> I[COPY FROM 批量导入]
    I --> J[生成实体词典]
    J --> K[生成意图模板向量]
```

---

## 8.2 数据清洗要求

| 项目 | 处理方式 |
| --- | --- |
| 空字段 | 转为空字符串或空数组 |
| 重复实体 | 基于标准化名称去重 |
| 实体 ID | 使用类型前缀 + hash 或自增 ID |
| 关系重复 | 使用 `from_id + relation + to_id` 去重 |
| 别名 | 建立独立 alias 映射表 |
| 脏字符 | 去除多余空格、换行、特殊符号 |
| 多值字段 | 统一展开为多行关系表 |

---

## 8.3 导入产物

```text
data/processed/
├── nodes_disease.csv
├── nodes_symptom.csv
├── nodes_drug.csv
├── nodes_food.csv
├── nodes_check.csv
├── nodes_department.csv
├── nodes_producer.csv
├── rel_has_symptom.csv
├── rel_acompany_with.csv
├── rel_common_drug.csv
├── rel_recommend_drug.csv
├── rel_do_eat.csv
├── rel_no_eat.csv
├── rel_recommend_eat.csv
├── rel_need_check.csv
├── rel_belongs_to.csv
├── rel_drug_produced_by.csv
├── entity_aliases.jsonl
└── import_report.json
```

---

# 9. NLU 设计

## 9.1 总体流程

```mermaid
flowchart TD
    A[用户问题] --> B[文本标准化]
    B --> C[精确匹配]
    B --> D[别名匹配]
    B --> E[RapidFuzz 模糊匹配]
    B --> F[可选 NER]
    C --> G[候选实体合并]
    D --> G
    E --> G
    F --> G
    G --> H[实体排序与消歧]
    H --> I[意图识别]
    I --> J[结构化语义结果]
```

---

## 9.2 实体识别策略

为满足低内存和秒级启动，实体识别默认采用：

1. **实体词典精确匹配** 2. **别名匹配** 3. **RapidFuzz 模糊匹配** 4. **规则补充** 5. **可选 HanLP NER 增强** 
默认不强制加载 HanLP，原因是：

- HanLP 模型相对较重。
- 首次加载可能影响秒级启动。
- 对原项目知识图谱问答而言，实体词典和模糊匹配已能覆盖大部分场景。

---

## 9.3 实体候选评分

实体候选综合评分：

$$
score = w_1 \cdot lexical + w_2 \cdot fuzzy + w_3 \cdot type + w_4 \cdot popularity
$$

其中：

| 因子 | 含义 |
| --- | --- |
| `lexical` | 是否精确命中 |
| `fuzzy` | RapidFuzz 相似度 |
| `type` | 实体类型是否符合当前意图 |
| `popularity` | 实体在图谱中的连接度或常见程度 |

---

## 9.4 意图识别策略

意图识别采用“规则兜底 + Embedding 语义匹配”的轻量方案。

### 9.4.1 意图模板库

每个意图维护若干问法模板。

示例：

```json
{
  "disease_symptom": [
    "{disease}有什么症状",
    "{disease}会有哪些表现",
    "{disease}的症状是什么"
  ],
  "disease_drug": [
    "{disease}吃什么药",
    "{disease}用什么药治疗",
    "{disease}推荐什么药"
  ],
  "disease_cause": [
    "{disease}是什么原因引起的",
    "{disease}病因是什么",
    "为什么会得{disease}"
  ]
}
```

---

### 9.4.2 向量匹配

流程：

1. 预先将所有意图模板编码为向量。
2. 用户问题进入后编码为向量。
3. 计算用户问题向量与模板向量的余弦相似度。
4. 取最高分对应的意图。
5. 若分数低于阈值，则进入规则兜底或返回未知意图。

余弦相似度：

$$
cosine(u, v) = \frac{u \cdot v}{\|u\| \|v\|}
$$

---

## 9.5 NLU 输出结构

```json
{
  "question": "感冒吃什么药",
  "entities": [
    {
      "name": "感冒",
      "type": "Disease",
      "id": "disease_000001",
      "confidence": 0.97
    }
  ],
  "intent": {
    "name": "disease_drug",
    "confidence": 0.91
  },
  "slots": {
    "disease": "感冒"
  }
}
```

---

# 10. 图谱检索设计

## 10.1 Query Planner

Query Planner 负责将 NLU 输出转换为 Kùzu Cypher 查询。

输入：

```json
{
  "entities": [
    {
      "name": "感冒",
      "type": "Disease"
    }
  ],
  "intent": {
    "name": "disease_drug"
  }
}
```

输出：

```json
{
  "cypher": "MATCH (d:Disease)-[:COMMON_DRUG]->(drug:Drug) WHERE d.name = $name RETURN d.name, drug.name LIMIT 20",
  "params": {
    "name": "感冒"
  }
}
```

---

## 10.2 常见意图查询模板

### 疾病症状

```cypher
MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom)
WHERE d.name = $disease
RETURN d.name, s.name
LIMIT 50;
```

### 症状可能疾病

```cypher
MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom)
WHERE s.name = $symptom
RETURN s.name, d.name
LIMIT 50;
```

### 疾病常用药

```cypher
MATCH (d:Disease)-[:COMMON_DRUG]->(drug:Drug)
WHERE d.name = $disease
RETURN d.name, drug.name
LIMIT 50;
```

### 疾病推荐药

```cypher
MATCH (d:Disease)-[:RECOMMEND_DRUG]->(drug:Drug)
WHERE d.name = $disease
RETURN d.name, drug.name
LIMIT 50;
```

### 疾病检查

```cypher
MATCH (d:Disease)-[:NEED_CHECK]->(c:Check)
WHERE d.name = $disease
RETURN d.name, c.name
LIMIT 50;
```

### 疾病科室

```cypher
MATCH (d:Disease)-[:BELONGS_TO]->(dept:Department)
WHERE d.name = $disease
RETURN d.name, dept.name
LIMIT 20;
```

### 疾病推荐饮食

```cypher
MATCH (d:Disease)-[:DO_EAT]->(f:Food)
WHERE d.name = $disease
RETURN d.name, f.name
LIMIT 50;
```

### 疾病忌口

```cypher
MATCH (d:Disease)-[:NO_EAT]->(f:Food)
WHERE d.name = $disease
RETURN d.name, f.name
LIMIT 50;
```

---

## 10.3 证据结构

查询结果统一转为证据对象。

```json
{
  "intent": "disease_drug",
  "entity": "感冒",
  "evidence": [
    {
      "type": "triple",
      "subject": "感冒",
      "predicate": "COMMON_DRUG",
      "object": "感冒灵颗粒"
    },
    {
      "type": "triple",
      "subject": "感冒",
      "predicate": "RECOMMEND_DRUG",
      "object": "板蓝根颗粒"
    }
  ]
}
```

---

# 11. Graph-RAG 设计

## 11.1 生成策略

BenCao-Graph 采用双模式生成：

```mermaid
flowchart TD
    A[图谱证据] --> B{LLM 是否可用}
    B -->|否| C[模板化回答]
    B -->|是| D[Prompt 构造]
    D --> E[LLM 基于证据生成]
    C --> F[安全后处理]
    E --> F
```

---

## 11.2 默认模板回答

在低资源环境下，默认使用模板回答，保证系统不依赖大模型也能运行。

示例：

```text
关于“感冒”的常用药物，知识图谱中查询到以下信息：

常用药物：
- 感冒灵颗粒
- 板蓝根颗粒
- 对乙酰氨基酚

请注意，具体用药需要结合年龄、过敏史、基础疾病和医生建议。以上内容仅供健康科普参考，不能替代专业医疗建议。
```

---

## 11.3 LLM 增强回答

启用 LLM 后，将图谱证据注入 Prompt，由模型润色回答。

### 推荐 Prompt

```text
你是 BenCao-Graph，一个医疗知识科普助手。

请严格基于下方“知识库证据”回答用户问题，不要编造证据之外的医学结论。
如果知识库证据不足，请明确说明“当前知识库中没有足够信息”。

安全要求：
1. 你不能替代医生诊断。
2. 不要给出具体处方剂量。
3. 不要鼓励用户自行用药。
4. 涉及孕妇、儿童、老人、慢病患者、过敏、严重症状时，必须提醒咨询医生。
5. 涉及胸痛、呼吸困难、意识障碍、持续高热、剧烈疼痛等危险症状时，应建议及时就医。
6. 回答末尾必须加入：以上内容仅供健康科普参考，不能替代专业医疗建议。

用户问题：
{question}

识别结果：
{nlu_result}

知识库证据：
{evidence}

请用中文回答，要求结构清晰、简洁准确、语气友好。
```

---

## 11.4 LLM 部署建议

考虑 8GB RAM 环境，不建议默认在主服务进程内加载 7B/8B 模型。

推荐策略：

| 方案 | 建议 |
| --- | --- |
| 默认模式 | 不启用 LLM，仅使用模板回答 |
| 轻量本地 LLM | 使用 1.5B / 3B 量化模型 |
| 7B/8B 模型 | 使用 Ollama 或 llama.cpp 独立进程 |
| 云端模型 | 使用 OpenAI-compatible API |
| 服务架构 | FastAPI 主服务与 LLM 推理服务解耦 |

---

# 12. 低内存与极速启动设计

## 12.1 内存预算

目标是在 8GB RAM 机器上流畅运行。

| 组件 | 默认策略 | 预估内存 |
| --- | --- | --- |
| FastAPI 主进程 | 常驻 | 100-200 MB |
| Kùzu 连接 | 常驻 | 100-500 MB，视数据规模而定 |
| 实体词典 | 常驻 | 20-200 MB |
| RapidFuzz | 常驻 | 很低 |
| BGE-small | 懒加载或常驻 | 100-300 MB |
| HanLP | 可选，不默认加载 | 可能较高 |
| 本地 LLM | 不默认加载 | 1GB-6GB+ |
| 总体默认 | 不启用重模型 | 通常低于 2GB |

---

## 12.2 启动优化策略

为实现秒级启动：

1. **启动时只加载必要组件**    - 配置
   - 日志
   - Kùzu 数据库连接
   - 实体别名索引
   - 意图模板元数据

2. **Embedding 模型懒加载**    - 首次需要语义意图识别时再加载。
   - 可配置启动预热。

3. **LLM 不随主服务启动**    - 通过 HTTP 调用外部 LLM 服务。
   - 或仅在配置启用时连接。

4. **预构建索引**    - 实体词典提前生成。
   - 意图模板向量提前生成。
   - 避免启动时重新计算。

5. **数据导入与服务运行分离**    - 构建图谱是离线任务。
   - API 服务只读取已构建数据库。

---

## 12.3 启动流程

```mermaid
sequenceDiagram
    participant App as FastAPI App
    participant Config as Config
    participant Kuzu as Kùzu DB
    participant Dict as Entity Index
    participant Model as Embedding Model

    App->>Config: 加载配置
    App->>Kuzu: 连接本地数据库文件
    App->>Dict: 加载实体词典和别名索引
    App->>App: 注册路由
    App->>App: 服务就绪
    Note over Model: Embedding 模型默认懒加载
```

---

# 13. API 设计

## 13.1 问答接口

```http
POST /api/v1/chat
```

请求：

```json
{
  "question": "感冒吃什么药",
  "mode": "auto",
  "top_k": 10,
  "return_evidence": true
}
```

参数说明：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `question` | string | 用户问题 |
| `mode` | string | `template`、`llm`、`auto` |
| `top_k` | int | 返回证据数量 |
| `return_evidence` | bool | 是否返回证据 |

响应：

```json
{
  "answer": "关于“感冒”的用药信息，知识图谱中查询到常用药物包括：感冒灵颗粒、板蓝根颗粒等。具体用药需要结合年龄、症状、过敏史和基础疾病情况，建议咨询医生或药师。以上内容仅供健康科普参考，不能替代专业医疗建议。",
  "nlu": {
    "entities": [
      {
        "name": "感冒",
        "type": "Disease",
        "confidence": 0.97
      }
    ],
    "intent": {
      "name": "disease_drug",
      "confidence": 0.91
    }
  },
  "evidence": [
    {
      "subject": "感冒",
      "predicate": "COMMON_DRUG",
      "object": "感冒灵颗粒"
    },
    {
      "subject": "感冒",
      "predicate": "RECOMMEND_DRUG",
      "object": "板蓝根颗粒"
    }
  ],
  "mode": "template",
  "disclaimer": "以上内容仅供健康科普参考，不能替代专业医疗建议。"
}
```

---

## 13.2 流式问答接口

```http
POST /api/v1/chat/stream
```

说明：

- 使用 Server-Sent Events，即 SSE。
- 主要用于 LLM 模式。
- 如果是模板模式，可直接返回完整答案。

---

## 13.3 实体搜索接口

```http
GET /api/v1/entities/search?q=感冒
```

响应：

```json
{
  "query": "感冒",
  "results": [
    {
      "name": "感冒",
      "type": "Disease",
      "confidence": 1.0
    }
  ]
}
```

---

## 13.4 实体邻居接口

```http
GET /api/v1/entities/{entity_name}/neighbors
```

示例：

```http
GET /api/v1/entities/感冒/neighbors
```

响应：

```json
{
  "entity": "感冒",
  "neighbors": [
    {
      "relation": "HAS_SYMPTOM",
      "target": "头痛",
      "target_type": "Symptom"
    },
    {
      "relation": "COMMON_DRUG",
      "target": "感冒灵颗粒",
      "target_type": "Drug"
    }
  ]
}
```

---

## 13.5 健康检查接口

```http
GET /health
```

响应：

```json
{
  "status": "ok",
  "kuzu": "connected",
  "entity_index": "loaded",
  "embedding_model": "lazy",
  "llm": "disabled"
}
```

---

# 14. 服务并发设计

## 14.1 并发原则

FastAPI 的异步能力适合处理网络请求和流式响应，但不能自动解决 LLM 推理的 CPU/GPU 阻塞问题。

因此本项目采用：

- 主服务负责 NLU、图谱检索和 API。
- LLM 推理尽量交给独立服务。
- 对 LLM 请求设置并发限制。
- 支持超时和降级到模板回答。

---

## 14.2 降级策略

| 场景 | 降级方式 |
| --- | --- |
| LLM 不可用 | 使用模板回答 |
| Embedding 模型未加载失败 | 使用规则意图识别 |
| 实体识别置信度低 | 返回候选实体或追问 |
| 图谱无结果 | 明确说明知识库暂无足够信息 |
| 查询超时 | 返回友好错误并记录日志 |

---

# 15. 配置设计

## 15.1 `.env.example`

```env
APP_NAME=BenCao-Graph
APP_ENV=dev
APP_HOST=0.0.0.0
APP_PORT=18010

KUZU_DB_PATH=./data/kuzu_db

ENTITY_INDEX_PATH=./data/processed/entity_aliases.jsonl
INTENT_TEMPLATE_PATH=./data/intent/intent_templates.json
INTENT_EMBEDDING_PATH=./data/intent/intent_embeddings.npy

ENABLE_EMBEDDING=true
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
EMBEDDING_LAZY_LOAD=true
EMBEDDING_BACKEND=sentence-transformers

ENABLE_HANLP=false

ENABLE_LLM=false
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=qwen2.5:3b

DEFAULT_ANSWER_MODE=auto
MAX_EVIDENCE_ITEMS=20
REQUEST_TIMEOUT_SECONDS=30
LLM_TIMEOUT_SECONDS=60

LOG_LEVEL=INFO
```

---

# 16. 项目目录结构

```text
bencao-graph/
├── README.md
├── pyproject.toml
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── data/
│  