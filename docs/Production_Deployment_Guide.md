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
   MQTT_BROKER=<服务器IP>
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
   AGENTMATE_BROKER=<AgentMate_MQTT_IP>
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

## 5. 端到端加密 (E2EE) 验证

AgentMate 和 NanoMate 在首次连接 MQTT Broker 时，会自动执行握手流程并交换 `X25519` 公钥。

**检查验证方法**:
1. **AgentMate 后端日志**: 
   启动后端后，检查日志中是否出现：`Stored public keys for device <device_id>`。
2. **NanoMate 客户端日志**: 
   检查是否打印：`Successfully completed E2EE handshake with AgentMate`。
3. **密钥目录**:
   双方各自所在的运行目录下会自动生成 `.keys` (包含 `id_ed25519` 和 `id_x25519` 对)。在生产环境中务必确保 `.keys` 目录的读写权限被严格限制 (`chmod 700 .keys`)。
