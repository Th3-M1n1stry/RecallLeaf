# 续页 RecallLeaf 0.6.0 · 内部验收候选（未公开发布）

**本包为基于 0.5.0 候选与独立 Surface-Max Windows 实机验收反馈打造的 0.6.0 内部验收候选，尚未公开发布。** 公开版 `v0.4.0-beta`（`a4cccfc`）与 0.5.0 候选均保持原样未改动。建议先使用内置「青杉手账」虚构示例体验；如迁移已有档案，请务必先创建并校验快照，保留原程序目录与备份副本。

## 一、0.5.0 独立实机验收 P1 修复与平台/SDK 兼容

1. **桌面端退出与离线恢复移交的隔离窗口生命周期修复（P1）**
   - 解决 0.5.0 实机验收中发现的实际问题：执行 `request_quit()` + `stop()` 或触发桌面离线恢复移交后，本机服务已停机，但隔离的 Edge/Chrome `--app` 窗口进程仍残留失效空壳。
   - 0.6.0 在 `DesktopAppSession` 新增 `close_app_window()` 并在 `request_quit()`、`stop()` 及 `run_forever()` 恢复移交前严格优先执行：仅关闭续页自身记录的子进程 PID 与严格匹配 `--user-data-dir=<desktop-profile>` + `--recallleaf-session-id` / `--app=` 的隔离窗口（Windows 上优先发送优雅 `WM_CLOSE` 再按 `/PID <own_pid> /T /F` 清理，**严禁使用按镜像名查杀的 `/IM`**），绝不影响用户正在使用的常规 Edge/Chrome 浏览器。
   - 同步修复 `stop()` / `request_quit()` 在 HTTP 服务线程尚未进入 `serve_forever()` 前调用导致 `BaseServer.shutdown()` 死锁的边界问题。
2. **Windows 测试平台与官方 MCP SDK 2.4.1 字段兼容**
   - 修复 `tests/test_recallleaf_050_hardening.py` 在无 `bash` 的标准 Windows 环境报 `FileNotFoundError` 的问题（优雅跳过并保留完整逻辑断言）。
   - 补齐 `tests/test_mcp.py` 对官方 MCP Python SDK v1（`camelCase`，如 `protocolVersion`/`serverInfo`/`structuredContent`）与 v2.4.1+（`snake_case`，如 `protocol_version`/`server_info`/`structured_content`）的双版本兼容，无需手工修改测试副本即可直接实连验证 8 个工具。
3. **版本标识与桌面/用户文档同步对齐**
   - 全面核对并更新入口脚本（`Run-RecallLeaf.py`、`Start-RecallLeaf-Desktop.cmd`、`Start-RecallLeaf-Web.cmd`、`windows_help/welcome.txt`）、根文档（`README.md`、`README.en.md`、`CHANGELOG.md`、`SECURITY.md`、`Windows-START-HERE.txt`、`Windows-使用说明.md`）与 `docs/*.md` 中的旧版本数字，避免桌面文档残留 `0.3.0`/`0.4.0`/`0.5.0`。

## 二、现代暖纸森林绿设计体系与 1366×768 首屏体验重构

1. **按普通人日常意图重构五大顶部空间**
   - **`此刻`（Home）**：1366×768 紧凑宽幅品牌背景横幅（4 套原创自然场景：`青杉晨雾` / `暖纸林影` / `湖畔松风` / `书房纸纹`，支持机主上传 PNG/JPEG/WebP 自定义画幅，经魔数校验与 CSP 隔离）、打开即写的随手记输入区、紧贴首页的实时真实动作与系统状态条（连接状态 / 待审导入 / 备份快照 / 紧急熔断），明确呈现「运行中 / 已连接 / 未连接 / 已暂停 / 失败重试」，绝不伪造成功。
   - **`回忆`（Memories）**：承接检索、快捷筛选标签、时间线回望、长对话连读、全会话搜与固定书签栏。
   - **`档案`（File Library）**：独立文件与资料馆，顶部默认折叠「导入新资料」抽屉释放 1366×768 阅读首屏；展示**五类严格不混算**的明确单位总览（随手记 `条` / 原始附件 `份文件` / 连续会话 `段会话` / 助手整理 `条` / AI 手记 `篇`）；采用左侧索引 + 右侧暖纸吸顶阅读器（`#librarySplit` / `#libraryReader`），支持安全 UTF-8/GB18030 原件内联阅读、二进制原件诚实下载边界，以及「原文 / 修订 / 核验 / 归属」四层审阅视图。
   - **`记忆馆`（Memory Hall）**：整合「助手接入」「授权与换 AI 交接」「AI 独立手记」三大子页，延续 5 层隐私规则与零令牌复制交接。
   - **`设置`（Settings）**：按普通人实际目的划分为 7 个子面板——「外观与阅读」「记录与整理」「AI 与记忆交接」「隐私与授权」「设备与运行」「存储与备份」「高级与帮助」。
2. **自定义宽幅背景与附件内联预览的安全边界**
   - `GET/POST /owner/ui/backdrop` 与 `/owner/ui/backdrop/clear` 仅限已鉴权机主访问，严格校验 PNG/JPEG/WebP 文件魔数与 2 MiB 上限，显式拒绝伪装的 SVG/HTML 载荷，并附带 `X-Content-Type-Options: nosniff` 与 `img-src 'self' blob: data:;` CSP 策略，锁屏时立即释放 `blob:` URL。
   - `GET /owner/attachment/<id>/preview` 仅对机主开放（拒绝未鉴权与 Agent 令牌），文本原件按 128 KiB 安全截断返回纯文本，PDF/图片/DAT 等二进制原件诚实返回 `binary_download_only` 不猜测解析。

## 三、兼容旧版数据库（0.5.0 / v0.4.0-beta / v0.3.0-beta / 0.2.0）

- 数据库结构仍保持 `SCHEMA_VERSION = 8` 与 `journal_mode = DELETE`，零迁移直接打开既有档案库。
- 新增 `ui_hero_scene` 与自定义背景偏好复用既有 `settings` 表，不改动任何用户记录、版本历史、授权、手记或审计事件。
- 升级前建议先创建并校验本机快照，将 0.6.0 解压至独立程序目录后启动。

## 四、实际验证结果与未验证边界

| 验证项 | 结果 | 边界说明 |
| :--- | :--- | :--- |
| 自动回归套件（Linux 无头环境，Python 3.12） | **155 项：154 通过、1 跳过、0 失败**（含 7 项 0.6.0 新增专项测试） | 1 项跳过为 Linux 容器未安装可选官方 `mcp` Python SDK（SDK v1/v2 字段适配单测已通过）。 |
| P1 隔离窗口关闭、恢复移交顺序与 Windows 进程匹配器单测 | **全部通过** | Linux 环境下对子进程终止、`close_app_window()` 优先顺序与 `_parse_isolated_profile_pids_json()`（绝不误杀常规 Edge/零 `/IM`）实测通过；**真实 Windows 1366×768 Edge 窗口关闭仍需实机复验**。 |
| 前端洁净度、DOM ID 完整性与安全载荷审计 | **全部通过** | 零 `innerHTML`、零内联 SVG 标签字面量、零 Base64 内嵌图像、零 `localStorage`、零外链；`tools/audit_public.py` 零告警。 |
| Windows 1366×768 真实 Edge 截图与交互复验 | **尚未在独立 Windows 实机执行** | Linux 沙盒无 Node/Edge/Playwright；可在 Windows 实机运行 `node public_memory/ui/browser-check.cjs [截图目录]` 复验并留存 24 亮色/暗色实拍图。 |
| 原生 `pywebview`、真实外部宿主、Tkinter 恢复 GUI、macOS/Linux GUI 与独立安全专项 | **尚未实证** | 暂不承诺以上环境完成端到端实机验证。 |

## English summary (0.6.0 Internal Candidate — Not Publicly Released)

RecallLeaf 0.6.0 Candidate builds on 0.5.0 Candidate and independent Surface-Max Windows acceptance findings:
1. **Desktop window lifecycle P1 fix**: `request_quit()`, `stop()`, and restore handoff now actively close RecallLeaf's own isolated `--app` browser window/process (`WM_CLOSE` + `/PID <own_pid> /T /F` and isolated `desktop-profile` matching; never `/IM`, never affecting regular browser windows), plus a fix for `BaseServer.shutdown()` deadlock before `serve_forever()` enters.
2. **Platform & MCP SDK 2.4.1 compatibility**: Windows-safe bash launcher test skip (`test_recallleaf_050_hardening.py`) and MCP SDK v1 `camelCase` / v2.4.1+ `snake_case` compatibility (`test_mcp.py`), plus full version alignment across launchers and docs.
3. **Warm-paper forest-green design system & 1366×768 ergonomics**: Five task-oriented spaces (`此刻`, `回忆`, `档案`, `记忆馆`, `设置`), compact panoramic hero with 4 procedural scenes + magic-byte-validated owner PNG/JPEG/WebP backdrop, immediate above-the-fold composer and live status/action rail, default-collapsed import drawer, non-mixed 5-category File Library counts with explicit units, sticky master-detail reader with safe inline text attachment preview, and 7 purpose-grouped Settings panels.

Automated suite: **154 passed, 1 skipped (optional official MCP SDK), 0 failed**. Real-machine Windows Edge rendering/screenshots (`browser-check.cjs`), native WebView, live external MCP hosts, graphical Tkinter restore wizard GUI, macOS/Linux GUI, and independent security audit remain pending verification.
