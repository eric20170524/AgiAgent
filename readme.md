# AgiAgent 工作区说明

这个仓库是 NanoMate / Agent-OS / 本草图谱等项目的聚合工作区。各子项目有自己的 README，根目录主要放统一启动、发布构建和跨项目集成脚本。

## 主要目录

- `NanoMate/`：NanoMate 主应用代码、后端、前端和 nanobot 核心。
- `agent-os/`：Agent-OS 后端、worker、配置和包定义。
- `agent-os-web/`：Agent-OS 前端工程，构建产物会被打进 NanoMate 发布包。
- `bencao-graph/`：本草知识图谱服务。
- `release_build/`：macOS/Linux 发布构建产物目录。
- `dist/`、`logs/`：运行或构建过程中产生的本地输出。

## 根目录发布脚本

- `build_nanomate.py`：NanoMate macOS/Linux 发布包入口；传 `--platform win` 时会转交给 Windows 构建脚本。
- `build_nanomate_win.py`：NanoMate Windows 发布包入口。
- `build_release_common.py`：发布构建公共辅助模块，不是直接运行的入口脚本。

### build_release_common.py 是干什么用的？

`build_release_common.py` 把 macOS/Linux 和 Windows 发布构建里重复的 Agent-OS 集成逻辑抽出来，供 `build_nanomate.py` 和 `build_nanomate_win.py` 共同调用。

它主要做两件事：

1. `copy_agent_os_bundle(...)`
   - 将根目录 `agent-os/` 中的 `backend`、`config`、`packages`、`workers` 等目录复制到 NanoMate 发布包的 `agent-os/` 目录。
   - 复制 `agent-os/uv.lock`、`agent-os/README.md`。
   - 修补 `agent-os/pyproject.toml` 里的本地路径依赖，使发布包内的 Agent-OS 能指向包内的 NanoMate 根目录。
   - 如果 `agent-os-web/dist` 不存在，会尝试构建 Agent-OS 前端，然后把前端 dist 一起打包进去。

2. `append_agent_os_requirements(...)`
   - 使用 `uv export` 导出 Agent-OS 的依赖。
   - 将这些依赖追加到 NanoMate 发布构建生成的 `requirements.txt` 中。
   - 这样发布包的离线 wheel 缓存会同时包含 NanoMate 和 Agent-OS 需要的 Python 依赖。

简而言之：`build_release_common.py` 是“把 Agent-OS 正确塞进 NanoMate 发布包”的共享工具层，避免 Mac 和 Windows 构建脚本各写一份重复逻辑。

## 常用构建命令

macOS/Linux：

```bash
python3 build_nanomate.py
```

Windows：

```bash
python build_nanomate_win.py
```

或从统一入口指定平台：

```bash
python3 build_nanomate.py --platform mac
python3 build_nanomate.py --platform win
```

构建过程中会安装/检查 `uv`、导出依赖、构建前端、生成 `.ai` 发布包，并生成对应平台的一键启动脚本。
