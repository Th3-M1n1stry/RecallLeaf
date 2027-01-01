# RecallLeaf 0.6.1 Beta · 公开发布

本次独立 Windows/Edge 验收通过。完整结果与未验证边界以 [README](README.md) 为准。下文保留 Lab 候选阶段的原始开发记录；其中‘尚待实机验证’描述的是当时状态，不是当前发布结论。

---

# 续页 RecallLeaf 0.6.1 · 收尾修订候选（未公开发布）

**本包为基于 0.6.0 独立 Windows 实机验收与 Dots 审图反馈打造的 0.6.1 内部验收候选，尚未公开发布。** 公开版 `v0.4.0-beta`（`a4cccfc`）、0.5.0 候选与 0.6.0 候选均保持原样未改动。本次为精准收尾修订，不改 0.6.0 已获认可的森林绿暖纸视觉方向、五空间信息架构或滚动/导航高亮行为。

## 本次 0.6.1 收尾修订内容（4 项定向修复）

1. **零 CSP 内联样式拦截（不放宽严苛 CSP）**：
   - 严格保留原有 HTTP CSP 策略（`default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`），**不引入 `'unsafe-inline'`**。
   - 移除 `public_memory/ui/index.html` 中全部 26 处静态内联 `style="..."` 属性，以及 `public_memory/ui/app.js` 中 2 处动态 `.style.*` 写入（书签打开按钮间距与隐私预设按钮栏对齐），全部改由 `public_memory/ui/style.css` 语义化样式类承载。
   - 加固自定义用户背景图（`<img id="heroCustomImg">` + `.hero.has-custom-backdrop` 对比度渐变遮罩，覆盖包括素纸模式在内的全部场景），并升级 `public_memory/ui/browser-check.cjs` 同时监听控制台 CSP 错误与 DOM `securitypolicyviolation` 事件，端到端检验自定义 PNG 背景上传、渲染与清除全程 0 条 CSP 报错。

2. **档案卡始终显式展示原附件真实文件名**：
   - 修复 `public_memory/ui/app.js` 中 `libraryRowNode()` 在记录同时包含正文摘要与原件附件时仅显示标题/摘要、未显式展示真实文件名的问题；现在凡带原件附件的档案卡均通过 `.file-row-file` 清晰展示 `原件：<真实文件名> · <大小>`（如 `original.dat`、`sample.md`），首页近期卡片徽章也同步呈现附件文件名。
   - 同步更新 `public_memory/ui/browser-check.cjs` 断言 `.file-row-file` 中真实附件文件名可见。

3. **Windows 无 `PYTHONUTF8=1` 下的中文 CLI 输出编码修复**：
   - 在 `public_memory/snapshot.py`、`server.py`、`desktop.py`、`gateway.py`、`restore_gui.py`、`Restore_RecallLeaf.py` 与 `Run-RecallLeaf.py` 的 CLI 入口安全调用 `sys.stdout` / `sys.stderr.reconfigure(encoding="utf-8", errors="replace")`（不影响 `mcp.py` 二进制 JSON-RPC 帧协议与单元测试 `io.StringIO` 重定向），同步为历史测试中的 `subprocess.run` 补齐显式 `encoding="utf-8"`。
   - 修复 Windows 默认代码页（GBK/CP936）未设置 `PYTHONUTF8=1` 时运行 `test_recallleaf_030_ux.py` 中文输出解码失败的问题。

4. **桌面 HTTP 服务与测试清理生命周期去竞态（消除 `WinError 10038`）**：
   - 在 `MemoryHTTPServer` 中内置 `_serving_active`、`_serving_started` 与 `_serving_done` 状态追踪，`DesktopAppSession.request_quit()` / `stop()` 统一识别已启动的 `serve_forever()` 循环，先 `shutdown()` 并等待循环退出，再执行 `server_close()`；未进入 `serve_forever()` 时保持非阻塞，绝不死锁。
   - 新增 `DesktopAppSession.start_http_thread()` 供 `run_forever()` 与测试复用，并修正 `tests/test_recallleaf_040_desktop.py`（5 项）与 `tests/test_recallleaf_050_hardening.py`（1 项）共 6 项桌面测试的线程清理生命周期，彻底消除 Windows teardown `WinError 10038`，同时保留 0.6.0 已实测通过的隔离窗口退出与恢复移交正常运行时行为。

## 兼容与升级说明

- **数据库零迁移兼容**：沿用 `schema v8` 与 `journal_mode = DELETE`，与 `0.2.0` / `0.3.0` / `0.4.0` / `0.5.0` / `0.6.0` 本机档案完全兼容；离线快照恢复继续保持零令牌复活与自动留存回退前保护备份。
- **保留 0.6.0 已实证能力**：独立隔离 Edge 窗口退出与恢复移交 `1 → 0`（保留用户常规 Edge）、官方 MCP Python SDK 2.4.1 原样通过、五空间任务架构与森林绿暖纸视觉保持不变。

## 0.6.1 实测状态与未在沙盒验证项

| 验证项目 | 0.6.1 沙盒结果 | 说明 |
| --- | --- | --- |
| 公版洁净度与防泄漏审计（`tools/audit_public.py`） | 119 文件、**0 告警** | 全部为虚构示例与公版白名单文件。 |
| 无头自动化回归（Linux Python 3.12） | **160 项：159 通过、1 跳过、0 失败**（含 5 项 0.6.1 新增专项测试） | 1 项跳过为容器未安装可选官方 `mcp` Python SDK；含无 `PYTHONUTF8` + `LC_ALL=C` 子进程 UTF-8 回归与直接 `serve_forever()` 停机零线程异常回归。 |
| `0.5.0 → 0.6.1` 与 `0.6.0 → 0.6.1` 零迁移升级与离线回退 | 实测通过 | 升级零迁移、回退后旧令牌 `403` 零复活、自定义 PNG 背景与严苛 CSP 均实测通过。 |
| **尚未在本沙盒实测（待 Windows 实机验收）** | **未运行** | 沙盒未安装 Node/Edge，需在 Windows 实机运行 `node public_memory/ui/browser-check.cjs` 验证 0 条 Edge CSP 报错与自定义背景显示、在不设 `PYTHONUTF8=1` 下原样跑通全部 Windows 单测与零 `WinError 10038`；可选原生 WebView、真实外部宿主、Tkinter 图形恢复 GUI、macOS/Linux GUI 与独立安全专项仍未实证。 |

---

## English summary (0.6.1 Polish Candidate — Not Publicly Released)

RecallLeaf 0.6.1 Candidate is a focused polish release built on 0.6.0 independent Windows/Edge acceptance feedback without redesigning the approved forest-green warm-paper UI or relaxing CSP:

1. **Zero CSP inline-style violations (`style-src 'self'` intact)**: Replaced all 26 static `style="..."` attributes in `index.html` and 2 dynamic `.style.*` mutations in `app.js` with external classes in `style.css`, reinforced custom backdrop contrast styling, and upgraded `browser-check.cjs` to enforce zero console + DOM `securitypolicyviolation` events across custom PNG backdrop upload/render/clear.
2. **Always-visible attachment filenames**: Archive cards (`.file-row-file`) and home recent cards now always display the real attachment filename (`original.dat`, `sample.md`) even when a summary/body is present, with matching `browser-check.cjs` assertions.
3. **Windows UTF-8 CLI stdio without `PYTHONUTF8=1`**: Safely reconfigured `stdout`/`stderr` to UTF-8 in CLI entrypoints (`snapshot.py`, `server.py`, `desktop.py`, `gateway.py`, `restore_gui.py`, `Restore_RecallLeaf.py`, `Run-RecallLeaf.py`) without altering `mcp.py` binary stdio framing, and added explicit UTF-8 decoding to subprocess tests.
4. **Race-free HTTP teardown lifecycle (eliminates Windows `WinError 10038`)**: Added serving-state events (`_serving_active`, `_serving_started`, `_serving_done`) on `MemoryHTTPServer`, managed `DesktopAppSession.start_http_thread()`, and synchronized shutdown-before-close in `DesktopAppSession.stop()`, updating the 6 desktop tests while preserving normal runtime behavior and zero deadlock when `serve_forever()` was never started.
