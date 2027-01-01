0.6.1 Beta public release / 0.6.1 Beta 公开版：独立 Windows 与 Edge 验收已完成，当前状态见 README；以下保留候选阶段的技术说明及历史测试边界。

# 续页 RecallLeaf 0.6.1 桌面端与共享网页架构说明

续页（RecallLeaf）0.6.1 在 0.6.0 已通过实机验收的**森林绿暖纸五空间界面与隔离窗口闭环关闭**基础上，完成四项精准收尾修订：严格保持 `style-src 'self'` CSP 零内联样式拦截、档案卡始终显式展示原附件真实文件名、Windows 无 `PYTHONUTF8=1` 下 UTF-8 CLI 输出，以及无竞态 HTTP 停机生命周期（消除测试 teardown `WinError 10038`）。桌面端与轻量网页版**共用同一份本地 SQLite 档案库（`schema v8` 零迁移兼容）、同一套本地服务、同一套暖纸森林绿界面与安全边界**，Windows-Light 不捆绑 Python、DLL 或 Electron 运行时，用户需提供 Python 3.11+ 或按官方运行时准备指南操作。

---

## 一、设计原则与技术路线

- **零强制第三方运行时依赖**：核心仍然仅依赖 Python 3.11+ 标准库。
- **独立图形窗口三级自适配与精准关闭（0.6.0 实机验证、0.6.1 停服加固）**（`public_memory/desktop.py`）：
  1. 若使用已安装可选依赖 `pywebview` 的 Python 环境（例如 `pip install "recallleaf[desktop]"` 后运行 `python -m recallleaf.desktop`），设计上优先尝试原生 WebView2 / WebKit 独立窗口；隔离源码启动脚本不加载全局第三方包，默认使用浏览器窗口。此可选原生方案尚未独立实测；
  2. 否则在 Windows / macOS / Linux 上优先使用系统自带 Edge / Chrome 的 `--app=...` 独立应用窗口模式（隔离 `desktop-profile` 数据目录、独立窗口标题与森林绿图标）；
  3. 若本机未找到支持 `--app` 的浏览器，平滑回退到默认浏览器轻量网页模式。
  4. **隔离窗口退出与无竞态服务停机闭环**：执行 `request_quit()`、`stop()` 或触发桌面离线恢复移交时，先主动调用 `close_app_window()` 精准关闭续页自有隔离窗口（Windows 优先 `WM_CLOSE` + `/PID <own_pid> /T /F` 与精确 `desktop-profile` 匹配，**绝不使用 `/IM`**，绝不干扰用户常规 Edge/Chrome）；同时通过 `MemoryHTTPServer` 内置服务状态事件（`_serving_active` / `_serving_done`）确保 `stop()` 先完成 `shutdown()` 并等待 `serve_forever()` 退出后再执行 `server_close()`，既避免预启动 `stop()` 死锁，也消除 Windows teardown `WinError 10038`。
- **原生系统托盘**（`public_memory/desktop_tray.py`）：
  - Windows 下使用纯标准库 `ctypes` 调用 Win32 `Shell_NotifyIconW`，无需额外安装包；
  - 托盘右键菜单提供：**打开续页窗口**、**在浏览器中同步打开网页版**、**紧急熔断切换**、**一键创建安全快照**、**打开本机档案文件夹**、**安全退出续页**。
- **单实例防冲突与安全换票唤醒**：
  - 启动时在数据目录生成（POSIX 权限 `0600`；Windows 遵循本机目录权限）的 `.recallleaf-desktop-<port>.json` 实例锁文件，内置随机 `wake_nonce`；启动与唤醒 URL 使用 30 秒单次 `#ticket=` 换票（`POST /owner/session/redeem`），不在进程命令行暴露长效机主令牌；
  - 再次双击桌面图标或把文件拖到桌面图标上时，自动向已运行实例发送携带 `wake_nonce` 的本机唤醒请求（`POST /desktop/wake`），在 Windows 上已开启独立应用窗口时优先复用，而非再开一扇窗。
- **纯标准库动态生成森林绿图标**（`public_memory/desktop_icon.py`）：
  - 源码仓库继续保持零二进制文件；首次启动或创建桌面快捷方式时在本机数据目录生成 `recallleaf.ico`，并通过 `/favicon.ico` 同步提供给窗口和网页标签页。

---

## 二、启动方式一览

| 场景 | Windows | macOS / Linux |
| :--- | :--- | :--- |
| **日常桌面端（推荐）** | 双击 `Start-RecallLeaf-Desktop.cmd`（或运行 `Create-Desktop-Shortcut.cmd` 生成桌面图标） | `./start-recallleaf.sh --desktop` 或 `python3 -m recallleaf.desktop` |
| **轻量浏览器网页版** | 双击 `Start-RecallLeaf-Web.cmd` 或 `Start-RecallLeaf.cmd` | `./start-recallleaf.sh --web` 或 `python3 -m recallleaf` |
| **离线安全恢复向导** | 先退出续页，再双击 `Restore-RecallLeaf.cmd`（支持 Tkinter 图形向导，自动回退终端交互） | 先退出续页，再运行 `python3 Restore_RecallLeaf.py` |

> 桌面端顶栏与「设置 → 设备与运行」提供以下入口：「在浏览器同步打开网页版」「打开本机档案文件夹」「关闭窗口行为（最小化到托盘 / 直接安全退出）」及「安全退出桌面端」。桌面端已运行时应使用其网页入口，避免另启一个共享同档案的进程。

---

## 三、日常体验演进（0.4.0 → 0.6.1）

1. **首次安装与启动**：保留 Python 3.11+ 检测与官方嵌入运行时准备助手；支持 `Start-RecallLeaf-Desktop.cmd`、`Start-RecallLeaf-Web.cmd` 与 `Create-Desktop-Shortcut.cmd`（带森林绿图标的桌面快捷方式）。
2. **托盘、退出与零残留关闭**：默认关闭桌面窗口时最小化到系统托盘（保持本机 AI 记忆桥在线），可在「设置 → 设备与运行」随时改为「直接安全退出」；执行安全退出或移交恢复时主动关闭续页自有隔离窗口，不留失效空壳（0.6.0 已在 Windows 真 Edge 实测两次 `1→0`）。
3. **首屏优先与按需展开通用导入**：在「档案」顶部默认折叠「导入新资料」抽屉释放 1366×768 阅读首屏；展开后支持单份预览或多份批量确认，坚持**由用户自己的 AI 助手识别整理**，原件、本人事实与 AI 手记严格分离。
4. **五类不混算、真实文件名与暖纸双栏阅读**：顶部明确分列随手记（`条`）、原始附件（`份文件`）、连续会话（`段会话`）、助手整理（`条`）与 AI 手记（`篇`）；档案卡始终显式显示真实原附件文件名（`.file-row-file`），右侧吸顶暖纸阅读器支持 UTF-8/GB18030 原件安全内联预览，长对话支持跨页全会话搜索、目录跳转、大字号与固定书签直达。
5. **备份与离线安全恢复**：快照列表支持行内完整性校验；桌面端恢复移交会先校验快照、关闭续页隔离窗口并释放数据库锁，再移交独立恢复向导，底层始终调用 `public_memory/snapshot.py restore --archive-id ... --yes`，绝不复活已撤销旧令牌或旧授权。
6. **跨 Agent 记忆交接（记忆馆）**：在「记忆馆 → 授权与交接」支持先预览再一键复用旧助手有效摘要与可选交接手记到新助手，受 5 层隐私规则拦截且**绝不复制令牌**。
7. **按目的归类的设置与零 CSP 报错**：在「设置 → 隐私与授权」内置「助手视角透视镜」、四通道统计、场景预设与一键紧急熔断；所有页面与动态样式统一经外部样式表承载，严苛 CSP（`style-src 'self'`）不放宽。

---

## 四、0.6.1 实测覆盖与未验证声明（请务必阅读）

- **无头自动化回归（Linux，Python 3.12）**：160 项自动测试中 **159 通过、1 项可选官方 MCP Python SDK 跳过、0 失败**（含 5 项 0.6.1 新增专项测试：零静态/动态内联样式与严苛 CSP、档案卡真实附件文件名契约、直接与托管 `serve_forever()` 停服零线程异常与防死锁、无 `PYTHONUTF8=1` 且 `LC_ALL=C` 下 UTF-8 CLI 输出）。
- **0.6.0 独立 Windows 实机基线**：已完成真实 Edge 隔离窗口退出与恢复移交两次 `1→0`（常规 Edge 保留）、官方 MCP SDK 2.4.1 原样通过、0.5→0.6 离线升级/快照恢复/降回 0.5 与 Dots 审图。
- **0.6.1 待实机复验与未验证边界**：Windows 真实 Edge 端到端 0 CSP 报错与自定义背景渲染（`node public_memory/ui/browser-check.cjs`）、Windows 不设 `PYTHONUTF8=1` 原样 160 项单测与零 `WinError 10038`、可选原生 `pywebview`、真实第三方 Agent 宿主（WorkBuddy / Codex / Antigravity / DeepSeek Harness）端到端实测、Tkinter 图形恢复向导 GUI、macOS/Linux 图形桌面环境及独立安全专项检查。

0.6.1 仍为内部验收候选，请先使用独立档案、虚构记录或低敏感资料试用。保留旧版本和独立备份，不要将候选版作为私人资料的唯一副本。
