# AgentMate 生产环境自动化部署与运维指南 (Production Deployment Guide)

本文档旨在说明 AgentMate 项目最新的云端部署架构、自动化发布流程 (`update_version.py`) 以及核心环境配置要求（Nginx、WSS、SQLite）。

---

## 1. 生产环境概览 (Environment Overview)

*   **服务器**: Ubuntu 20.04/22.04+
*   **目标 IP**: 66.42.50.92 (用户: `root`)
*   **域名**: `www.neosoul.me`
*   **登录凭据**: 项目根目录 `doc/SSHKey/id_ed25519`
*   **部署目录**: `/opt/AgentMate`
*   **备份目录**: `/opt/AgentMate_backups` (自动保留最近3个版本)
*   **超级管理员**: `root@agentmate.ai` (初始密码由 `.env` 的 `Mate_2026@88!88` 控制)

# 生产服务2 地址：
- ubuntu (2 核 (vCPU) 4 GiB)
- 39.97.58.220
- root
- 密钥：～/.ssh/mbrb-60-202603.pem
- 版本部署目录：`/opt/AgentMate`

### 架构红线
1.  **零环境变量兜底**: LLM API Key 等凭证不再通过 `.env` 或环境变量读取。部署后必须登录超管后台的 `Providers` 面板进行动态配置。
2.  **HTTPS 强依赖**: 考虑到访客名片需要调用 **Web Speech API (麦克风)** 和 **Live2D 渲染**，浏览器严格要求安全上下文。生产环境的 Nginx 必须配置 SSL 证书并对外提供 HTTPS 服务。
3.  **WebSocket (WSS) 代理**: AgentMate 的核心是实时对话与端侧指令下发，Nginx 必须正确配置 `Upgrade` 头以支持 WSS。

---

## 2. 自动化发布流 (Automated Release via `update_version.py`)

为了避免在低配云服务器上执行耗时的 `npm install` 与 `npm run build`，我们引入了以本地编译为主的 `update_version.py` 发布脚本。

### 脚本工作流：
1.  **本地构建前端**: 在本地执行 `npm run build`，并将 `dist` 目录打包。
2.  **本地打包后端**: 调用 `package_project.py` 打包后端 Python 源码及配置。
3.  **远程备份**: 通过 SSH 登录服务器，将现有的 `/opt/AgentMate` 拷贝至备份文件夹，并轮转清理旧备份。
4.  **远程解压与覆写**: 上传 `.zip`，解压覆盖线上代码。
5.  **依赖与迁移**: 在服务器上的 `.venv` 虚拟环境中执行 `pip install -r backend/requirements.txt` 并运行 `alembic upgrade head` 同步 SQLite 表结构。
6.  **配置核对**: 校验 `doc/nginx_agentmate.conf`，若发生变更则自动重载 Nginx。
7.  **服务重启**: 自动重启 `agentmate` Systemd 服务。
8.  **部署后回归测试**: 本地自动触发 `verify_prod_deploy.py` 验证线上环境的健康状态。

### 如何触发发布：
在本地项目根目录（确保已连接 VPN 或处于干净的网络环境）执行：
```bash
python3 update_version.py
```
> **注意**: 如果你使用了 Clash 等网络代理的 Fake-IP 模式，导致 SSH 连接失败 (`Connection closed by remote host`)。可以修改 `update_version.py` 中的 `ssh_args`，加入 `-b 192.168.x.x` 绑定你本地的物理网卡 IP 以绕过代理路由。

---

## 3. 服务器核心配置说明

### 3.1 数据库 (SQLite)
当前架构已彻底转向本地 SQLite（无需额外安装 MySQL），以满足敏捷迭代和小规模多租户隔离。
*   **外键约束**: FastAPI 启动时已通过 SQLAlchemy 强制注入 `PRAGMA foreign_keys=ON`。如果你需要手动登录 SQLite 修改数据，请务必先执行此命令防止产生孤儿记录。
*   **物理路径**: `/opt/AgentMate/backend/agentmate.db`
*   **备份建议**: 你可以直接通过 `cp agentmate.db backup.db` 进行热备份。

### 3.2 Nginx 与 WSS 代理 (Nginx & WebSockets)
参考 `doc/nginx_agentmate.conf`。确保以下关键块存在，以支撑 Web Speech STT、前端路由和实时流：
```nginx
# 支持大文件上传（如 NanoMate、Agent OS 客户端安装包或脚本）
client_max_body_size 1024M; 

# 前端 SPA 路由回退
location /agentMate/ {
    alias /opt/AgentMate/dist/;
    index index.html;
    try_files $uri $uri/ /agentMate/index.html;
}

# 后端 API 及 WebSocket 升级
location /api-agentMate/ {
    proxy_pass http://127.0.0.1:18001;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;    # WSS 必须
    proxy_set_header Connection "upgrade";     # WSS 必须
    proxy_set_header Host $host;
    proxy_read_timeout 300s;                   # 防止 TTS/STT 生成超时断连
}
```

### 3.3 系统守护进程 (Systemd)
后端 Python 服务由 Systemd 接管，配置文件通常位于 `/etc/systemd/system/agentmate.service`：
```ini
[Unit]
Description=AgentMate FastAPI Backend
After=network.target

[Service]
User=root
WorkingDirectory=/opt/AgentMate/backend
Environment="PATH=/opt/AgentMate/.venv/bin"
ExecStart=/opt/AgentMate/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18001
Restart=always

[Install]
WantedBy=multi-user.target
```

### 3.4 模块类型与大文件上传限制 (Module Types and Upload Limits)
系统支持上传多种不同类型的模块包，并通过 Nginx 进行文件大小限制管理：
*   **NanoMate / Agent OS / Bencao Graph 安装包**: 常见格式为 `.zip`, `.exe`, `.dmg` 等。由于这些构建包通常包含了独立运行环境或附加资源，文件往往较大。
*   **自动化脚本 (Script)**: 用于 NanoMate 等端侧设备的控制和启动脚本，系统在上传时会校验文件扩展名，仅允许上传 `.py`, `.sh`, `.bat` 文件。

**上传限制 (1GB 限制)**：
我们在 Nginx 的配置中将 `client_max_body_size` 提升到了 `1024M` (1GB) 以满足未来更大安装包的上传需求。请注意，如果在此服务器前还套用了其他的 WAF、反向代理或 CDN（例如 Cloudflare），需同步修改外部链路的上传大小限制（如 Cloudflare 免费版限制 100MB），否则会导致上传提前被截断。

---

## 4. 常见问题排查 (Troubleshooting)

### Q1: 页面上的麦克风点击后没有反应？
*   **排查 1**: 检查页面地址栏是否为 `https://`。主流浏览器严格禁止在 `http://` 环境下调用 `SpeechRecognition` API。
*   **排查 2**: 检查操作系统或浏览器是否授予了域名麦克风权限。
*   **排查 3**: 如果使用的是非常老的浏览器或未原生开启 Web Speech API 的环境（如部分内置 WebView），前端会弹出 `voiceNotSupported` 多语言报错。

### Q2: 端侧设备 NanoMate 显示离线？
*   **排查**: 检查 MQTT 链路。AgentMate 默认提供基于 WSS 的探测。如果公网证书更新或变更，可能导致基于 WSS (8084 端口) 的自签名证书验证失败。可以在前端使用“诊断 (Diagnose)”工具查看链路断点。

### Q3: 聊天记录丢失或一直在“等待”？
*   **排查**: 这通常是因为 WebSocket (WSS) 超时断开重连，导致历史记录与并发的 TTS 语音回调产生了竞态条件 (Race Condition)。我们已在 Phase 52 中修复了此问题，如果复现，请使用 `journalctl -u agentmate -f -n 100` 查看是否有数据库锁定或 `session_id` 丢失的报错。

### Q4: 忘记超级管理员初始密码？
*   **排查**: 在服务器的 `/opt/AgentMate/backend/.env` 文件中查找 `ADMIN_INITIAL_PASSWORD`，或进入 `/opt/AgentMate/backend` 目录，执行 Python 脚本运行 `from app.utils.security import get_password_hash` 进行强制覆盖更新数据库中的 `password_hash`。

---

## 5. 新环境迁移指南 (From Scratch)
若要在全新的 Ubuntu 机器上从零开始部署：
1. `apt update && apt install -y nginx python3-venv python3-pip unzip`
2. 配置好 Nginx 证书 (申请 Let's Encrypt 或导入已有证书)。
3. 使用本地的 `update_version.py`，它会自动执行 `.venv` 创建、依赖安装、数据库初始化。
4. 手动设置 `/etc/systemd/system/agentmate.service` 并 `systemctl enable agentmate --now`。