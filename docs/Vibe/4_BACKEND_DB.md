# 4_BACKEND_DB.md: 数据与后端服务

## 1. 认证与授权 (Authentication)
- 使用 Supabase Auth (邮件/密码登录)。
- 所有的 API 路由和敏感页面必须检查用户的 session 状态。

## 2. 数据库结构 (Database Schema)
**表名：`users`**
- `id` (uuid, primary key)
- `email` (string, unique)
- `created_at` (timestamp)

**表名：`projects`**
- `id` (uuid, primary key)
- `user_id` (uuid, foreign key -> users.id)
- `title` (string)
- `status` (enum: 'active', 'archived')

## 3. 数据安全规则 (RLS - Row Level Security)
- 用户只能读取、修改、删除 `user_id` 等于自己 ID 的数据。绝对不允许越权访问。

## 4. 第三方集成 (Third-Party APIs)
- 支付：Stripe (目前仅实现基础订阅逻辑)。
- 邮件：Resend (用于发送欢迎邮件)。