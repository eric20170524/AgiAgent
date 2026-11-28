# **NanoMate 多 Agent 对抗式审判引擎（Adversarial Tribunal）架构设计方案**

*版本：v1.0（吸收 Antigravity `/swarm` 与主流多智能体评审工程范式收敛版）*  
*适用系统：[NanoMate 产品架构](https://github.com/eric20170524/AgiAgent/blob/main/NanoMate/doc/NanoMate_%E4%BA%A7%E5%93%81%E8%AF%B4%E6%98%8E%E4%B9%A6.md)（`Web UI -> FastAPI -> nanomate_ext -> nanobot_core`）*  
*核心原则：核心引擎 `nanobot_core` 零修改，业务逻辑全量收敛于 `nanomate_ext/tribunal/` 外挂扩展层。*

# **1\. 产品定位与架构边界**

## **1.1 背景与核心诉求**

NanoMate 具备多模型供应商管理（Providers）、统一多端通信桥接、基于 JSONL 的会话隔离以及企业级人机协同审批（HITL）能力。在此底座上引入多 Agent 决策机制，核心定位并非通用多人群聊，而是**面向高价值方案评审与高危操作预审的"对抗式审判庭（Adversarial Tribunal）"**。

系统围绕三大核心职能运转：

* **提出者（Proposer）**：产出初始方案，并在多轮博弈中针对未决质疑提交证据或修订补丁。  
* **批判者（Critic）**：以红队对抗视角开展独立取证核查，输出带严重等级的缺陷质询与明确选票。  
* **中立者（Neutral / Chair）**：负责庭前中立框定与席位路由、轮间争议去重归并、上下文摘要压缩，以及满足终止条件后的终审裁决书签发。

## **1.2 从 `/swarm`（并行执行）到 `/tribunal`（对抗裁决）的范式映射**

| 对比维度 | Google Antigravity /swarm（协作执行） | NanoMate /tribunal（对抗审判） |
| :---- | :---- | :---- |
| **核心目标** | 拆解大型工程任务，多 Worker 并行交付代码与调研 | 围绕单一高风险议题多轮对抗博弈，收敛出经受住红队检验的裁决方案 |
| **角色模型** | Coordinator / Workers / Adversarial Verifier / Monitor | **中立者（Chair）** / **提出席（Proposer × 1\~M）** / **批判席（Critic × 1\~K）** |
| **通信中枢** | Append-only 共享看板（Shared Board），点名唤醒 | **Append-only 共享案件卷宗（`board.jsonl`）**，按庭审阶段事件驱动唤醒 |
| **上下文管理** | 独立 Worker 会话隔离，未唤醒席位零 Token 驻留 | **瞬态最小化切片调用**（仅注入立案书 \+ 当前主方案 \+ 未决争议项），消除历史滚雪球 |
| **模型分配** | 按任务复杂度分配快慢模型 | **跨模型家族强制异构配席（One Seat Per Family）**，破除单模型盲区与同源偏袒 |
| **终止机制** | 子任务全部通过 Verifier 验收 | **确定性代数终止引擎**：轮次上限 / 费用上限 / 认可比例达标 \+ 零致命缺陷 / 僵局熔断 |

# **2\. 标杆开源与工业界项目机制吸收矩阵**

结合 Google Antigravity `/swarm` 及 GitHub 代表性多智能体评审项目（`karpathy/llm-council`、`Sentry01/AgentCouncil`、`ncoetzee/llm-council`、`thunlp/ChatEval`、`AutoGen v0.4`、`LangGraph`）的工程验证结论，提炼以下核心设计吸收项：

| 标杆项目 | 已验证的核心工程机制 | 解决的生产痛点 | NanoMate 审判庭吸收落点 |
| :---- | :---- | :---- | :---- |
| **Antigravity `/swarm`** | Append-only 共享看板 \+ 零消耗休眠驻留；创作与对抗验证职责物理分离；三栏实时监控台 | 消除闲置 Agent 持续占上下文计费的"协调税（Coordination Tax）"；保障全链路可回放审计 | 以 `board.jsonl` 驱动状态机唤醒；前端基于现有 FastAPI SSE 实现三栏庭审大盘 |
| **`karpathy/llm-council`** | 首轮并发独立提案 \+ **身份脱敏盲审（Identity Anonymization）** \+ 主席终审综合 | 消除先发言者的锚定效应（Anchoring Bias），破除模型对自身家族或高阶头衔的偏袒 | 剥离模型名与角色标签，随机乱序映射为 `Proposal #A / #B` 送交批判席盲审 |
| **`Sentry01/AgentCouncil`** | **全程只读取证沙箱**；**跨模型家族配席**与显式降级链；首轮分诊短路（Triage） | 杜绝无依据"纯嘴炮"挑刺；防止同源模型形成虚假共识；简单议题免跑满全场 | 挂载拦截器锁定 Read-Only 工具白名单；跨 Provider 强制异构；无分歧议题首轮短路结案 |
| **`ncoetzee/llm-council`** | **早熟共识反推演（Anti-Convergence Check）**；逐轮递减字数闸门；允许席位倒戈（Defection） | 破解多 Agent 在第 2 轮互相吹捧（Sycophancy）；遏制多轮辩论长文膨胀爆预算 | 全票一致时强制中立者执行一次反方压力推演；按轮次收紧单次发言上限（350 \-\> 200 \-\> 150 词） |
| **`thunlp/ChatEval`** | Simultaneous-Talk-with-Summarizer 通信拓扑；证实 **3 至 4 个异构席位**为性价比拐点 | 实验证明"同轮并发 \+ 中枢摘要压缩"显著优于逐个串行发言，且超过 4\~5 席边际收益骤降 | 默认编制收敛为 `2 提出 + 2 批判 + 1 中立`（总席位上限 5 席） |
| **`AutoGen v0.4` & `LangGraph`** | **代数可组合终止算子（Composable Termination）** \+ 节点级状态挂起 `interrupt()` | 杜绝依赖 LLM 自由判断结束导致的死循环或提前停机；僵局/超支时平滑移交人类 | 纯代码布尔代数拼装熔断与共识门禁；触发僵局直接转入 NanoMate HITL 人工审批 |

## **关键设计修正说明**

1. **用"首轮并发盲发 \+ 次轮争议聚焦"替代"每轮依次全量重述"**：第 1 轮提出席并发独立产出正交方案并匿名编号；第 2 轮起仅针对中立者提取的 `OPEN` 态争议焦点（Contested Claims）做定向补丁答辩，不再重复全文。  
2. **用"只读工具取证（Evidence-Grounded Critique）"替代"纯文本清谈"**：赋予提出席与批判席只读技能权限（读取代码文件、检索配置、搜索文档），要求每条阻断级异议（`BLOCKER`）必须附带文件行号、配置键或客观证据，无证据纯臆测由中立者直接驳回（标记为 `INVALIDATED`）。  
3. **用"跨家族异构配席"替代"单模型多套人设"**：读取 NanoMate 已配置的 Providers，强制提出席与批判席分配不同模型家族（如 Anthropic、Google Gemini、OpenAI、DeepSeek、xAI），若某接口报错则沿预设 Fallback 链替补并写入审计页脚。  
4. **引入快慢双模控费（Fast-Path Short-Circuit）**：直面多 Agent 10\~50 倍 Token 协调税，将 **单次有效裁决成本（Cost per Verdict）** 列为核心指标；若首轮批判零 `BLOCKER` 且认可率达标，经反共识校验后直接结案，无需空转多轮。

# **3\. 角色契约与防奉承（Anti-Sycophancy）硬约束**

## **3.1 中立者（Chair / Neutral）**

* **模型绑定建议**：优先绑定长上下文归纳与逻辑推理能力最强的旗舰模型。  
* **核心职责**：  
  1. **立案框定与路由（Opening & Routing）**：剥离用户原始提问中的倾向性措辞，输出结构化《立案说明书》（决策边界、硬约束、评审维度），并从异构席位池中选定本案所需的提出席与批判席。  
  2. **争议归并与账本维护（Issue Ledger）**：每轮批判结束后，合并重复意见、剔除无证据挑刺，维护唯一争议状态表（状态枚举：`OPEN` 未决 / `RESOLVED` 已化解 / `INVALIDATED` 无效驳回）。  
  3. **上下文压缩中枢**：生成定长轮次摘要与定向质询单，隔离历史冗余对话。  
  4. **反共识复核与终审宣判**：在满足停止条件后（若为首轮全票通过，须先执行 Steelman 反方推演），还原匿名席位身份，输出标准化《终审裁决书》。

## **3.2 提出席（Proposer × 1\~M）**

* **运行模式**：第 1 轮异步并发独立提案（保障路线多样性）；第 2 轮起仅由被点名的主方案提出者或分歧席位定向回应 `OPEN` 争议。  
* **输出硬约束**：  
  * 首轮输出上限 350 词；次轮定向修订上限 150 词。  
  * 第 2 轮起必须输出结构化 `patch_notes`（明确列出针对哪个 `issue_id` 做了何种条款修改，或给出只读取证反驳依据；允许在证据确凿时声明 `DEFECT` 撤回原方案并支持另一匿名方案）。

## **3.3 批判席（Critic × 1\~K）**

* **运行模式**：全程异步并发盲审（同一轮内批判者彼此不可见对方发言，彻底杜绝从众效应）。  
* **输出硬约束（强制 JSON Schema 校验）**：  
  * `vote`：必选枚举 `APPROVE`（认可）/ `CONDITIONAL`（附条件认可）/ `REJECT`（否决）。  
  * `score`：0 至 10 分量化评分。  
  * `preferred_proposal`：当前倾向支持的匿名方案编号（如 `Proposal #A`）。  
  * `issues`：异议数组，每项包含 `severity`（`BLOCKER` 致命阻断 / `MAJOR` 重大风险 / `MINOR` 一般建议）、`claim`（问题描述）及 **`evidence`（必填：代码路径行号、配置项或推理证链）**。  
  * **反妥协审计规则**：若某批判席上一轮投出 `REJECT` 或提出 `BLOCKER`，本轮改为 `APPROVE`，必须在 `vote_change_justification` 字段显式指明提出席的哪一项修订消除了原致命风险，否则系统视为无效变票。

# **4\. 标准化 5 阶段多轮庭审协议（Tribunal Protocol）**

```
[用户提交议题 + 终止预算配置]
              │
              ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 0: 工作区只读预扫描 & 中立者立案框定 (Chair)        │
│ - 提取关联代码/配置上下文，剥离提问偏见                   │
│ - 产出《立案说明书》并激活异构提出席(1~M)与批判席(1~K)     │
└─────────────────────────────┬────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 1: 提出席并发盲发 & 网关身份脱敏 (Proposers)        │
│ - 各提出席并行独立生成初始方案 (上限 350 词)              │
│ - 网关剥离模型/角色标识，随机映射为 Proposal #A, #B...    │
└─────────────────────────────┬────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────┴─────────────────────┐
        │             多轮对抗收敛循环              │
        ▼                                           │
┌───────────────────────────────────────────────┐   │
│ Stage 2: 批判席并发只读取证与质询 (Critics)   │   │
│ - 并发盲审脱敏方案 / 本轮修订补丁             │   │
│ - 调用只读工具核实论据，输出结构化选票与异议  │   │
└───────────────────────┬───────────────────────┘   │
                        │                           │
                        ▼                           │
┌───────────────────────────────────────────────┐   │
│ Stage 3: 中立者争议归并 & 代数终止引擎判定    │   │
│ - 去重更新《争议状态表》(OPEN / RESOLVED)     │   │
│ - 计算认可率、未决 Blocker 数、累计费用与轮次 │   │
└───────────┬───────────────────────┬───────────┘   │
    [未触发终止条件]          [触发终止条件]        │
            │                       │               │
            ▼                       │               │
┌───────────────────────┐           │               │
│ 定向修订答辩 (150词内)│───────────┼───────────────┘
│ 仅唤醒关联提出席回应  │           │
│ OPEN 态争议并打补丁   │           │
└───────────────────────┘           ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 4: 反共识复核 & 终审裁决书签发 (Final Verdict)      │
│ - 首轮全票通过时强制执行 Steelman 反方盲区推演            │
│ - 揭晓席位真实模型身份，输出裁决结论、保留意见与成本账单  │
│ - 若属 DEADLOCK 或高危变更，无缝移交 NanoMate HITL 审批   │
└──────────────────────────────────────────────────────────┘
```

# **5\. 代数可组合终止条件引擎（Termination Algebra）**

严格遵循\*\*"LLM 负责语义归并，纯确定性代码负责停机判定"\*\*的工程铁律，杜绝模型幻觉算错账或死循环。终止总表达式定义为：

`ShouldStop = HardCircuitBreaker OR ConsensusGate OR StagnationBreaker`

## **5.1 终止算子规格表**

| 算子分组 | 组合逻辑 | 算子名称 | 参数示例（默认值） | 精确判定逻辑与结案动作 |
| :---- | :---- | :---- | :---- | :---- |
| **硬性熔断 (HardCircuitBreaker)** | 组内 OR（任一满足立即停机） | `MaxRoundsStop` | `max_rounds = 3`（上限建议不超过 5） | `current_round >= max_rounds`；强制休庭，按当前最优方案输出带残余风险提示的裁决书 |
| **硬性熔断** | 组内 OR | `BudgetCapStop` | `max_cost_usd = 0.50` 或 `max_tokens = 80000` | 实时累加各席位 `input + output + reasoning` 费用；达 80% 时向 Prompt 注入最后收敛预警，达 100% 立即休庭 |
| **硬性熔断** | 组内 OR | `WallClockTimeout` | `max_duration_sec = 180` | 整场庭审超时熔断；单席位调用超时优先触发 Provider Fallback 替补链 |
| **软性共识门禁 (ConsensusGate)** | 组内 AND（必须全部满足才提前结案） | `ApprovalRatioGate` | `min_approval_ratio = 0.75`（支持席位权重） | 批判席中 `APPROVE` 票加权占比达到或超过设定阈值 |
| **软性共识门禁** | 组内 AND | `ZeroBlockerGate` | `max_open_blockers = 0` | 中立者核实后的 `OPEN` 态 `BLOCKER` 数量必须等于 0（防止多数票带病放行致命安全漏洞） |
| **僵局熔断 (StagnationBreaker)** | 独立触发（第 2 轮起生效） | `DeltaStagnationStop` | `patience_rounds = 2` | 连续 `patience_rounds` 轮认可率无提升，且 `OPEN BLOCKER` 数量未减少；立即中止空转，标记 `DEADLOCK` 移交人工 |

# **6\. 无侵入集成至 NanoMate 的工程设计**

## **6.1 扩展层目录规划（`nanomate_ext/tribunal/`）**

t  
nanomate\_ext/  
└── tribunal/  
├── **init**.py  
├── schemas.py           \# Pydantic 强类型契约（立案书、脱敏提案、批判选票、争议账本、终审裁决书）  
├── roster\_router.py     \# 异构席位分配器（读取 NanoMate Providers、跨家族校验、Fallback 替补、匿名映射表）  
├── sandbox\_guard.py     \# 挂载至 NanoMate 风控拦截器：锁定审判期 Read-Only 工具集，挂起一切写操作  
├── termination.py       \# 代数终止条件算子实现（支持 \| 与 & 布尔组合）  
├── board\_ledger.py      \# Append-only 卷宗（board.jsonl）落盘、Token 计价账本与 SSE 事件广播  
├── coordinator.py       \# 5 阶段状态机主编排器（并发盲发、瞬态切片组装、异常恢复）  
└── prompts/             \# 防奉承角色模板（chair.md / proposer.md / critic.md / steelman.md）

````

### 6.2 会话隔离与瞬态切片机制（对接 `nanobot_core`）
NanoMate 底层 `nanobot` 通过 `session_key`（`{channel}:{chat_id}`）与 `~/.nanobot/workspace/sessions/*.jsonl` 管理上下文。为避免多轮辩论把各角色的 Session 撑爆，采用**"共享卷宗持久化 + 瞬态无状态调用"**双轨制：
1. **共享案件卷宗**：在 `~/.nanobot/workspace/tribunals/{case_id}/board.jsonl` 按序追加全量原始记录、脱敏映射、投票明细与单步费用，作为唯一事实源（Single Source of Truth）。
2. **瞬态单轮调用**：每次唤醒席位时，使用一次性请求切片 `tribunal:{case_id}:r{round}:{seat_id}`，Prompt 仅拼装三项精简内容：
   * 中立者《立案说明书》（固定约 200~300 Tokens）
   * 当前基准方案或待审补丁（受字数闸门约束）
   * 《争议状态表》中处于 `OPEN` 状态的条目
   这使得第 4 轮的单次调用 Token 开销与第 1 轮基本持平，彻底根治多轮辩论费用指数级膨胀。

### 6.3 核心数据结构与代数终止算子参考实现

```python
from __future__ import annotations
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

class VoteType(str, Enum):
    APPROVE = "APPROVE"
    CONDITIONAL = "CONDITIONAL"
    REJECT = "REJECT"

class Severity(str, Enum):
    BLOCKER = "BLOCKER"
    MAJOR = "MAJOR"
    MINOR = "MINOR"

class VerdictOutcome(str, Enum):
    SURVIVED = "SURVIVED"       # 原案通过
    MODIFIED = "MODIFIED"       # 经多轮修订后达成共识通过
    OVERTURNED = "OVERTURNED"   # 原方向被全盘推翻
    DEADLOCK = "DEADLOCK"       # 僵局或预算熔断，待人工裁决

class CritiqueIssue(BaseModel):
    issue_id: str
    target_proposal: str = Field(description="匿名方案编号，如 Proposal #A")
    severity: Severity
    claim: str
    evidence: str = Field(description="必填：只读取证获得的文件行号、配置项或客观依据")

class CriticSubmission(BaseModel):
    seat_id: str
    vote: VoteType
    score: float = Field(ge=0.0, le=10.0)
    preferred_proposal: str
    issues: List[CritiqueIssue] = Field(default_factory=list)
    vote_change_justification: Optional[str] = None

class TribunalStateSnapshot(BaseModel):
    case_id: str
    current_round: int
    total_cost_usd: float
    elapsed_sec: float
    approval_ratio: float
    open_blockers_count: int
    approval_history: List[float] = Field(default_factory=list)
    blocker_history: List[int] = Field(default_factory=list)

# 代数可组合终止算子基类
class StopRule:
    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        raise NotImplementedError

    def __or__(self, other: StopRule) -> StopRule:
        return AnyStopRule([self, other])

    def __and__(self, other: StopRule) -> StopRule:
        return AllStopRule([self, other])

class AnyStopRule(StopRule):
    def __init__(self, rules: List[StopRule]):
        self.rules = rules

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        for rule in self.rules:
            reason = rule.check(state)
            if reason:
                return reason
        return None

class AllStopRule(StopRule):
    def __init__(self, rules: List[StopRule]):
        self.rules = rules

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        reasons = []
        for rule in self.rules:
            reason = rule.check(state)
            if not reason:
                return None
            reasons.append(reason)
        return " & ".join(reasons)

class MaxRoundsStop(StopRule):
    def __init__(self, max_rounds: int = 3):
        self.max_rounds = max_rounds

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.current_round >= self.max_rounds:
            return f"MAX_ROUNDS_REACHED({state.current_round}/{self.max_rounds})"
        return None

class BudgetCapStop(StopRule):
    def __init__(self, max_cost_usd: float = 0.50):
        self.max_cost_usd = max_cost_usd

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.total_cost_usd >= self.max_cost_usd:
            return f"BUDGET_CAP_REACHED(${state.total_cost_usd:.4f}/${self.max_cost_usd:.4f})"
        return None

class ApprovalRatioGate(StopRule):
    def __init__(self, min_ratio: float = 0.75):
        self.min_ratio = min_ratio

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.approval_ratio >= self.min_ratio:
            return f"APPROVAL_RATIO_MET({state.approval_ratio:.0%}>={self.min_ratio:.0%})"
        return None

class ZeroBlockerGate(StopRule):
    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.open_blockers_count == 0:
            return "ZERO_OPEN_BLOCKERS"
        return None

class DeltaStagnationStop(StopRule):
    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if len(state.approval_history) >= 2:
            no_ratio_gain = state.approval_history[-1] <= state.approval_history[-2]
            no_blocker_drop = state.blocker_history[-1] >= state.blocker_history[-2]
            if no_ratio_gain and no_blocker_drop:
                return "DEADLOCK_STAGNATION_DETECTED"
        return None

# 默认标准终止策略拼装：
# default_policy = MaxRoundsStop(3) | BudgetCapStop(0.50) | (ApprovalRatioGate(0.75) & ZeroBlockerGate()) | DeltaStagnationStop()
````

## **6.4 `board.jsonl` 标准事件流格式**

供 FastAPI SSE 实时推送与事后审计回放：

```
{"seq": 1, "ts": "2026-11-27T20:40:01Z", "stage": "OPENING", "agent": "chair", "provider": "anthropic/claude-sonnet", "framed_brief": "...", "roster_count": 4, "cost_usd": 0.008}
{"seq": 2, "ts": "2026-11-27T20:40:09Z", "stage": "PROPOSAL", "round": 1, "anon_id": "Proposal #A", "content": "...", "cost_usd": 0.011}
{"seq": 3, "ts": "2026-11-27T20:40:10Z", "stage": "PROPOSAL", "round": 1, "anon_id": "Proposal #B", "content": "...", "cost_usd": 0.009}
{"seq": 4, "ts": "2026-11-27T20:40:19Z", "stage": "CRITIQUE", "round": 1, "seat": "critic_1", "vote": "REJECT", "score": 6.0, "blockers": 1, "cost_usd": 0.012}
{"seq": 5, "ts": "2026-11-27T20:40:26Z", "stage": "GATE_EVAL", "round": 1, "approval_ratio": 0.50, "open_blockers": 1, "total_cost_usd": 0.052, "stopped": false}
{"seq": 6, "ts": "2026-11-27T20:40:48Z", "stage": "FINAL_VERDICT", "outcome": "MODIFIED", "stop_reason": "APPROVAL_RATIO_MET(100%>=75%) & ZERO_OPEN_BLOCKERS", "total_rounds": 2, "total_cost_usd": 0.094}
```

## **6.5 与 NanoMate HITL 安全护栏的双向闭环**

1. **正向触发（决策先行 \-\> 审批执行）**：用户在 Web Chat 或飞书/Telegram 发送 `/tribunal <议题>`，待产出 `SURVIVED` 或 `MODIFIED`《终审裁决书》后，界面提供 **`[按裁决方案交由主 Agent 执行]`** 按钮；执行过程中涉及写文件或系统命令时，依然受 NanoMate 原生 HITL 护栏保护。  
2. **反向升级（高危拦截 \-\> 送交会审）**：当主 Agent 触发 NanoMate 高危拦截 `[Action Required]` 时，除 `[Approve]` / `[Reject]` 外新增 **`[Escalate to Tribunal（送交 AI 审判庭评估）]`** 选项，自动拉起异构批判席对该高危命令的影响面做 1\~2 轮红队取证，将《风险裁决摘要》呈交管理员辅助拍板。

# **7\. Web UI 控制台设计（对标 `/swarm` 三栏面板）**

复用 NanoMate 现有 React 18 \+ Vite \+ Tailwind CSS 技术栈与 FastAPI SSE 通道，新增 **Tribunal 庭审监控台**：

1. **顶部实时红线监控栏（Guardrail Header）**  
   * 四个核心进度指标卡片：`当前轮次 (Round 2 / 3)`、`累计费用 ($0.09 / $0.50)`、`批判认可率 (50% / 目标 75%)`、`未决致命缺陷 (Open Blockers: 1)`。  
   * 右侧操作按钮：`[暂停庭审]`、`[立即强制宣判]`。  
2. **中左主栏：实时庭审卷宗流（Live Docket Stream）**  
   * 按阶段折叠展示《立案说明书》、匿名化提案卡片（终审前隐藏模型品牌图标，终审揭晓后翻转显示真实 Provider）、批判选票徽章（红 `REJECT` / 黄 `CONDITIONAL` / 绿 `APPROVE`）以及折叠的 `<think>` 推理链与只读工具取证记录。  
3. **右侧边栏：席位状态与争议账本（Roster & Issue Ledger）**  
   * **上半区（异构席位表）**：显示 Chair / Proposers / Critics 当前状态（`休眠零消耗` / `取证思考中` / `已投票`）与耗时、单席花费；支持暂停时热切换降级模型。  
   * **下半区（争议状态表 Issue Ledger）**：高亮列出所有 `OPEN`、`RESOLVED` 争议点，点击任意条目自动定位至对应批判与修订补丁。  
   * **底部（最高法官干预框）**：允许用户在轮间注入补充事实或一票否决某项条款。

# **8\. 分阶段落地路线图**

## **Phase 1：核心协议与确定性闭环（MVP）**

* 完成 `nanomate_ext/tribunal/` 下的 `schemas.py`、`termination.py`、`board_ledger.py` 与 `coordinator.py`。  
* 跑通默认 `1 中立 + 2 异构提出（匿名盲发）+ 2 异构批判（并发盲审）` 的 5 阶段协议与 Fast-Path 首轮短路。  
* 接入 `sandbox_guard.py` 强制锁定审判期只读工具白名单。

## **Phase 2：Web 三栏监控台与 HITL 联动**

* 新增 FastAPI `/api/tribunal/*` REST 与 SSE 增量流接口，完成 React 三栏庭审视图渲染。  
* 打通 `DEADLOCK` 僵局自动转交 `[Action Required]` 人工裁决，以及高危拦截一键升级送审闭环。  
* 支持将《终审裁决书》精简卡片同步推送至飞书、钉钉、Telegram 等已接入渠道。

## **Phase 3：场景化法庭预设与历史判例库**

* 内置常用法庭编制模板（如：**架构重构评审庭**、**高危运维脚本风控庭**、**技术选型对比庭**），预置各场景的席位权重与停止阈值。  
* 将已结案《终审裁决书》向量化归档至 NanoMate 记忆层，支持后续同类议题在 Stage 0 自动召回"历史判例（Precedents）"辅助立案。

