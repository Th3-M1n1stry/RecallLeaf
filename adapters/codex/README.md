# Codex（本机）

[config.toml.example](config.toml.example) 对照 [官方 Codex MCP 文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) 的 stdio 表、环境变量允许转发和工具控制。不是已安装的配置。

- 先确定实际 Codex 线程在持有者的本机运行，而不是云端或另一台主机；本机服务必须可从该本机子进程访问。
- **源码运行必配 `cwd` 或先安装**：若直接从源码目录运行（未 `pip install -e .`），换工作目录执行 `python -m public_memory.mcp` 会找不到包。请保留 `cwd = "<真实源码目录>"`（续页管理页「连接配置向导」已自动填入），或先在同一 Python 环境执行 `pip install -e .`，或直接将 `args` 设为绝对脚本路径 `["<真实源码目录>/public_memory/mcp.py"]`。
- 仅在独立测试 profile/作用域合并该条目，不要覆盖现有配置；`env_vars` 只转发变量名而非明文值。
- `enabled_tools` 默认示例仅允许只读工具。只有持有者在本机独立启用该 Agent 的 `can_import` / `can_write_notes` 并要求写入后，才由持有者在工具白名单增加对应写工具；不能由 Agent 修改配置或权限。薄 Skill 见 [shared](../shared/recallleaf-memory/SKILL.md)。
- 使用 [通用合成流程](../generic/README.md) 验收并在撤回后复试。切换模型不自动扩大权限。

**状态：** 第一方文档核实；在 Windows 本机实测中，补齐源码 `cwd` 后，Codex（GPT-6.1 Terra low）单次真实 `memory_brief` 读取获准虚构标记成功，撤回授权后返回 `403`。双宿主交接与写入链路待进一步实机验收；不声称所有 ChatGPT 工作模式、计划或平台版本均支持。
