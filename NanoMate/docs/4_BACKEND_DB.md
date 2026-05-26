# 4_BACKEND_DB.md: 数据存储与状态管理 (NanoMate)

## 1. 核心存储机制 (Storage Mechanism)
NanoMate 的后端架构遵循“轻量化与无状态化”原则，不使用传统的 SQL 数据库（如 PostgreSQL/MySQL），而是基于本地文件系统进行配置与持久化存储。

- **配置持久化**：使用 JSON/YAML 文件存储 Agent 配置、通道参数及供应商密钥。
- **技能存储 (Skills Store)**：核心技能与外部海量技能现已全部原生内置与集成于底层 `nanobot_core/nanobot/skills/` 目录下，实现统一生命周期管理。
- **任务存储**：定时任务（Cron Jobs）持久化在独立的 JSON 文件中。
- **内存管理**：短期状态（如流式会话、临时日志缓存）主要存在于内存中或通过本地文件流实时读取。

## 2. 数据结构设计 (Data Structure)

### 2.1 配置存储 (Configuration)
配置文件路径通常位于 `~/.nanobot/config.json`，结构如下：
- `agents`: 默认模型、Token 限制、温度等参数。
- `providers`: 各供应商（OpenAI, Anthropic 等）的 API Key 和 Base URL。
- `channels`: 各通信平台（WhatsApp, Telegram 等）的启用状态与令牌。

### 2.2 定时任务 (Cron Store)
任务持久化路径：`~/.nanobot/cron/jobs.json`
- `id`: 任务唯一标识。
- `name`: 任务名称。
- `message`: 触发时发送的消息。
- `schedule`: 时间表达式（Cron 或 Interval）。
- `delivery`: 投递目标通道与接收者。

### 2.3 向量数据库 (Simple Vector DB)
针对 MVP 版本，系统原生实现了一个轻量级的 `SimpleVectorDB` (位于 `nanobot_core/nanobot/agent/vector_db.py`)：
- **存储**：JSON 文件存储。
- **算法**：纯 Python 实现的余弦相似度计算（Numpy-free），保证在轻量级环境下的兼容性。
- **结构**：包含 `text` (原文本)、`embedding` (向量数组) 和 `metadata` (元数据)。

### 2.4 安全凭证与身份 (Identity & Keys)
NanoMate 使用非对称加密建立其在云端多 Agent 协同中的去中心化身份 (DID)。
- **持久化路径**：通常位于 `.keys/` 目录下。
- **文件**：
  - `nanomate_ed25519.pem`: 本地自动生成的 Ed25519 私钥，绝不出网。
  - `pairing_info.json`: 存储当前设备的设备标识、配对状态及租户授权码。包含字段：`device_id` (DID), `pairing_pin` (用于UI展示的6位数字码), `public_key`, 以及配对成功后云端下发的 `user_id` 和 `access_token`。取代了以往在 `.env` 中硬编码的认证方式。

## 3. 进程与状态监控 (Process & State)
后端通过文件锁和 PID 文件管理底层服务的生命周期：
- **PID 存储**：`~/.nanobot/pids/gateway.pid` 和 `~/.nanobot/pids/agent.pid`。
- **状态判定**：通过读取 PID 并校验系统进程是否存在，来决定 Web UI 上的“运行中/已停止”状态。

## 4. 日志系统 (Logging)
日志不存入数据库，而是直接写入滚动日志文件：
- **目录**：`gui.log`, `backend.log`, `gateway.log`。
- **查询**：后端不再提供低效的 SSE 日志流推送接口。前端通过 `/v1/nanobot/logs/files` 接口获取日志列表，用户点击时借助 PyWebView JS Bridge (`open_log_file`) 直接唤起操作系统原生的文本编辑器进行查看。**注意：所有子进程均强制使用 `PYTHONUTF8=1` 或 `encoding="utf-8"` 以确保多平台日志采集与读写无乱码。**

## 5. 安全规范 (Security)
- **密钥遮罩**：API 在返回 Provider 配置时，会对 `api_key` 进行脱敏处理（仅显示首尾字符）。
- **文件权限**：敏感配置文件遵循本地用户权限隔离，网关（Gateway）默认仅绑定至 `127.0.0.1`，确保外部无法直接绕过 UI 访问管理接口。

## 6. 测试环境与状态隔离 (Testing & Isolation)
- **工作区隔离**：运行自动化测试（如 Playwright E2E）时，必须通过环境变量指定独立的 `~/.nanobot/workspace_test/` 目录，防止测试用例覆写用户的真实配置与本地技能文件。
- **状态重置 (Teardown)**：测试脚本应具备清空临时工作区、重置 PID 和默认配置的能力，确保每个测试套件的执行具有幂等性。