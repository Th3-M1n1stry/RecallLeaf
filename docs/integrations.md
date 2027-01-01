0.6.1 Beta public release / 0.6.1 Beta 公开版：独立 Windows 与 Edge 验收已完成，当前状态见 README；以下保留候选阶段的技术说明及历史测试边界。

# 续页（RecallLeaf）Agent 生态接入与发布边界

> **0.6.1 内部验收候选当前状态：**已完成无头自动回归（159 通过 / 1 跳过 / 0 失败）、零 CSP 内联样式修订、原件文件名显式展示、Windows UTF-8 CLI 输出与无竞态停服生命周期修复（0.6.0 实机已验证官方 MCP Python SDK 2.4.1 原样通过与隔离窗口关闭）；真实 Codex / WorkBuddy / Antigravity / DeepSeek Harness 外部宿主实测与独立安全专项尚未完成。详见 [0.6.1 修订说明](../RELEASE-NOTES-0.6.1.md)。下文的旧版历史记录按其所标版本阅读，不代表 0.6.1 已通过外部宿主实机认证。

> **0.4.0 BETA 历史状态：**最终整包未完成完整独立验收，本版 Codex、WorkBuddy 等外部宿主与剩余安全专项尚未验收。Windows 单项已实测内容和限制见[0.4.0 说明](../RELEASE-NOTES-0.4.0.md)。下文的旧版证据不代表本版通过。


> **0.3.0 公测状态：**WorkBuddy 一次真实授权搜索已通过；Codex 本轮未验证通过，桌面测试未完成，剩余安全专项未完成。下面的历史矩阵按其所标版本阅读，不是 0.3.0 通过证明。详见[公测说明](../RELEASE-NOTES-0.3.0.md)。

> 适用范围：续页 / RecallLeaf 公版候选 0.1.8（在 `0.1.7` 独立 Windows 与官方 SDK 实机复验基础上完成不增新功能的收尾修订：跨 Agent 导入冲突隐私零探针隔离、缺会话/渠道来源引用保持独立来源、显式记录级批量确认防自动纳入新增待审记录，向下兼容 0.1.1–0.1.7 数据文件）。它是独立、用户拥有的本地优先长期记忆与陪伴层，不是另一个模型或通用 Agent 平台。本文件中的平台适配示例默认不安装、不启用；不包含真实凭据、真实档案或平台账户。核验日期：2026-12-30。

## 1. 产品定位与 0.1.8 闭环边界

四条核心能力：

1. **人生档案与通用导入边界**：由持有者管理、整理和回看自己的记录，支持事件时间 `occurred_at`、事实/感悟/助手推断分层、时间线回望、严格四元组跨源隔离的连续会话连读（`continuity` + 缺口提示 + 缺会话/渠道引用独立隔离）、三轴诚实出处核验（`bytes_status` / `quote_status` / `locator_status` + 跨库 `sha256_portable`）、显式记录级乐观并发批量审阅队列（不自动纳入并发新增待审记录）与「一键去授权摘要」。各平台聊天记录及 MD/TXT/DAT 等文件的识别、解析、整理均由用户自己的 Agent 完成；续页只提供 `original`/`text`/`records` 通用导入、内置可复制的标准 JSON 示例、原件字节存档、来源追溯、严格幂等冲突、Agent 侧零探针隐私冲突隔离（与既有库碰撞仅对机主审计与 `/owner/state` 可见，机主侧导入仍完整提示 `409`）、已撤回批次防重放、`pending_review` 批量审阅与批次撤销。
2. **双层记忆节奏（启动简报 + 按需检索）**：借鉴 QQ Bridge 的轻量启动简报（`memory_brief`：偏好、近期、进行中事项与在具备 `notes_read` 作用域时可见的显式交接手记，严格受字符与条数预算约束）与 Muse 的按需长期检索（`memory_search` + `memory_read`），由 Agent 自主决定何时检索与何时提交整理结果；机主可在「记忆桥 → 检查视角与试搜」中零审计污染地亲自核对简报与检索命中，并通过快捷预设芯片低摩擦设置槽位与 TTL。
3. **可追溯、可授权的 Agent 自主手记**：已开启 `can_write_notes` 的 Agent 可撰写与修订独立于用户事实的手记（`unsaid` / `reflection` / `suggestion` / `open_question` / `handoff`），绑定不可伪造作者身份、完整版本历史（含逐行 diff 审阅）与本地风险扫描；默认仅作者与机主可见，经机主按版本显式授权（`note_grants`，界面自动排除原作者）后才可跨 Agent 交接；修订、撤回或机主归档均自动失效旧交接，机主亦可将手记显式载入「随手记」草稿（默认标为 `agent_inferred`）。
4. **隐私控制台、安全离线回退与云端 Agent 防护**：每 Agent 独立凭据、信任域隔离（`local_stdio` / `cloud_llm` / `cloud_remote`）、正交最小权限短时令牌（`rl_st_...`：`brief` / `read` / `import` / `notes_read` / `notes_write`）、物理隔离的云端网关（`recallleaf.gateway`）+ 外部 OAuth/BFF 代理 HS256 JWT 验签、每 Agent 限流、出站风险扫描、按助手筛选授权、本地/网关响应头注入防护、全链路拒绝与预检审计持久化、按 `archive_id` 隔离且不复活已撤销授权的离线安全回退、以及全局 Kill Switch。

## 2. 统一接入契约（0.1.8）

- **本机服务**：只绑定 `127.0.0.1`（默认 `http://127.0.0.1:8765`，Windows 下启用 `SO_EXCLUSIVEADDRUSE` 独占回环端口，端口冲突或 `10013` 友好退出），持有进程级数据库服务锁（`DatabaseServiceLock`），由 `python -m public_memory` 或 `python -m recallleaf` 启动（Windows 双击 `Start-RecallLeaf.cmd`，macOS/Linux 运行 `./start-recallleaf.sh`；误关浏览器后在启动终端输入 `o` + 回车即可重开本机管理页）。
- **本机快照与安全离线回退**：`python -m public_memory.snapshot list|create|verify|restore <id> --archive-id <archive-id> --yes`（等价 `recallleaf.snapshot` / `recallleaf-snapshot`）。快照按 `<db_dir>/snapshots/<archive_id>/` 隔离并受严格清单 v2 校验；回退强制离线独占执行，绝不复活已吊销的令牌、授权或写入开关，并继承当前 `kill_switch=1`；机主可在管理台按需调用 `GET /owner/snapshots/restore-command?id=...` 复制当前库的精确回退命令（Windows 使用 `subprocess.list2cmdline` 转义；`/owner/state` 仍零私有路径泄露）。
- **本机 MCP stdio 适配器**：源码直接运行时可直接调用绝对路径 `python /path/to/public_memory/mcp.py`（纯标准库、不依赖工作目录与 `pip install`，支持 `--check` 自检）；安装后或指定 `cwd` 时可使用 `python -m public_memory.mcp`（等价 `python -m recallleaf.mcp`）。统一上报 `serverInfo.name = "recallleaf-public-memory"`，读取 `RECALLLEAF_API_URL` 与 `RECALLLEAF_AGENT_TOKEN`（向下兼容 `MNEMOSYNE_*`）。管理台「记忆桥 → 连接配置」向导可按当前实际运行端口与源码/已安装模式一键生成各平台配置片段（不含明文令牌）。
- **本地大文件导入助手**：`python -m public_memory.import_client --mode original "example.dat"`（等价 `recallleaf.import_client`），让原始字节不经模型上下文直接入库。
- **物理隔离云端网关（opt-in）**：`python -m recallleaf.gateway`，持有进程级数据库服务锁，支持 Streamable HTTP MCP（`/mcp`，`2024-11-05` 至 `2026-07-28` 与 `server/discover`）、RFC 9728 发现、短时正交作用域令牌与可选外部 HS256 JWT 验签（`--jwt-hs256-secret-file`）；零 `/owner/*` 路由，强制 `cloud_remote` 信任域，所有 `401`/预检拒绝均持久化审计，响应头受静态白名单与字符集双重防线保护。
- **Agent HTTP 接口（`Authorization: Bearer <token-or-jwt>`）**：
  - `GET /v1/memory/brief?max_items=5&max_chars=2400&include_notes=1`：需 `brief` 作用域（`read`-only 令牌拒绝并记录 `scope_denied`）；仅当同时具备 `notes_read` 作用域时才返回 `handoff_notes`；无效/撤销令牌返回 `403` 且持久化 `denied` 审计事件。
  - `GET /v1/memory/search?q=<query>&limit=<limit>&brief_slot=<optional>`：需 `read` 作用域，按需检索已授权节录（支持精确短语及多关键词 AND 匹配）。
  - `GET /v1/memory/item/{id}`：需 `read` 作用域，读取单条有效授权节录。
  - `POST /v1/memory/import`：需 `can_import` 与 `import` 作用域（云端网关还需 `allow_remote_import`），支持 `original` / `text` / `records` 与 `idempotency_key`（同键同内容回放；同键不同内容、已撤销批次重放、或单次批内自相矛盾返回通用 `409`；与既有库碰撞一律静默落入 `pending_review` 并向 Agent 返回普通 `200`，仅对机主私密审计与提示，不构成跨 Agent 探测探针）。
  - `GET /v1/notes?scope=all|mine|shared&note_type=...&q=...&limit=...` & `GET /v1/notes/item/{id}`：需 `notes_read` 作用域（`read`-only 令牌拒绝并记录 `scope_denied`），列举或读取自己的手记与经机主授权交接的他方手记。
  - `POST /v1/notes` & `POST /v1/notes/edit`：需 `can_write_notes` 与 `notes_write` 作用域（云端网关还需 `allow_remote_notes`），撰写新自主手记（支持严格 `idempotency_key` 冲突检测）或凭 `expected_version` 修订自己的手记。
- **8 个受限 MCP 工具**：
  - 只读（`readOnlyHint: true`）：`memory_brief`（需 `brief`，交接手记另需 `notes_read`）、`memory_search`（需 `read`）、`memory_read`（需 `read`）、`note_list`（需 `notes_read`）、`note_read`（需 `notes_read`）
  - 写入（`readOnlyHint: false`，需独立权限闸门与作用域）：`memory_import`（需 `import`）、`note_write`（需 `notes_write`）、`note_edit`（需 `notes_write`）

### 安全与信任边界

1. 每个 Agent 独立凭据；云端与远程会话优先使用短时正交作用域会话令牌（`rl_st_...`）或外部 OAuth/BFF 代理签发的短时 HS256 JWT，避免长期主令牌暴露。
2. 即使本机运行 stdio MCP，宿主仍可能将工具输入输出发送给云端模型并留存日志；授权前需在隐私控制台核对摘要与风险扫描结果。
3. 撤回、吊销、版本变更、归档与 Kill Switch 仅阻断未来请求，**无法召回此前已传输给云端模型的文本**；本地 SQLite 审计可查但不等于不可抵赖；规则扫描与 `YYYY-MM` 时间桶仅降低风险，不保证绝对匿名。
4. 严禁将包含 `/owner/*` 的主进程（`public_memory.server` / `recallleaf`）暴露给公网或反向代理。

## 3. 平台接入矩阵（0.1.8）

状态定义：“契约测试”表示本仓自动化测试与合成夹具通过；“资料核实”仅表示官方第一方文档具备该接口；“实机验证通过”表示已完成独立实机验证；“待宿主实测”表示尚未完成真实宿主端到端实测。

| 目标平台 | 0.1.8 可选接入方式 | 示例文件 / 向导 | 证据状态与限制 |
|---|---|---|---|
| Generic MCP | 本机 stdio（绝对脚本 `public_memory/mcp.py` 或 `-m public_memory.mcp`）与无状态 Streamable HTTP（`/mcp`），暴露 8 个受限工具 | [generic](../adapters/generic/README.md) + 界面向导 | **实机官方 SDK 验证通过（0.1.4/0.1.6/0.1.7 最小权限 80 次调用通过）+ 0.1.8 全量自动化回归通过**：0.1.8 补齐跨 Agent 导入冲突零探针隐私隔离 |
| Codex / 本机编码 Agent | 本机 stdio（`config.toml.example`，源码模式自动带 `cwd`）与远程 Streamable HTTP（`remote-http.toml.example`） | [codex](../adapters/codex/README.md) + 界面向导 | **单次实机验证通过（0.1.4）**：Codex GPT-6.1 Terra low 实测单次 `memory_brief` 读取获准虚构标记成功，撤回后返回 `403`；源码向导自动填入 `cwd` |
| WorkBuddy | 本机 stdio（`mcp.json.example`，源码模式绝对入口 `public_memory/mcp.py`，不含明文令牌）与开放平台 Token 连接器参考 | [workbuddy](../adapters/workbuddy/README.md) + 界面向导 | **完整实机流程通过（0.1.4）**：WorkBuddy 5.12.3（Hy4.1 Flash）实测完成 **7 次真实 MCP 调用**（`memory_brief`×1、`memory_search`×1、`memory_read`×2、`note_write`/`note_edit`→v2/`note_read` 各 1），获准内容可读、未授权哨兵未出现；撤回后同一任务访问被拒（`Requested memory is unavailable`），同令牌独立 HTTP 返回 `403` |
| Google Antigravity | 本机 stdio（`mcp_config.json.example`，源码模式绝对入口）与远程 `serverUrl`（`remote-mcp_config.json.example`） | [antigravity](../adapters/antigravity/README.md) + 界面向导 | 资料核实（官方确认 `serverUrl` 且兼容 `url`；本地支持 CIMD，Remote Agent 需预注册/DCR）；真实宿主连通与外部 OAuth 代理仍**待宿主实测** |
| DeepSeek Harness | 本机 stdio overlay（`memory.cordis.yml.example`）与 `streamable-http` overlay（`memory-http.cordis.yml.example`） | [deepseek-harness](../adapters/deepseek-harness/README.md) + 界面向导 | 资料核实（官方已有 `mcp-memory` 指南与 `dsh web --patch`）；本仓 overlay 在真实 `dsh` 宿主运行仍**待宿主实测** |
| ChatGPT | 路径 A：普通网页手动粘贴简报/节录 + Agent 整理 V1 JSON 手动导入；路径 B：Custom MCP 连接隔离网关 + 外部 OAuth/HS256 JWT 代理（`remote-mcp-checklist.md`） | [chatgpt](../adapters/chatgpt/README.md) | 资料核实（普通网页不直连回环地址，Custom MCP 受套餐/工作区/HTTPS+OAuth 约束）；端到端真实账号实测仍**待宿主实测** |

共享薄 Skill（[recallleaf-memory/SKILL.md](../adapters/shared/recallleaf-memory/SKILL.md)）指导 Agent 按“启动简报 → 按需检索 → 自主手记 → 授权后通用导入”的节奏协作。

## 4. 宿主实机验收清单

| 测试项 | 期望结果 | 状态 |
|---|---|---|
| 初次连通与工具发现 | `serverInfo.name == "recallleaf-public-memory"`，仅暴露 8 个受限工具（5 只读 + 3 权限受控写入），无任何 `/owner/*` 入口；源码向导开箱即用无需手补 `cwd` | 官方 SDK、Codex 与 WorkBuddy 均已实机连通；0.1.8 本地全量回归通过 |
| 轻量启动简报（`memory_brief`） | 需 `brief` 作用域；返回受 `max_chars` 预算约束的偏好/近期/进行中（仅含 `notes_read` 时附交接手记）；无效/撤回令牌返回 `403` 且持久化 `denied` 审计 | Codex、WorkBuddy 与 0.1.7 最小权限 80 次实测均通过 |
| 按需检索与单条读取 | 仅需 `read` 作用域；Agent 仅在需要时调用 `memory_search` + `memory_read`；`read`-only 无法访问简报或手记；未授权/过期/撤回记录不可枚举 | WorkBuddy 与 0.1.7 最小权限 80 次实测均通过 |
| Agent 手记与跨宿主交接 | 读手记需 `notes_read`，写/改需 `notes_write` + `can_write_notes`；A 撰写并修订手记留存版本历史；B 默认不可见；机主显式授权交接后 B 可见；修订或归档后 B 立即失去旧版访问 | WorkBuddy 5.12.3 与官方 SDK 已实测；0.1.7 最小权限实测通过 |
| 幂等冲突、隐私冲突隔离与撤销防重放 | 同 `idempotency_key` 同载荷安全回放；同键不同载荷、已撤销批次重放、或单批内自冲突返通用 `409`；Agent 与既有未授权记录碰撞零探针返回 `200` 且仅对机主私密审计与提示 | 0.1.8 自动化回归全通过 |
| 短时令牌 / 外部 HS256 JWT | 各作用域（`brief`/`read`/`import`/`notes_read`/`notes_write`）严格正交执行；401/预检拒访与越权全部持久化审计；过期或吊销后立即拒绝 | 0.1.7 实机 80 次调用通过；远程云端宿主待实测 |
| 通用导入、显式批量审阅与三轴核验 | 无 `can_import` 拒绝；导入自动标记 `pending_review` 且零读权；批量确认严格绑定机主当时确认的记录 ID 与版本，不自动纳入并发新增待审；缺会话/渠道引用保持独立来源；三轴核验诚实区分字节/引句/定位与跨库便携哈希 | 0.1.8 自动化回归全通过；Windows/Edge 轻复核 |
| 撤回、全局 Kill Switch 与安全离线回退 | 撤回授权或开启 Kill Switch 后阻断后续请求；服务运行中拒绝 `restore`；离线回退后永不复活已撤销令牌/授权/写开关，保留 `kill_switch=1` 且跨库隔离 | 0.1.7 实机五项回退阻断全通过；0.1.8 已修复测试框架清理与 Windows 命令参数解析 |

## 5. 第一方参考资料（核验日期：2026-12-30）

- [OpenAI — Model Context Protocol (Codex)](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
- [Google Antigravity — MCP](https://antigravity.google/docs/mcp/) / [SDK](https://antigravity.google/docs/sdk/mcp/) / [Build MCP Servers](https://antigravity.google/docs/build-mcp-servers/)
- [腾讯 WorkBuddy — 连接器](https://open.workbuddy.cn/docs/connector) / [WorkBuddy Code — MCP](https://cloud.tencent.com/document/product/1831/137039)
- [DeepSeek Harness — MCP Memory 接入](https://deepseek-harness.github.io/deepseek-harness/en/guide/mcp-memory) / [GitHub 文档](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/mcp-memory.md)
- [OpenAI — Connecting custom MCP servers in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) / [Desktop-only plugins](https://developers.openai.com/plugins/deploy/desktop-only)
