# 续页（RecallLeaf）公版候选 0.1.8 · 工程接续说明

**0.1.8 公版开发候选（承接 `0.1.7` 独立 Windows 与官方 SDK 实机复验结果，执行不增新功能的收尾修订：跨 Agent 导入冲突隐私零探针隔离、缺会话/渠道来源引用保持独立来源、显式记录级批量确认防自动纳入新增待审记录，以及两处 Windows 测试框架问题修复；尚未正式开源发布；个人版不改名、不修改）。**

## 0.1.8 收尾修订摘要（承接 0.1.7 基线）

| 主题 | 0.1.7 独立复验与审阅发现 | 0.1.8 实际落地 |
|---|---|---|
| **1. 跨 Agent 导入冲突隐私隔离** | Agent 导入撞上未授权既有记录时返回 `409` 与 `conflict_type`/`existing_record_id`，形成跨 Agent 存在/内容探针 | `agent_import_records` 仅拦截单次提交批内自相矛盾（通用 `409 {"error":"import conflict"}`，不露 `details`/`conflict_type`）；与既有库碰撞一律照常落入 `pending_review` 并向 Agent 返回正常 `200`（零存在/内容探针），冲突详情仅私密记录于机主审计 `record.import.conflict` 与 `/owner/state` `source_conflicts`；机主 `/owner/import` 仍保留完整 `409` 与细节 |
| **2. 缺会话/渠道引用保持独立来源** | `_sources_compatible` 将缺失 `source_conversation_ref` 或 `source_channel` 视为通配匹配，可能与带引用记录混拼；前端未传空过滤参数 | `_source_identity` 改为严格四元组精确相等 `(source_name, source_type, source_channel, source_conversation_ref)`；`/owner/thread` 分区严格独立，界面来源切换器始终携带完整四键（空值显式传空串）并标注「未标渠道」「未标会话引用」 |
| **3. 显式记录级批量确认** | 「全部确认」等批量动作若使用 `all_pending=true` 且并发新到待审记录，可能将机主未看过的记录自动纳入确认 | 前端全部批量确认入口一律改传显式 `record_ids` + `expected_versions`；后端拒绝无 `expected_versions` 的 `all_pending=true`（返 `400`），且任何未列入 `expected_versions` 的并发新到待审记录一律保留 `pending_review` 并写入 `unreviewed_ids`、`partial=true` |
| **4. Windows `016` 锁句柄清理顺序** | `test_recallleaf_016.py` 在 `with tempfile.TemporaryDirectory` 内使用 `addCleanup(srv.server_close)`，目录先删除导致 Windows 锁句柄报 `PermissionError` | 改为在 `with TemporaryDirectory` 作用域内显式 `try ... finally: shutdown -> thread.join(timeout=2) -> server_close`，并在 `setUp` 统一有序释放后再清理临时目录 |
| **5. Windows `017` 命令参数解析** | `server.py` 手拼引号及测试端 `shlex.split(..., posix=False)` 在 Windows 上保留字面外层双引号导致测试子进程启动失败（真实命令本身成功） | `server.py` Windows 分支改用标准库 `subprocess.list2cmdline`；`test_recallleaf_017.py` 引入符合 Windows CRT 规则的 `_split_cli_command`，并在 `test_recallleaf_018.py` 验证空格、嵌套引号与尾部反斜杠无损往返 |

> 0.1.4–0.1.7 已实机验证通过的全部基线（五项旧快照回退阻断、80 次正交最小权限调用、网关审计持久化、跨源同 `thread_key` 隔离、三轴诚实原件核验、Windows 独占回环端口、响应头注入防线、源码向导、`browser-check.cjs` 钩子与零浏览器存储）全部完整保留。

## 独立实机已确认证据与 0.1.8 复测清单

- **独立实机已确认通过（0.1.4 / 0.1.6 / 0.1.7 实机记录）**：
  - **0.1.7 独立 Windows/SDK 复验**：五项旧快照回退阻断全部实际通过，最小权限 80 次调用全部通过，网关审计主要缺口已修；原样 101 项 99 通过，仅 2 项测试框架错误（均已在 0.1.8 修正，真实恢复命令实际已成功）。
  - **0.1.6 独立实测**：安装空库、两端官方 SDK、Edge 8 组 / 20 视窗、批量审阅、预设、正常原件核验与本地撤权 `403` 审计 `+1` 通过。
  - **0.1.4 真实宿主实测**：Codex（GPT-6.1 Terra low）单次 `memory_brief` 与撤回 `403` 通过；WorkBuddy 5.12.3（Hy4.1 Flash）完成 7 次真实 MCP 调用与撤回阻断通过。
- **0.1.8 本地自动化回归已覆盖**：全量 105 项 Python 标准库单元测试（含 `tests/test_recallleaf_018.py` 新增 4 项全面覆盖 5 项收尾修订；1 项可选官方 `mcp` Python SDK 集成测试因沙盒未装第三方 SDK 跳过）、`start-recallleaf.sh` 语法检查、前端零存储与 DOM 钩子静态校验、`tools/audit_public.py` 净室扫描（`alerts: []`）。
- **0.1.8 Windows / Edge / 官方 SDK 实机复核清单**：
  1. 在 Windows 本机直接原样运行 `python -B -m unittest discover -s tests -v`，确认 105/105（含可选官方 `mcp` SDK 集成测试）全绿且零锁句柄清理或参数解析错误。
  2. 运行 Edge `browser-check.cjs` 并人工抽查两处界面微调：待核对队列同源冲突提示徽标、连续会话弹窗切换「未标会话引用 / 未标渠道」独立来源按钮，确认无布局溢出与控制台报错。
  3. 后续拓展新生态宿主（Google Antigravity、DeepSeek Harness、ChatGPT Custom MCP 远程网关）时，按 `docs/integrations.md` 开展真实账号端到端验证。


