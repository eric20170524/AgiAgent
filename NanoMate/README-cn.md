# NanoMate 扩展说明

## “核心库依赖化 + 插件化扩展”
本项目以 `nanobot_core` 作为核心运行库，并将精选技能统一收敛到 `NanoMate/nanobot_core/nanobot/skills`，减少运行时动态挂载和路径补丁带来的复杂度。

* 首次拉取代码后，请确保初始化所有子模块：
  ```bash
  git submodule update --init --recursive
  ```
* 运行方式：
    * 使用命令行时，请改用 `./run_nanomate.py [原nanobot命令]`（例如
      `./run_nanomate.py run`）。
    * 后端服务直接运行 `python backend/main.py` 即可。

## 🛠️ 扩展与技能 (Skills) 集成

NanoMate 现在从两个稳定位置加载技能：

- 工作空间技能：`<workspace>/skills`
- 内置精选技能：`NanoMate/nanobot_core/nanobot/skills`

原先来自 `openclaw-master-skills` 的精选技能已经合并进内置技能目录，不再需要 Git Submodule 或启动时动态挂载。

### 如何添加与修复技能库

若您需要添加项目专属技能，请放入当前工作空间的 `skills/` 目录；若需要维护随 NanoMate 分发的内置技能，请直接修改 `NanoMate/nanobot_core/nanobot/skills/<skill-name>`。

### 如何更新技能库

内置技能随代码仓库一起版本化。更新精选技能时，将新的 skill 目录合并到 `NanoMate/nanobot_core/nanobot/skills`，并保留已有同名内置技能的行为兼容性。

### 架构说明

技能加载逻辑已经原生收敛到 `nanobot.agent.skills.SkillsLoader`：先加载工作空间技能，再加载内置技能，最后加载显式注册的额外技能目录。

这种设计避免了外部子模块、软链接和启动时猴子补丁，让打包和本地调试路径更直观。

---

⏺ 当前技能来源：
  - 工作空间技能：`<workspace>/skills`
  - 内置精选技能：`NanoMate/nanobot_core/nanobot/skills`


---

   1. 新增依赖： 执行了 uv add google-auth。
   2. 环境同步： 执行了 uv sync 将其注入到了 NanoMate 的 .venv 虚拟环境中。

  ⚠️ 关于接下来如何配置 Vertex AI 的说明：

  解决 ImportError 之后，如果您想通过 Vertex AI 通道调用模型，因为 Vertex AI 采取的是强绑定的 IAM 鉴权，而不是单纯地传一个字符串 Key，您有以下两种合法的使用路径：

  路径 A：基于本地开发者凭证 (推荐，无需配置文件)
  如果您在本地电脑上安装了 gcloud 命令行工具，您只需要在终端执行一次：
   1 gcloud auth application-default login --project=gen-lang-client-0889712773
  登录后，系统会在本地生成默认凭据。随后在我们的 UI 面板上的 Vertex AI 厂商里：
   - Vertex Project ID: 填入您的 GCP 项目名称（例如 my-genai-project）
   - Vertex Location: 填入区域（例如 global）

  然后无需任何密钥，底层会自动拉取刚才登录的身份为您提供模型请求服务。

  路径 B：基于服务账号密钥 (Service Account JSON)
  如果您想直接提供鉴权文件，您需要导出服务账号的 JSON 文件，然后在启动 NanoMate 前，设置全局环境变量将其指向该文件：

   1 export VERTEXAI_CREDENTIALS="/path/to/your/service_account.json"
   2 uv run python run_nanomate.py gateway
  此时底层的 LiteLLM 将不再尝试去读取 ADC，而是直接使用这个文件对应的身份！

  第一步：拿到正确的 Project ID
  请登录您的 Google Cloud Platform 控制台。在左上角选择您的项目，查看并复制那个唯一且不可更改的 项目 ID (Project ID)（它通常包含数字后缀，例如 my-genai-project-123456，而不只是 vertex-1）。

  第二步：重新绑定有配额 (Quota) 的本地凭证
  在终端运行这条带 --project 参数的命令，强制将您的凭证与那个具体的计费项目绑定（这一步能消灭那个 UserWarning）：

   1 # 把 YOUR_PROJECT_ID 替换为您在第一步复制的真实项目 ID
   2 gcloud auth application-default login --project=gen-lang-client-0889712773
  执行后会在浏览器弹窗让您授权，授权成功后终端会提示凭据已保存。

  第三步：确保在 GCP 后台启用了 API
  在您的 GCP 控制台顶部搜索框搜索 Vertex AI API，点击进入，如果看到一个蓝色的【启用】(Enable) 按钮，请点击它。（如果已经是“管理”状态说明已启用）。

  第四步：在 NanoMate 中更新配置
  在 NanoMate 的 Web UI 面板中：
   1. 点击底部的 Settings (设置) -> Providers
   2. 选择 Vertex AI
   3. 在 Vertex Project ID 栏，填入您在第一步获取的真实项目 ID（替换掉 vertex-1）。
   4. 在 Vertex Location 栏，确保填的是模型所在的区域（如 global）。

                                                                                                                                                                                                                                                                                                                   
 
