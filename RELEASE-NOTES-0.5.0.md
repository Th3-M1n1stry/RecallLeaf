# 续页 RecallLeaf 0.5.0 · 内部验收候选（未公开发布）

**本包为基于公开版 `v0.4.0-beta`（`a4cccfc`）深度评审与工程加固后的 0.5.0 内部验收候选，尚未公开发布。** 建议先使用内置「青杉手账」虚构示例体验；如迁移已有档案，请务必先创建并校验快照，保留原程序目录与副本。

## 为什么做 0.5.0？（聚焦 6 项高影响改进，不堆砌功能）

在 `v0.4.0-beta` 完成桌面窗口、托盘、拖放预览与书签基础上，0.5.0 针对普通用户长期使用、长档案检索规模化、跨 Agent 连续记忆与端到端隐私控制做了六项直击痛点的底层加固：

1. **安全启动一次性换票（Launch Ticket）与会话隔离**
   - 桌面端与轻量网页启动 URL 改用 `#ticket=<short-lived-single-use>`（默认 30 秒 TTL，单次消费即作废），不再把长效机主会话令牌直接暴露在命令行参数、进程列表或浏览器历史记录中。
   - 新增同源校验的 `POST /owner/session/redeem` 交换接口并写入持久化审计日志（`owner.session.redeem`），同时保留原有直连 `#<owner_token>` 兼容性（不破坏既有浏览器验收契约）。
2. **Agent 手记四通道隔离补齐与云端网关资源清理**
   - 补齐 `agent_list_notes` / `agent_read_note` 在本地 API（`local_read`）、MCP HTTP（`mcp_share`）与独立云端网关（`cloud_analysis`）上的 `allowed_channels` 强制校验；跨通道越权读取直接拒绝并记录 `channel_denied` 审计事件。
   - 补齐独立云端网关 `CloudAgentGatewayServer.server_close()` 的资源清理守卫，避免停机残留连接状态。
3. **长档案与高规则密度检索性能重构（零迁移、兼容 v0.4.0 / v0.3.0 数据库）**
   - 保持 `SCHEMA_VERSION = 8` 与 `journal_mode = DELETE`（避免 Windows 离线恢复的 `-wal`/`-shm` 句柄锁冲突），在建库与开库阶段幂等补建 10 个核心二级索引（`records`、`grants`、`record_privacy_overrides`、`note_grants`、`agent_notes`、`audit`），彻底消除线程读取与待审列表的全表扫描与临时 B-tree 排序。
   - 消除 `search()`、`read()`、`startup_brief()`、`preview_agent_search()` 在开启拒绝规则时的 N+1 逐条 SQL 查询；消除 `/owner/state` 刷新时的重复全表加载；为桌面托盘新增零正文加载的 `quick_counts()`。
   - 在 1,500 条虚构长档案 / 500 条授权的同机对比基准中，结果与 `v0.4.0-beta` 100% 一致，其中规则过滤检索提速 **2.12x–2.67x**、助手视角预览提速 **2.71x**、`/owner/state` 提速 **2.26x**（491.45 ms → 217.73 ms）、托盘计数提速 **19.0x**（88.26 ms → 4.64 ms）。
4. **长档案阅读器与大规模列表日常体验修复**
   - **真正跨页的全会话检索**：`GET /owner/thread` 新增 `q` 参数与工具栏「全会话搜 / 清除」，不再只能过滤当前页 20 条记录。
   - **书签自动翻页定位**：点击固定书签或从会话目录打开含书签的长会话时，后端 `jump_to_bookmark=1` 自动定位到书签所在页并滚动高亮。
   - **修复跨源同 `thread_key` 分页分母错误**：前端分页总数改用 `matched_count` / `total_in_source`，避免多来源合并显示虚高页数。
   - **前端档案列表窗口化分页 + 120ms 搜索防抖**：默认每页渲染 40 条并提供「加载更多」，避免上千条记录时页面卡顿。
5. **跨 AI 交接（Switch-AI）安全加固与可选交接手记继承**
   - 交接预览与落盘均按目标助手的通道集合执行完整 5 层隐私规则（含全局/目录/标签/关键词拒绝规则与单条例外），防止仅限本机的私密记录在交接给云端助手时被绕过。
   - 源助手下拉框过滤已撤权助手；新增可选「同时交接相关 AI 手记」（`include_notes=true`），纳入源助手已获准的手记以及源助手撰写的 `handoff` 交接手记，严格受 `preview_id` 锁定，且不复制令牌或内部反思手记。
6. **跨平台修复与零配置连接诊断**
   - 新增 `python3 -m public_memory.mcp --probe`（以及接入向导指引），提供退出码 `0`（通过）/ `2`（配置错误）/ `3`（本地服务未运行）/ `4`（凭据被拒或熔断暂停）/ `5`（限流），输出绝不回显令牌，帮助用户在接入 Codex / Claude Desktop / Cursor 前先秒级定位连接问题。
   - 修复 `start-recallleaf.sh` 在 macOS 默认 Bash 3.2 + `set -u` 下无参启动报 `ARGS[@]: unbound variable` 的崩溃。
   - 解除 `PystrayTrayBackend` 在 `sys.platform == "darwin"` 上被 Linux `DISPLAY` 检测误拦截的限制；为 POSIX 桌面浏览器独立配置目录补齐 `0o700` 权限与 4 秒重复启动防抖。

## 兼容旧版数据库（v0.4.0-beta / v0.3.0-beta / v0.2.0）

- 数据库结构仍为 `schema v8`，无需数据迁移。首次以 0.5.0 打开已有数据库时，会幂等补建 10 个二级索引，不改动任何用户原文、版本、授权、手记或审计记录。
- 升级前仍建议先在旧版「隐私控制台 → 本机备份快照与安全回退」创建并校验快照，退出旧服务后将 0.5.0 解压至独立目录。

## 实际验证结果与未验证边界

| 验证项 | 结果 | 边界说明 |
| :--- | :--- | :--- |
| 自动回归套件（Linux 无头环境，Python 3.12） | **147 项：146 通过、1 跳过、0 失败**（含 12 项 0.5.0 新增专项测试） | 1 项跳过为环境未安装可选官方 `mcp` Python SDK。 |
| 1,500 条虚构长档案对比基准 & `EXPLAIN QUERY PLAN` | 5 组查询命中数与 `v0.4.0-beta` 100% 一致；4 项核心查询全部消除全表扫描 | 基准数据为合成中文长文本（15 卷 × 100 回），运行于单机 Linux 容器。 |
| 公版洁净度与防泄漏审计（`tools/audit_public.py`） | 全量文本/白名单/二进制/敏感模式扫描通过 | 打包审计不替代独立安全红队复测。 |
| Windows 实机桌面窗口 / Win32 托盘 / Edge 网页 / Tkinter 恢复向导 | **尚未在独立 Windows 实机执行 0.5.0 复验** | 依赖作者在独立 Windows 机器复跑桌面与 Edge 专项。 |
| 真实外部宿主（Codex / Claude Desktop / Cursor / WorkBuddy）实测 | **尚未执行** | 当前仅完成本机 `--probe` 与 stdio/HTTP 协议回归测试。 |
| macOS / Linux 图形桌面与可选 `pywebview` / `pystray` 实测 | **尚未执行** | 当前仅验证 Bash 3.2 语法、空数组展开与 `darwin` 平台逻辑单元测试。 |

## English summary (0.5.0 Internal Candidate — Not Publicly Released)

RecallLeaf 0.5.0 Candidate builds directly on published `v0.4.0-beta` (`a4cccfc`) with six targeted, non-bloat improvements:
1. Short-lived, single-use launch tickets (`#ticket=`) via `POST /owner/session/redeem` (keeping direct `#<owner_token>` compatibility).
2. Full `allowed_channels` enforcement for Agent Notes across local API, MCP HTTP, and Cloud Gateway (`channel_denied` auditing).
3. Zero-migration `SCHEMA_VERSION=8` scaling overhaul: 10 idempotent secondary indexes (`journal_mode=DELETE` preserved), N+1 protection query elimination, single-scan `/owner/state`, and body-free `quick_counts()` for the tray (2.1x–2.7x faster rule-filtered search/preview, 2.26x faster `/owner/state`, 19.0x faster tray counts at 1,500 records with 100% result parity).
4. Whole-thread cross-page search (`q`), automatic bookmark page jumping (`jump_to_bookmark=1`), cross-source pagination denominator fix, and 40-item windowed archive pagination with 120 ms debounced search.
5. Switch-AI handoff upgraded to full 5-tier protection checks across target channels, active-only source picker, and opt-in `include_notes` handoff bound to `preview_id`.
6. Live MCP connectivity diagnostic (`python3 -m public_memory.mcp --probe`), macOS Bash 3.2 `set -u` empty-args launcher fix, macOS `pystray` unblocking, and POSIX `0o700` desktop profile permissions.

Automated suite: **146 passed, 1 skipped (optional official MCP SDK), 0 failed**. Real-machine Windows/macOS/Linux GUI, Edge/Playwright UI, live Codex/external host integration, and independent security audit remain pending independent verification.
