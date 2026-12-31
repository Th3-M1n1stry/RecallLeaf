# 通用 MCP（本机 stdio）

示例 [mcp.json.example](mcp.json.example) 只表示常见 stdio 参数，不是所有 MCP 客户端共享的配置文件标准。保持示例后缀不自动启用。实际宿主应使用自己的受限本地配置，映射命令、参数、工作目录及凭据环境。

1. 在本机运行 `python -m public_memory`，使用空白界面新增一条无敏感内容的合成记录。
2. 创建一个专属 Agent 凭据，仅授予一段合成节录。持有者的会话凭据绝不能传给 MCP。
3. 让宿主在同机启动 `python -m public_memory.mcp`。使用独立本机环境/凭据注入，把该 Agent 凭据传到 `MNEMOSYNE_AGENT_TOKEN`；可设置 `MNEMOSYNE_API_URL=http://127.0.0.1:8765`。如果宿主无法安全转发环境，则不要连接。
4. 调用 `tools/list` 核对只列出 `memory_search`、`memory_read` 和 `memory_import`（宿主可能加名字前缀）。查询已授权合成词并用返回 ID 读取；然后撤回并复试。用另发的凭据确认跨 Agent 不可读。新 Agent 默认导入被拒绝；持有者单独开启 can_import，验证三种导入模式成功只返回数量且新资料不可读，再关闭 can_import 并验证后续导入失败。
5. 不把测试成功解释为云端或任何特定宿主兼容。测试完撤回/销毁合成授权，关闭临时宿主和服务。

协议示例是 JSON-RPC 按行传输：先 `initialize`、收到响应后发送 `notifications/initialized`，再 `tools/list` 与 `tools/call`。不要手动把认证信息插入协议消息。可选薄 Skill 见 [shared](../shared/mnemosyne-memory/SKILL.md)。本仓读及独立导入契约使用 MCP Python SDK 1.30.0 经真实子进程与本机 HTTP 的合成端到端测试 11/11 通过（含三模式、权限开关和 8 MiB 原件）；不代替具体宿主实测。状态以 [集成矩阵](../../docs/integrations.md) 为准。


