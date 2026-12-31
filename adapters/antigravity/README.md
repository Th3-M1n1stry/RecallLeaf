# Google Antigravity（本机）

[mcp_config.json.example](mcp_config.json.example) 参考 [官方 MCP 文档](https://antigravity.google/docs/mcp/) 的 `mcpServers`、`command/args/env/cwd` 与工具白名单。仅用于同机 App、IDE 或 CLI 的本机运行能力；Remote Agent 不属于当前范围。

- 在专门测试 workspace/本机设置中参照 MCP 管理界面所在版本，合并而非覆盖原配置。不同产品的配置位置取当前界面/官方文档；Python SDK 另用其程序化配置，不直接读 CLI 配置文件。
- 确认宿主支持安全的本机 Agent token 注入，将独立凭据传给子进程的 `MNEMOSYNE_AGENT_TOKEN`。此例没有写入凭据，也不假定普通 JSON 配置能插值任意 OS 环境变量。如果启动环境未正确传入、或只能把凭据放进共享文件，停止并保留手动节录方案。
- 更换工作目录与 Python，保持其他 MCP 条目原状。确认授权后才启用；示例白名单默认只读，仅持有者开启该 Agent 的 can_import 并要求导入后，可自行增加 memory_import。按 [通用合成验收](../generic/README.md) 测试。
- 薄 Skill 复用 [shared](../shared/mnemosyne-memory/SKILL.md)。当前不填写 serverUrl/url，不暴露远程端点。

**状态：** 第一方文档核实；测试机识别到桌面程序，但没有配置、登录或调用。实际本机宿主、版本及凭据注入待验证。
