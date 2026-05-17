# BenCao-Graph (本草图谱)

> **古今本草，一图智医 / Timeless Herbal Wisdom, Graph-Powered Intelligence.**

BenCao-Graph 是一个基于 **Kùzu** 嵌入式图数据库与 **Graph-RAG** 技术重构的轻量级医疗知识问答系统。本项目基于经典的 [QASystemOnMedicalKG](https://github.com/liuhuanyong/QASystemOnMedicalKG) 进行深度重构优化，旨在大幅降低资源占用，提升启动速度与语义理解能力。

---

## ⚠️ 重要免责声明
**本项目仅用于医疗知识图谱的技术学习、科普展示与 Graph-RAG 研究。** 
系统返回的所有内容（无论是基于图谱模板还是 LLM 润色）均不构成任何专业的医学诊断、处方或治疗建议。使用本系统时，如遇身体不适，请务必前往正规医疗机构就诊，不能替代专业医生的诊疗。

---

## 🌟 核心特性 (Features)

相比于原版依赖 Neo4j 和重型规则的系统，BenCao-Graph 坚持 **“低内存、快启动、易扩展”** 的红线原则：

1. **开箱即用的本地图谱**：摒弃 Neo4j 等独立重量级服务，采用 **[Kùzu](https://kuzudb.com/)** 嵌入式文件图数据库，核心 API 秒级拉起。
2. **轻量级且精准的 NLU**：放弃僵硬的 AC 自动机和基于规则的分类，采用 `RapidFuzz` 进行子串模糊识别容错，配合 `BGE-Small` 轻量级向量模型进行语义意图匹配。
3. **Graph First (图谱优先)**：系统默认在低资源 (8GB RAM) 下以 `template` 模式运行，极速生成可靠结构化科普证据。
4. **LLM RAG 润色 (可选)**：支持将 Kùzu 检索到的强关联图谱证据注入 Prompt，调用本地或外部 LLM 进行答案润色（防幻觉）。
5. **现代化 API 驱动**：使用 FastAPI 彻底解耦后端引擎，方便后续快速接入前端 UI 或微信/钉钉机器人。

---

## 🚀 快速启动 (Quick Start)

### 1. 环境准备
- 操作系统：Linux / macOS / Windows
- Python 版本：`>= 3.10`
- 建议配置：内存 >= 8GB

### 2. 安装依赖
```bash
git clone <your-repo-url>
cd bencao-graph

# 创建并激活虚拟环境 (推荐)
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装所有依赖
pip install -e .[dev]
```

### 3. 一键构建数据与图谱
本项目提供了一键脚本处理从 JSON 清洗、CSV 导出到 Kùzu 图数据库导入的全流程。

```bash
# 自动清洗数据并生成 Kùzu 本地库 (存放在 data/kuzu_db)
bash bin/build_data.sh
# Windows 用户请运行 bin\run_data.bat
```
*(注：首次执行可能需要下载 BGE-small 向量模型缓存。)*

### 4. 启动服务
```bash
# 启动 FastAPI 服务
bash bin/run_api.sh
# Windows 用户请运行 bin\run_api.bat
```
看到 `Application startup complete` 即表示服务启动成功，默认监听在 `http://127.0.0.1:18010`。

---

## 📡 接口集成与使用指南 (API Guide)

### 1. 核心问答接口 (POST `/api/v1/chat`)
这是与 BenCao-Graph 交互的主力接口，支持将自然语言转换为图谱查询并返回。

**请求示例 (cURL):**
```bash
curl -X 'POST' \
  'http://127.0.0.1:18010/api/v1/chat' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "question": "感冒头痛吃什么药比较好？",
  "mode": "auto",
  "return_evidence": true
}'
```

**响应示例 (JSON):**
```json
{
  "answer": "关于“感冒”的常用药物，知识图谱中查询到以下信息：\n常用药物：感冒灵颗粒、板蓝根颗粒等。\n\n⚠️以上内容仅供健康科普参考，不能替代专业医疗建议。",
  "nlu": {
    "entities": [
      {
        "name": "感冒",
        "type": "Disease",
        "confidence": 0.98
      }
    ],
    "intent": {
      "name": "disease_drug",
      "confidence": 0.95
    }
  },
  "evidence": [
    {
      "type": "triple",
      "subject": "感冒",
      "predicate": "COMMON_DRUG",
      "object": "感冒灵颗粒"
    }
  ],
  "mode": "template"
}
```
**参数说明：**
- `mode`: `template`（仅使用模板）, `llm`（强制使用外部模型润色）, `auto`（优先使用LLM，失败则降级模板）。MVP版本默认走 template。
- `return_evidence`: 是否需要在结果中包含底层的图查询结构化证据字典。

### 2. 实体检索接口 (GET `/api/v1/entities/search`)
用于验证系统能否基于模糊输入查找到正确的医疗图谱实体。

```bash
curl 'http://127.0.0.1:18010/api/v1/entities/search?q=百日咳'
```

### 3. 健康状态接口 (GET `/health`)
用于监控系统组件 (数据库、模型) 是否加载就绪。

```bash
curl 'http://127.0.0.1:18010/health'
```

---

## 💡 支持的查询能力 (Supported Queries)

BenCao-Graph 内置了多种意图模板，能够解析自然语言并将其转化为图数据库查询，覆盖了常见的医疗健康问答场景：

### 1. 疾病科普与基础信息
- **疾病简介**：什么是 [疾病]？（例：*什么是百日咳？*）
- **疾病症状**：[疾病] 有什么症状/表现？（例：*感冒会有哪些表现？*）
- **疾病病因**：[疾病] 是什么原因引起的？（例：*糖尿病病因是什么？*）
- **易感人群**：什么人容易得 [疾病]？（例：*哪些人易患高血压？*）

### 2. 诊断与就医检查
- **症状查病**：出现 [症状] 可能是什么病？（例：*头痛发热怎么回事？*）
- **需要检查**：怀疑 [疾病] 需要做什么检查/化验？（例：*得肺炎要做什么检查？*）
- **检查查病**：[检查项目] 能检查出什么病？（例：*血常规是查什么病的？*）
- **就诊科室**：[疾病] 挂什么科/看哪个科室？（例：*得胃溃疡去哪个科室？*）

### 3. 治疗与用药建议
- **推荐用药**：[疾病] 吃什么药比较好？（例：*感冒吃什么药？*）
- **治疗方法**：[疾病] 怎么治疗？（例：*哮喘能治好吗怎么治？*）
- **治疗周期**：[疾病] 多久能好/大概几天恢复？（例：*感冒治疗周期是多久？*）
- **治愈概率**：[疾病] 治愈率高吗/能根治吗？（例：*白血病好治吗？*）
- **并发症**：[疾病] 会引起什么并发症？（例：*高血压的并发症有哪些？*）

### 4. 饮食与预防保健
- **疾病预防**：怎么预防 [疾病]？（例：*如何避免得高血压？*）
- **推荐饮食**：[疾病] 适合吃什么食物？（例：*糖尿病推荐饮食？*）
- **饮食禁忌**：[疾病] 不能吃什么/忌口？（例：*痛风不适合吃什么食物？*）
- **食物益处**：吃 [食物] 对什么病有好处？（例：*吃苹果对什么病有好处？*）
- **食物禁忌**：得什么病不能吃 [食物]？（例：*什么病不能吃海鲜？*）

### 5. 文档检索 (Graph-RAG 扩展)
- **指南/文献检索**：文档或指南里关于 [疾病/药物] 怎么说？（例：*指南上关于高血压怎么说？*）

---

## 🏗 系统核心架构

1. **数据层 (Data ETL)**：使用 `Polars` 极速解析原始 JSON 数据并标准化，Kùzu `COPY FROM` 导入并构建索引。
2. **NLU 层**：
   - 实体提取：启动时构建本地词典，利用 `RapidFuzz` 进行极速字符串近似计算。
   - 意图识别：挂载 `BAAI/bge-small-zh-v1.5`（支持懒加载）通过 Cosine Similarity 寻找最近的意图模板。
3. **检索层 (Retrieval)**：Query Planner 动态装配 Kùzu Cypher，拉取多跳关联数据。
4. **生成层 (Generation)**：基于严苛的证据约束引擎格式化输出，拦截无证据生成并强制尾挂免责声明。

---

## 📜 许可证 (License)
本项目仅供交流学习使用，源代码基于 MIT License 发布，但**图谱基础数据版权归原作者/平台所有**，请勿用于非法商业用途。
