# NanoMate 发布与部署优化经验总结 (Windows / macOS / Linux)

## 1. 问题背景
在目标机器上运行一键启动脚本（`start_win.bat` 或 `start_mac.sh`）时，依赖安装阶段容易出现构建错误：
- **错误现象**：Windows 下报 `FileNotFoundError: [WinError 2]`，macOS/Linux 下报 `subprocess-exited-with-error` 或 `metadata-generation-failed`。
- **根本原因**：项目包含部分需要底层 C/C++ 编译的依赖（如 `matrix` 扩展底层的 `python-olm`，或者早期的 `paho-mqtt` 等包）。这要求目标机器必须安装有完整的编译工具链（Windows 的 MSVC，macOS 的 Xcode Command Line Tools，Linux 的 `make`/`gcc`）。大多数普通用户的环境并不具备这些开发工具。

## 2. 解决思路演进

### 阶段一：容错处理 (Graceful Failure)
- **方案**：修改启动脚本，将 `uv sync --all-extras` 分解为核心同步和可选同步。如果 `matrix` 等扩展安装失败，则跳过并提示用户。
- **评价**：虽然程序能跑起来，但用户无法使用完整功能，且报错日志仍然存在，不够优雅。

### 阶段二：离线二进制打包 (Offline Wheels Packaging) - **最终方案**
- **方案**：在开发者（打包机）环境提前将所有依赖强制编译为二进制 Wheel 文件（`.whl`），并随安装包分发。
- **核心操作**：
    1. **打包时收集与编译**：
       - *注意：不要使用 `pip download`，因为它可能会下载源码包（`.tar.gz`），导致在目标机器上依然需要编译环境。*
       - **正确命令**：使用 `pip wheel . --wheel-dir dist/packages`。该命令会在打包机上完成“最难”的编译步骤，强制将所有依赖（包括其子依赖）转化为目标平台的二进制 `.whl` 包。
       - **补充构建工具**：为了防止极端情况，显式下载基础构建工具 `pip download setuptools hatchling uv --dest dist/packages`。
    2. **运行时离线安装**：修改启动脚本，使用 `uv pip install --no-index --find-links packages .` 指令。
- **评价**：彻底解决了目标机器需要编译工具的问题，实现了“解压即用”的绿色化部署。离线安装 100+ 个依赖的耗时通常在毫秒级别。

## 3. 核心技术要点

### 3.1 `uv` 的离线安装能力
- `--find-links <dir>`：告诉安装程序优先在指定目录下寻找已经下载或编译好的包。
- `--no-index`：禁止从 PyPI 联网查找，确保完全使用本地预置的包，这在内网环境或弱网环境下非常有用。

### 3.2 跨环境兼容性与平台对齐
- **Python 版本对齐**：由于 Wheel 文件（特别是包含 C 扩展的）通常与 Python 版本强相关，打包时使用的 Python 版本（如 3.11）必须与目标机器运行时的 Python 版本严格一致。
- **架构对齐**：在 macOS ARM64 (M系列芯片) 上 `pip wheel` 生成的二进制包**仅适用**于 macOS ARM64。因此：
  - Windows 版本必须在 Windows 机器上打包。
  - macOS 版本必须在对应架构的 Mac 上打包（或者在打包机上配置复杂的交叉编译工具链，但通常不推荐）。

### 3.3 macOS 特有优化 (安全拦截规避)
- **隔离属性清理**：macOS 的 Gatekeeper 会对从网络下载解压后的 `.app` 或脚本附加 `com.apple.quarantine` 扩展属性，这会导致后台进程被静默拦截。
- **解决方案**：在 `start_mac.sh` 解压后，立即执行 `xattr -cr "$TARGET_DIR" >/dev/null 2>&1 || true` 清理整个工作区的隔离属性，确保 `uvicorn` 和 `nanobot` 后台进程能够顺利启动。

## 4. 经验总结与最佳实践
1. **开发者编译，用户使用**：不要假设用户的机器上有任何开发环境。所有需要编译的依赖（C 扩展、Rust 扩展等）都应该在打包阶段转化为二进制格式（Wheel）。
2. **预置依赖缓存**：对于复杂的 Agent 项目，依赖项多且杂，将依赖缓存（Packages）随源码一同打包虽然会增加几十 MB 的体积，但能极大提升用户启动的成功率和体验。
3. **分层启动逻辑**：
    - **第一优先级**：从本地目录离线安装（最快、最稳，避免网络波动和编译错误）。
    - **第二优先级**：如果本地安装失败，再尝试联网同步（`uv sync` 作为备份 fallback）。
4. **日志可见性与进程管理**：
    - 将启动过程中的每一个关键步骤（如 `uv pip install`）的输出重定向到统一的 `startup.log`，是快速定位生产环境问题的关键。
    - Shell 脚本中使用 `nohup ... &` 启动后台服务时，务必注意主脚本退出可能引发的进程连带关闭问题，需配合正确的 `trap` 和 `wait` 逻辑。

---
*文档更新日期：2026年3月26日*
