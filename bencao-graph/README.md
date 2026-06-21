# BenCao Evidence (本草知识证据工作台)

> **院内授权文档优先，证据追溯，风险可审 / Evidence First, Clinically Traceable, Auditable.**

BenCao Evidence (前身 BenCao-Graph) 是一个基于 **Kùzu** 嵌入式图数据库与 Ingestion 混合向量检索技术重构的轻量级医疗知识证据工作台。系统定位为医护人员的检索辅助工具，坚持“有证据才回答，无证据即拒答”的严苛原则，支持可追溯的证据卡片和风险审计。

---

## ⚠️ 重要声明与安全红线
**本系统仅用于医疗知识检索与研究辅助，返回的所有内容均不构成任何诊断、处方或治疗建议。**
1. **不做诊断**：不提供自动化的疾病诊断服务。
2. **不做处方**：不给出针对具体患者的处方及治疗路径推荐。
3. **不做患者自助问诊**：系统不对公众患者开放自助导诊问药。
4. **不做病历写回（EHR Write-Back）**：绝不修改或写入电子病历系统。
5. **不做端侧命令执行**：不执行任何本地 shell 脚本或敏感系统指令。

---

## 🌟 核心特性 (Features)

相比于传统 Neo4j 等重型问答系统，BenCao Evidence 坚持 **“轻量级、无状态、强审计”** 的设计准则：

1. **嵌入式图存储**：采用 Kùzu 图数据库，核心 API 秒级启动，省去 Neo4j 的常驻服务开销。
2. **混合知识检索**：支持本地图数据库检索和院内授权文档（DocChunk）向量混合检索，提供可追溯的证据链。
3. **无证据拒答 (Refuse on No Evidence)**：当图谱或导入的文档中不存在相关实体/知识片段时，直接返回 `refused_no_evidence`，拦截 LLM 的自发幻觉。
4. **安全与风险审计**：内置审计日志（SQLite），记录所有查询的耗时、触发意图、召回证据数、高风险评级及拒答状态，保障医疗安全。
5. **现代化交互界面**：配备基于 dark-botanical 黑暗植物风格的 Local Workbench，支持响应式布局（适配平板与手机 viewport）。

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
```
Windows 当前未提供对应的数据构建 `.bat` 脚本；可在激活 `.venv` 后参考 `bin/build_data.sh`，手动执行 `python scripts\etl_polars.py` 与 `python scripts\import_kuzu.py`。

*(注：首次执行可能需要下载 BGE-small 向量模型缓存。)*

### 4. 启动服务
```bash
# 启动本地 Workbench（默认打开 /workbench）
bash bin/start_bencao_evidence.sh

# 仅启动 API / Swagger Docs 开发入口
bash bin/start_bencao_evidence.sh --api
```
Windows 用户请运行 `bin\start_bencao_evidence.bat`，并使用相同的 `--api` / `--desktop` 参数。看到 `Application startup complete` 即表示服务启动成功，默认监听在 `http://127.0.0.1:18010`。

---

## 🧰 bin 脚本使用说明

所有 Shell 脚本都会自动切换到项目根目录 `bencao-graph/`，因此可从任意目录执行。

| 脚本 | 用途 | 典型命令 |
| --- | --- | --- |
| `bin/build_data.sh` | 执行数据构建流水线：原始 JSON 清洗为 CSV，并导入 Kùzu 图数据库。会重建 `data/kuzu_db`。 | `bash bin/build_data.sh` |
| `bin/start_bencao_evidence.sh` | 统一启动入口。默认启动 Workbench，也支持 API 开发模式和桌面壳模式。 | `bash bin/start_bencao_evidence.sh --api` |

Windows 下使用对应的 `bin\start_bencao_evidence.bat`。

### `start_bencao_evidence` 启动模式

```bash
# Workbench 模式：默认值，启动 Web 服务并打开 /workbench
bash bin/start_bencao_evidence.sh

# API 模式：监听 0.0.0.0，启用 reload，入口为 /docs，不自动打开浏览器
bash bin/start_bencao_evidence.sh --api

# Desktop 模式：转交 run_bencao_evidence.py，使用 pywebview 桌面窗口
bash bin/start_bencao_evidence.sh --desktop --width 1440 --height 900 --path /workbench
```

Workbench / API 模式支持通过环境变量配置启动行为：

```bash
PORT=18011 HOST=127.0.0.1 OPEN_BROWSER=0 RELOAD=1 bash bin/start_bencao_evidence.sh
```

常用环境变量：
- `PORT`：默认 `18010`。
- `HOST`：默认 `127.0.0.1`。
- `OPEN_BROWSER`：默认 `1`，设为 `0` 可禁止自动打开浏览器。
- `ENTRY_PATH`：默认 `/workbench`。
- `RELOAD`：默认 `0`，设为 `1` 启用 uvicorn reload。
- `AUTO_PORT`：默认 `1`，端口被占用时自动选择可用端口；设为 `0` 时端口占用会直接报错。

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
