太棒了！感谢你提供如此精确的技术更新。既然 **Kùzu** 在 2026 年已经非常成熟地集成了 **HNSW 向量索引**、**可变索引**以及**过滤搜索**，我们的架构可以从“双引擎”进化为更优雅、更极致的 **“单引擎全栈图 RAG”**。

这意味着我们不再需要额外的 Qdrant 或 Chroma，整个医疗知识库（结构化图谱 + 非结构化文档向量）都将存储在同一个 Kùzu 数据库文件夹中。

以下是基于 Kùzu 原生向量特性的**升级版需求与架构设计**：

---

## 1. 升级版需求文档 (PRD) - 增加文档支持

### 1.1 新增功能需求

* **非结构化知识融合**：支持将 PDF、docx、Markdown 医疗指南自动切片并向量化，存入 Kùzu 节点属性。
* **混合检索 (Hybrid Search)**：支持在一个查询中同时完成“语义相似度搜索（向量）”和“关系路径追踪（图）”。
* **实体与文档关联**：自动识别文档中的疾病/药物实体，并在图中建立 `(DocumentChunk)-[:MENTIONS]->(Disease)` 的链接。
* **增量索引更新**：利用 Kùzu 的 Mutable Indices（可变索引）特性，支持随时添加新病例或新论文，无需重新构建全量索引。

---

## 2. 升级版架构设计 (TDD) - 单引擎驱动

### 2.1 极简技术栈

* **全能存储层**：**Kùzu DB** (负责 Graph + Vector + FTS)。
* **文档解析**：`Unstructured` (提取文本、表格) + `FastAPI` (文件上传)。
* **语义层**：`BGE-M3` (生成高维向量，存入 Kùzu 的 `FLOAT[]` 属性并建立 HNSW 索引)。

### 2.2 数据模型设计

我们将文档和传统图谱融合在同一个模式下：

* **节点 (Node Tables)**：
* `Disease`, `Drug`, `Symptom` (原有结构化实体)。
* `DocChunk` (新增)：属性包含 `content` (TEXT), `embedding` (VECTOR), `source_file` (STRING)。


* **关系 (Rel Tables)**：
* `MENTIONS`：从 `DocChunk` 指向 `Disease/Drug`。
* `REFERENCES`：文档块之间的逻辑先后顺序。



---

### 2.3 核心代码逻辑模拟 (Kùzu Cypher 2026)

在 Kùzu 中，你可以通过一个查询直接实现“找到与用户问题最相关的文档块，并同时拉取该文档提到的疾病属性”：

```cypher
// 1. 向量搜索最相关的文档片段
// 2. 通过关系拉取关联的疾病治疗方案
MATCH (c:DocChunk)-[:MENTIONS]->(d:Disease)
WHERE k_nearest_neighbor(c.embedding, $query_vector, 5) // 向量检索
  AND d.name CONTAINS $filter_keyword              // 属性过滤
RETURN c.content, d.treatment, d.prevent

```

---

## 3. 混合 RAG 工作流设计

1. **Ingestion 阶段**：
* 读取 `临床指南.pdf`。
* 利用 `Unstructured` 切片 $\rightarrow$ 产生 `DocChunk` 节点。
* 识别片段中的实体（如“高血压”） $\rightarrow$ 建立 `(DocChunk)-[:MENTIONS]->(Disease {name: "高血压"})`。
* 将片段向量化 $\rightarrow$ 存入 `DocChunk.embedding` 属性，Kùzu 自动更新 HNSW 索引。


2. **Query 阶段**：
* 用户问：“高血压患者能吃感冒灵吗？文档里怎么说的？”
* **向量检索**：在 `DocChunk` 中搜索关于“高血压+感冒灵”的描述。
* **图谱补全**：发现该片段提到了“感冒灵”，自动关联图中“感冒灵”的成分和禁忌。
* **LLM 整合**：将“图谱事实”与“文档细节”一起喂给 LLM。


---
# 追加更多关键设计信息

本方案强化了**单机自动化能力**、**文档处理流水线（Ingestion Pipeline）**以及**元数据持久化**。

---

## 1. 核心架构设计 (Expanded Architecture)

### 1.1 系统组件视图

系统主要由三部分组成：

1. **监视器 (Scanner)**：负责监控本地指定文件夹，发现新文件。
2. **流水线 (Ingestion Pipeline)**：负责从原始文档到“向量+图谱”的转换。
3. **双引擎存储 (Unified Storage)**：Kùzu（存储图关系与向量）+ SQLite（存储文件元数据与处理状态）。

---

## 2. 关键设计一：文档处理流水线 (Ingestion Pipeline)

这是系统的“消化系统”，将非结构化文档转化为结构化知识。

### 2.1 流水线详细阶段

1. **加载与解析 (Load & Parse)**：
* 使用 `Unstructured` 库识别文件类型（PDF/Docx/MD）。
* **深度解析**：提取标题、段落、表格。医疗文档中的表格通常包含核心指标，需单独转为 Markdown 表格存储。

2. **语义切片 (Semantic Chunking)**：
* 放弃固定字符切片，采用**基于语义的递归切片**。
* 每个 Chunk 附带上下文（如：当前章节名、文档名），防止检索时丢失背景。

3. **医学实体抽取 (NER & Linking)**：
* 使用 `HanLP` 或微型 NER 模型。
* **关键动作**：若 Chunk A 提到“布洛芬”，系统会自动在 Kùzu 中查找 `Drug {name: '布洛芬'}`。若存在，则建立 `(ChunkA)-[:MENTIONS]->(Drug)` 关系。

4. **向量化 (Embedding)**：
* 调用 `BGE-M3` 模型生成 1024 维向量。

5. **持久化推送 (Push)**：
* 将向量和内容写入 Kùzu 的 `DocChunk` 表。
* 将文件指纹写入 SQLite。

---

## 3. 关键设计二：单机路径监视与自动化

为了实现“文件丢进去，知识自动出”，系统引入了后台守护进程。

### 3.1 自动扫描机制

* **技术选型**：Python `watchdog` 库。
* **逻辑**：
* **冷启动**：程序启动时，全量扫描目录，对比 SQLite 中的 `file_hash`。
* **热监听**：程序运行期间，实时监听 `on_created` 和 `on_modified` 事件。
* **去重过滤**：通过 SHA-256 校验确保相同内容不重复处理，即使文件名被修改。

### 3.2 SQLite 元数据表设计

SQLite 在此处充当“中央调度员”，记录所有文档的生命周期：

| 字段名 (Field) | 类型 | 说明 |
| --- | --- | --- |
| `id` | INTEGER | 主键 |
| `file_path` | TEXT | 文档的绝对路径 |
| `file_hash` | TEXT | 文件内容的 SHA-256 (判断文件是否变更) |
| `status` | TEXT | 处理状态 (Pending / Processing / Completed / Failed) |
| `chunk_count` | INTEGER | 该文件产生的切片数量 |
| `last_updated` | DATETIME | 最后一次处理的时间 |

---

## 4. 关键设计三：Graph-RAG 检索逻辑优化

在 Kùzu 的 HNSW 索引支持下，检索逻辑从简单的“向量相似”升级为“关联路径检索”。

### 4.1 混合检索策略 (Hybrid Strategy)

1. **意图判断**：LLM 先判断问题是“常识性（查图谱）”还是“细节性（查文档）”。
2. **Cypher 联合查询**：
* 通过向量找到最相关的 `DocChunk`。
* **二度搜索**：从该 `DocChunk` 出发，通过 `MENTIONS` 关系拉取关联的医疗实体属性。
* **路径召回**：如果用户问的是禁忌，不仅返回文档原文，还返回图谱中定义的 `Forbidden_With` 关系。

---

## 5. 升级版架构文档 (全量汇总)

| 模块 | 实现方案 | 备注 |
| --- | --- | --- |
| **项目名称** | **MedSwift-Omni** | 支持图、向量、文档的全能医疗 AI |
| **存储层** | **Kùzu DB** (Graph + Vector) | 2026年版，内置 HNSW 向量扩展 |
| **持久记录层** | **SQLite** | 记录文件 Hash、路径与处理历史 |
| **监控层** | **Watchdog (Python)** | 自动扫描本地特定路径下的文档 |
| **解析流水线** | **Unstructured + HanLP** | 负责 PDF 解析与医疗实体链接 |
| **分类/向量** | **BGE-M3** | 统一处理意图分类与文档向量化 |
| **生成层** | **Ollama / Local LLM** | 基于检索内容的 RAG 答案润色 |

---

## 6. 二次开发路线图 (2026 Roadmap)

1. **Day 1-2 (基础建设)**：
* 初始化 Kùzu Schema。
* 创建 SQLite 数据库脚本，实现简单的文件扫描器。

2. **Day 3-5 (流水线开发)**：
* 集成 PDF/Word 解析。
* 编写实体提取代码，实现“文档-图谱”的自动链接（Linking）。

3. **Day 6-8 (向量索引与检索)**：
* 启用 Kùzu 向量扩展，创建 HNSW 索引。
* 编写混合检索 Cypher 语句。

4. **Day 9-10 (RAG 与接口)**：
* 接入本地 LLM 接口。
* 使用 FastAPI 封装，支持多线程文件上传与查询。


