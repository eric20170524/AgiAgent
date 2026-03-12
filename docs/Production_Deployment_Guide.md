# AgentMate & NanoMate 生产环境部署指南

本文档提供了在生产环境中部署 AgentMate (云端控制台) 和 NanoMate (边缘侧智能体) 的详细步骤。该系统通过 MQTT 协议进行端到端加密 (E2EE) 通讯，支持跨网络环境的高效协作。

---

## 1. 架构概览

- **AgentMate (云端)**
  - **前端 (Web UI)**: React + Vite, 编译后为静态资源。
  - **后端 (API & WebSocket)**: FastAPI + Uvicorn + SQLAlchemy。
  - **基础设施**:
    - **数据库**: MySQL 8.0+
    - **消息代理**: EMQX 或 Mosquitto (MQTT 5.0)
- **NanoMate (边缘/本地侧)**
  - **运行时**: Python 3.12+ 守护进程。
  - **部署形式**: Docker 容器 (推荐) 或 原生运行。

---

## 2. 基础设施部署

### 2.1 MQTT Broker (以 EMQX 为例)

为确保设备稳定长连接，推荐部署 EMQX。

1. **拉取并运行 EMQX**:
   ```bash
   docker run -d --name emqx -p 1883:1883 -p 8083:8083 -p 8084:8084 -p 8883:8883 -p 18083:18083 emqx/emqx:5.0
   ```
2. **安全配置**:
   - 访问 `http://<服务器IP>:18083` (默认账号: `admin`, 密码: `public`)。
   - 在控制台中配置客户端认证 (推荐基于用户名/密码)。
   - (可选) 配置 SSL/TLS 证书以启用端口 `8883` 的加密传输。

### 2.2 MySQL 数据库

1. **部署 MySQL**:
   ```bash
   docker run -d --name agentmate-db -e MYSQL_ROOT_PASSWORD=your_root_pwd -e MYSQL_DATABASE=agentmate -p 3306:3306 mysql:8.0
   ```

---

## 3. AgentMate 部署

### 3.1 后端 API 服务

1. **准备环境**:
   ```bash
   cd AgentMate/backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **配置文件 (`.env`)**:
   在 `backend` 目录下创建 `.env` 文件：
   ```ini
   DATABASE_URL=mysql+mysqlconnector://root:your_root_pwd@<服务器IP>:3306/agentmate
   MQTT_BROKER=www.chuangyi.chat  # 推荐：可使用此公共 Broker 或你的私有服务器 IP
   MQTT_PORT=1883
   GEMINI_API_KEY=your_gemini_api_key
   # ELEVENLABS_API_KEY=optional_elevenlabs_key
   ```

3. **初始化密钥对与数据库**:
   首次启动时，后端会自动在项目下生成 `.keys` 文件夹用于 E2EE 通讯，并初始化数据库表。

4. **使用 Gunicorn/Uvicorn 启动 (生产推荐)**:
   ```bash
   pip install gunicorn
   gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8888 --daemon
   ```

### 3.2 前端 Web 部署

1. **编译静态文件**:
   ```bash
   cd AgentMate
   npm install
   npm run build
   ```
   编译后会生成 `dist` 目录。

2. **配置 Nginx**:
   ```nginx
   server {
       listen 80;
       server_name yourdomain.com;

       # 静态文件托管
       location / {
           root /path/to/AgentMate/dist;
           index index.html index.htm;
           try_files $uri $uri/ /index.html;
       }

       # 后端 API 代理
       location /api/ {
           proxy_pass http://127.0.0.1:8888;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
       }

       # WebSocket 代理
       location /ws {
           proxy_pass http://127.0.0.1:8888;
           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection "upgrade";
           proxy_set_header Host $host;
       }
   }
   ```
3. 重启 Nginx：`sudo systemctl restart nginx`

---

## 4. NanoMate 部署

NanoMate 是运行在目标机器上的智能体守护进程。

### 4.1 使用 Docker 部署 (推荐)

1. **准备目录**:
   将 `NanoMate` 文件夹上传至目标机器。
   ```bash
   cd NanoMate
   ```

2. **配置文件**:
   在宿主机创建工作空间并修改 `nanobot/config/agentmate.yaml` 或直接使用 `.env` 注入环境变量：
   ```ini
   AGENTMATE_BROKER=www.chuangyi.chat
   AGENTMATE_PORT=1883
   AGENTMATE_USER_ID=your_user_id
   # 开启 TLS
   # AGENTMATE_USE_TLS=true
   # AGENTMATE_PORT=8883
   ```

3. **启动容器**:
   ```bash
   docker-compose up -d nanobot-gateway
   ```

### 4.2 本地原生部署 (基于 uv)

如果需要在本地宿主机执行更底层的脚本和命令：

1. **安装依赖 (基于 uv)**:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   cd NanoMate
   uv sync
   ```

2. **启动 NanoMate 守护进程**:
   ```bash
   # 配置好相应的环境变量后
   python -m nanobot gateway &
   ```

---

## 5. NanoMate 管理面板部署 (Web & Backend)

NanoMate 提供了一个可选的本地 Web 管理面板，用于通过图形界面配置通道 (Channels)、管理定时任务 (Cron) 以及查看实时日志。管理面板采用前后端分离架构开发，但在生产环境中，**为了简化部署，后端 API 服务会直接统一托管前端的静态编译产物**。

### 5.1 编译前端 Web 产物

在启动后端服务之前，需要先编译前端项目：

1. **编译静态文件**:
   ```bash
   cd NanoMate/web
   npm install
   npm run build
   ```
   编译成功后，会在 `NanoMate/web` 下生成 `dist` 目录。后端服务在启动时会自动检测该目录。

### 5.2 启动后端服务 (含 Web 托管)

1. **准备环境**:
   ```bash
   cd NanoMate/backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **启动服务**:
   ```bash
   # 默认运行在 8000 端口
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   生产环境中建议使用 `systemd` 或 `supervisor` 等工具保持后台运行。启动后，直接访问 `http://<服务器IP>:8000` 即可使用 NanoMate 管理面板（所有 `/api/*` 请求会被路由至后端，其余请求将自动返回 Web 界面）。

---

## 6. 网关 (Gateway) 与 守护进程 (Daemon) 的关系分析

在 NanoMate 的上下文中，这两个术语经常交替使用，但其职责有所侧重：

- **NanoMate 网关 (Gateway)**: 指通过 `nanobot gateway` 启动的进程。它是智能体的**核心守护进程**。
  - **职责**: 维持与 Telegram/Discord/Mochat 等外部通道的长连接，监听消息，分发任务。
  - **运行状态**: 必须常驻运行，否则智能体无法接收外部指令。
- **NanoMate 管理后端 (Admin Backend)**: 指 `NanoMate/backend` 提供的 FastAPI 服务。
  - **职责**: 充当控制塔。它通过 Web UI 接收指令，并负责启动、停止或重启 `nanobot gateway` 子进程，同时提供配置修改界面。
- **分析总结**:
  - **启动网关 = 启动守护进程**：是的，`nanobot gateway` 本质上就是 NanoMate 的业务守护进程。
  - **管理建议**：在生产环境中，你可以选择直接用 `systemd` 管理 `nanobot gateway`（追求极简），也可以通过管理面板运行（追求易用）。若使用管理面板，请确保管理后端进程本身先被 `systemd` 等工具保护。

---

## 7. 端到端加密 (E2EE) 验证

AgentMate 和 NanoMate 在首次连接 MQTT Broker 时，会自动执行握手流程并交换 `X25519` 公钥。

**检查验证方法**:
1. **AgentMate 后端日志**: 
   启动后端后，检查日志中是否出现：`Stored public keys for device <device_id>`。
2. **NanoMate 客户端日志**: 
   检查是否打印：`Successfully completed E2EE handshake with AgentMate`。
3. **密钥目录**:
   双方各自所在的运行目录下会自动生成 `.keys` (包含 `id_ed25519` 和 `id_x25519` 对)。在生产环境中务必确保 `.keys` 目录的读写权限被严格限制 (`chmod 700 .keys`)。
