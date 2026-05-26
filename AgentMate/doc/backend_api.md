# AgentMate Backend API 接口清单

本文档列出了后端项目的 API 接口定义，包含入参和出参的详细示例。后端严格使用 `snake_case` 命名规范。前端请求传入的 `camelCase` 将会被中间件或模型自动处理为 `snake_case`。

## 基础配置
- **Base URL:** `/api-agentMate/v1`
- **认证方式:** `Authorization: Bearer <token>`
- **Content-Type:** `application/json` (除登录和文件上传外)

---

## 1. 认证 (Auth)

### 登录 (Login)
- **方法:** `POST`
- **端点:** `/auth/login`
- **入参:** `application/x-www-form-urlencoded`
  ```text
  username=user@example.com&password=yourpassword
  ```
- **出参:**
  ```json
  {
    "access_token": "eyJhbG...",
    "token_type": "bearer"
  }
  ```

### 注册 (Register)
- **方法:** `POST`
- **端点:** `/auth/register`
- **入参:**
  ```json
  {
    "email": "user@example.com",
    "phone": "13800138000",
    "password": "yourpassword",
    "full_name": "John Doe"
  }
  ```
- **出参:**
  ```json
  {
    "access_token": "eyJhbG...",
    "token_type": "bearer",
    "user": {
      "id": "u123",
      "email": "user@example.com",
      "full_name": "John Doe",
      "role": "user"
    }
  }
  ```

### 获取当前用户信息 (Get Me)
- **方法:** `GET`
- **端点:** `/auth/me`
- **出参:**
  ```json
  {
    "id": "u123",
    "email": "user@example.com",
    "full_name": "John Doe",
    "role": "user",
    "is_active": true,
    "created_at": "2023-10-27T10:00:00"
  }
  ```

---

## 2. 智能体管理 (Agents)

### 获取所有智能体
- **方法:** `GET`
- **端点:** `/agents`
- **出参:**
  ```json
  [
    {
      "id": "a123",
      "name": "My Agent",
      "description": "Assistant",
      "system_instruction": "You are a helpful assistant.",
      "avatar_id": "av1",
      "voice_id": "v1",
      "greeting": "Hello!",
      "suggested_questions": ["Who are you?"],
      "is_active": true,
      "creator_name": "John Doe",
      "linked_nanomate_ids": ["n1"],
      "created_at": "2023-10-27T10:00:00",
      "updated_at": "2023-10-27T10:00:00"
    }
  ]
  ```

### 创建智能体
- **方法:** `POST`
- **端点:** `/agents`
- **入参:**
  ```json
  {
    "name": "New Agent",
    "description": "Desc",
    "system_instruction": "Instruction",
    "avatar_id": "av1",
    "voice_id": "v1",
    "greeting": "Hi!",
    "suggested_questions": ["Q1"],
    "linked_nanomate_ids": []
  }
  ```
- **出参:** 同“获取所有智能体”中的单个对象。

### 更新智能体
- **方法:** `PUT`
- **端点:** `/agents/{id}`
- **入参:** `Partial<AgentConfig>` (同创建，均为可选字段)
- **出参:** 更新后的智能体对象。

### 删除智能体
- **方法:** `DELETE`
- **端点:** `/agents/{id}`
- **出参:** `null` (无内容)

---

## 3. 形象管理 (Avatars)

### 获取形象列表
- **方法:** `GET`
- **端点:** `/avatars`
- **查询参数:** `type`, `style`, `gender`, `search`, `tags`
- **出参:**
  ```json
  [
    {
      "id": "av1",
      "name": "Sunny",
      "image_url": "https://...",
      "model_url": "https://...",
      "type": "live2d",
      "style": "Anime",
      "gender": "Female",
      "tags": ["Cute"]
    }
  ]
  ```

---

## 4. 音色管理 (Voices)

### 获取音色列表
- **方法:** `GET`
- **端点:** `/voices`
- **查询参数:** `language`, `gender`, `style`, `search`
- **出参:**
  ```json
  [
    {
      "id": "v1",
      "name": "Alice",
      "tags": ["Sweet"],
      "gender": "Female",
      "language": "en",
      "preview_url": "https://..."
    }
  ]
  ```

### 提交声音克隆任务
- **方法:** `POST`
- **端点:** `/voice-clones`
- **入参:** `multipart/form-data` (file, name, gender, language)
- **出参:**
  ```json
  {
    "id": "task123",
    "status": "processing",
    "progress": 50,
    "name": "Cloned Voice"
  }
  ```

---

## 5. NanoMate 设备管理

### 获取设备列表
- **方法:** `GET`
- **端点:** `/nanomates`
- **出参:**
  ```json
  [
    {
      "id": "n1",
      "device_name": "My Device",
      "status": "online",
      "tags": ["Living Room"],
      "pairing_status": "paired"
    }
  ]
  ```

---

## 6. 聊天与收件箱 (Chats & Inbox)

### 获取收件箱 (待处理会话)
- **方法:** `GET`
- **端点:** `/chats/inbox`
- **查询参数:** `status` (可选: `active`, `needs_attention`, `resolved`, `all`)
- **出参:**
  ```json
  [
    {
      "id": "s123",
      "agent_id": "a1",
      "agent_name": "Agent A",
      "status": "needs_attention",
      "attention_reason": "leave_message",
      "human_takeover": false,
      "visitor": { "id": "v1", "name": "Visitor 1" },
      "last_message": "Hello, I want to leave a message.",
      "has_leave_message": true,
      "updated_at": "2023-10-27T10:00:00"
    }
  ]
  ```

### 回复会话并接管 (Human Takeover)
- **方法:** `POST`
- **端点:** `/chats/inbox/{session_id}/reply`
- **入参:**
  ```json
  {
    "content": "Hello, I am the owner. How can I help you?"
  }
  ```
- **出参:**
  ```json
  {
    "message": "Reply sent and human takeover activated"
  }
  ```

---

## 7. WebSocket 实时交互

### 端点
`ws://<host>/api-agentMate/v1/agent/ws/{agent_id}?token={token}`

### 消息格式 (JSON)

#### 客户端发送 (Client -> Server)
- **Ping:** `{"event": "ping"}`
- **访客输入:**
  ```json
  {
    "event": "visitor_input",
    "payload": {
      "content": "Hello",
      "intent_override": null
    },
    "session_id": "s123",
    "history": []
  }
  ```

#### 服务端响应 (Server -> Client)
- **Pong:** `{"event": "pong"}`
- **智能体响应:**
  ```json
  {
    "status": "speaking",
    "text": "Hi there! I am your digital assistant.",
    "audio": "base64_audio_data...",
    "emotion": "happy",
    "action": null,
    "payload": {}
  }
  ```