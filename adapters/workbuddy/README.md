# WorkBuddy / WorkBuddy Code（本机）

[mcp.json.example](mcp.json.example) 是只含单条本机 stdio 连接的示例。根据 [WorkBuddy 连接器官方文档](https://open.workbuddy.cn/docs/connector)（stdio 与环境变量引用）及 [WorkBuddy Code MCP 官方文档](https://cloud.tencent.com.cn/document/product/1831/137039)（配置作用域、安全审批、环境变量展开）整理。个人桌面版、企业版、Code CLI/IDE 不自动视为相同宿主。

- **源码免安装绝对入口（推荐）**：`public_memory/mcp.py` 仅依赖 Python 标准库，在 WorkBuddy 忽略 `cwd` 或未执行 `pip install -e .` 时，可直接在 `args` 中填入本机绝对路径 `["<仓库目录>/public_memory/mcp.py"]`（续页本机管理页「连接配置向导」会自动填入当前真实路径，且不含明文令牌）。若改用 `["-m", "public_memory.mcp"]`，需先在同一 Python 环境执行 `pip install -e .` 或显式配置 `cwd`。
- 例中令牌是环境变量引用 `${RECALLLEAF_AGENT_TOKEN}`，不是明文值。仅通过宿主支持的本地安全凭据（见 `connector-token-schema.json.example`）或系统环境变量注入独立授权的 Agent 令牌；不使用云端 OAuth 凭据托管。无法确认本机保存范围时不要启用。
- 不提交连接器市场、不打开网络端口、不为全体项目放开工具。默认只批准只读工具；仅在持有者独立启用该 Agent 的 `can_import` / `can_write_notes` 后，再另行批准写入工具；保留宿主本身的安全提示。
- 统一薄 Skill 见 [shared](../shared/recallleaf-memory/SKILL.md)；按 [通用流程](../generic/README.md) 用合成记录验证空授权、独立 Agent、撤回与错误回退。

**状态：** 已在 Windows 本机 WorkBuddy 5.12.3（Hy4.1 Flash）完成独立实机完整流程验证：实际完成 7 次 MCP 调用（`memory_brief`×1、`memory_search`×1、`memory_read`×2、`note_write`/`note_edit`→v2/`note_read` 各 1），获准虚构内容可读、未授权哨兵未出现；撤回授权后同一 WorkBuddy 任务再次访问被拒（`Requested memory is unavailable`），同令牌独立 HTTP 返回 `403`。跨 Agent 交接闭环亦已由官方 `mcp` Python SDK 实测验证通过。
