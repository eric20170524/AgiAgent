---
name: troubleshooting-methodology
description: A structured, systematic methodology for debugging and locating complex system failures across multiple components, request timelines, logging, and architectural boundaries. Use when analyzing system errors, 502/504 gateways, timeouts, or debugging tricky integration issues.
---

# Troubleshooting Methodology (复杂问题定位思路)

本技能提供了一套系统化、结构化的复杂问题定位与排查思路。在面对复杂多组件系统的故障（例如 502/504 网关超时、多服务协作异常、冷启动卡顿等）时，避免盲目修改代码，而应采用本方法论进行拆解和定位。

## 排查口诀 (Core Principle)

> **先从现象时间线定位“谁先失败”，再沿调用链分层拆责任，最后用架构目标反查实现缺口。**
> **状态问题别丢给工具，工具超时先看冷启动，连接失败先看时间线，文档完成要看数据闭环。**

---

## 核心排查链路 (Step-by-Step Methodology)

### 1. 还原请求时间线 (Restore Request Timeline)
看到日志时，第一步不是仓促解释单个错误，而是按时间对所有的关键日志进行排序。
*   **案例回顾**：
    ```text
    10:54:49 NanoMate 收到问题
    10:54:49 bencao-graph 开始处理
    10:54:49 bencao-graph 开始加载 SentenceTransformer
    10:55:19 NanoMate 返回 502，耗时 30056ms
    10:56:31 bencao-graph 返回 200，耗时 101.857s
    ```
*   **分析结论**：并非 `bencao-graph` 彻底不可用，而是 `NanoMate` 等不及了（上游 30s 请求超时导致 502）。因此，“连接失败”的表象日志其实是“超时断开”。
*   **必须自问**：
    - 哪个组件最先收到请求？
    - 哪个组件最先报错？
    - 哪个组件最后返回？
    - 用户看到的错误是不是只是代理层/上游包装出来的？

### 2. 区分“噪声日志”和“因果日志” (Filter Noise vs. Causal Logs)
排除那些显眼但与当前业务故障毫无因果关系的系统、环境噪声（如 macOS 输入法、GUI 日志等），将精力聚焦于真正处于请求主链路、直接影响响应时间或业务状态的关键日志。
*   **判断因果日志的方法**：
    - 该日志是否出现在主请求链路中？
    - 该日志是否影响了业务状态码？
    - 该日志是否改变了响应时间？
    - 该日志是否和用户操作时间高度吻合？
    *(不吻合的，先降级为噪声，避免分散精力。)*

### 3. 梳理并绘制调用链 (Map Call Chain)
明确数据流经的所有组件、层级及端点，找出问题卡在哪一段。
*   **案例调用链**：
    ```text
    KnowledgeBaseChat 前端
      -> NanoMate /api/v1/nanobot/knowledge/chat
        -> NanoMate rewrite_query
        -> bencao-graph /api/v1/chat
          -> EntityExtractor
          -> IntentClassifier
          -> GraphRetriever
          -> template answer
        -> NanoMate generate_final_answer
      -> 前端展示
    ```
*   **逐段检查**：前端是否发出？NanoMate 是否收到？是否正确调用 bencao-graph？bencao-graph 是否开始处理？是否及时返回？耗时具体卡在下游的哪个子环节（如模型加载/网络请求）？

### 4. 对照架构边界反思 (Align with Architectural Boundaries)
拿着架构设计 and 组件职责（如 “`bencao-graph` 是无状态工具，`NanoMate` 负责上下文、会话状态”），来审视当前的业务数据流向。
*   **案例反思**：
    - 用户问：“上次的问题是什么？”
    - 这属于会话状态问题，本应由 `NanoMate` 独立处理。
    - 但实际代码却将请求送入了底层的 `bencao-graph`（医疗实体图谱）。
*   **定位架构缺口**：`NanoMate` 缺乏问题分流，将会话元问题错误下发给了底层工具。

### 5. 深度剖析故障层级 (Deconstruct Root Causes)
一个合格的故障定位与分析，必须清晰分为以下三个层级，千万不能混为一谈：
1.  **直接原因**：最外层的报错现象（如：`NanoMate` 调用 `bencao-graph` 30 秒超时导致 502）。
2.  **根因 (Root Cause)**：直接引起该现象的技术因素（如：`bencao-graph` 首次请求加载 `SentenceTransformer` 模型，尝试在线访问 HuggingFace 遇到网络异常，导致耗时超过 100 秒）。
3.  **结构性问题 (Structural Issue)**：系统架构或业务流向的机制性缺失（如：`NanoMate` 没有拦截/分流会话元问题，也未将知识库问答的状态完整沉淀至 `SessionManager`，导致“上次的问题是什么”被送入图谱调用）。
*(如果仅修改 timeout 解决直接原因，而忽略根因 and 结构性问题，系统下次极易再次崩溃。)*

### 6. 校验“文档要求”与“实现闭环” (Validate Spec vs. Reality)
在评估重构和开发时，文档或任务列表中打勾 `[x]` 不等于代码实现闭环。必须深度检查：
*   功能声明完成了，数据是否真的流过？状态是否真正持久化（落盘）？
*   异常路径（如冷启动、断网、重试）是否正确处理？
*   状态是否真正闭环？（例如：前端传了 `messages`，后端 proxy 是否稳定写入了 `SessionManager`）

### 7. 制定梯队式修复方案 (Tiered Remediation Plans)
修复方案应当按优先级循序渐进，而不能一股脑列出：
1.  **止血（第一优先级）**：让系统不卡死（如模型本地化加载、禁用在线下载、规则 fallback）。
2.  **根治（第二优先级）**：让请求走对地方（如在上游 `NanoMate` 补充会话问题分流）。
3.  **状态闭环（第三优先级）**：补全状态链路（如知识库问答写 `SessionManager`）。
4.  **体验优化（第四优先级）**：配置合理的超时时间、错误友好提示、健康状态检查等。
5.  **架构收敛（第五优先级）**：使底层工具如 `bencao-graph` 更加纯粹、工具化。

---

## 故障报告模板 / 验证用例 (Templates & Verification Checklist)

在分析线上或开发期疑难杂症时，自动生成以下结构的分析报告并进行解答：

```markdown
### 1. 现象与时间线
- 报错端点与用户所见错误：
- 时间线排序（谁先收到，谁先报错，谁最晚返回）：

### 2. 因果日志过滤
- 判定为因果的日志：
- 排除的噪声日志：

### 3. 调用链诊断
- 完整的数据流向：
- 耗时/异常截断在调用链的哪一环：

### 4. 故障分级说明
- 直接原因：
- 技术根因（Root Cause）：
- 架构/机制结构性问题（Structural Issue）：

### 5. 一致性检查
- 架构/文档声明要求：
- 代码实际落盘/状态闭环情况：

### 6. 梯队式修复建议
- [ ] 止血方案：
- [ ] 根除方案：
- [ ] 状态/机制补课：
- [ ] 架构/代码重构收敛：
```
