# DeepSeek Harness（本机 Host）

[memory.cordis.yml.example](memory.cordis.yml.example) 按 [DeepSeek Harness 第三方记忆 MCP 指南](https://deepseek-harness.github.io/deepseek-harness/en/guide/mcp-memory)、[配置目录](https://deepseek-harness.github.io/deepseek-harness/en/reference/config-catalog) 和[凭据引用说明](https://deepseek-harness.github.io/deepseek-harness/en/reference/subsystems/credentials) 制作。只增加本机 stdio 客户端，不修改 DSH 模型供应商或选中的模型。

- 先在新的本机测试 Host 与独立凭据作用域中确认 `@deepseek-ai/dsh-mcp-client` 可用、当前版本支持 overlay 及凭据模板。模板的 `expandTemplates: true` 配合凭据引用，避免在 YAML 放入实际 token。
- 只让该 Host 的 credential provider 解析对应 Agent 的独立 `MNEMOSYNE_AGENT_TOKEN`；不要用推理模型的 API key，不要复用 Agent token。宿主的凭据来源/作用域须实测确认，不能因启动环境有同名变量就认定已安全注入。
- 更换实际本机 Python/路径，只有在合成数据测试后才手动应用该示例。官方示例启动方式为 `dsh web --patch <local-overlay-file>`；当前模板后缀默认不被加载。
- 等工具注册；宿主名称前缀可能为 `mcp__mnemosyne_memory__memory_search` 和 `mcp__mnemosyne_memory__memory_read`。还可能出现 memory_import。默认禁止导入；仅在持有者单独开启该 Agent 的 can_import、明确要求且宿主审批通过时方可调用。确认无持有者接口，并按 [通用流程](../generic/README.md) 复测撤回。不要套用通用记忆服务器的任意写入、编辑或授权指令。
- 可使用 [共享薄 Skill](../shared/mnemosyne-memory/SKILL.md)。在断线、缺权限、无法解析凭据时停止读取，不切换到其他数据库或远程服务。

**状态：** 官方资料核实；Cordis overlay 与实际 Host E2E 未验证。不同 DSH 版本和作用域不可混用。
