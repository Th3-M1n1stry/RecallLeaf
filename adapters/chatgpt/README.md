# ChatGPT

**普通 ChatGPT 网页聊天当前不直连此版本的本机 API 或 stdio。** 模板未部署远程 MCP、Secure MCP Tunnel、OAuth 或发布插件，也没有进行账户操作。

- 用户可在本机查看一段自己愿意提供的节录，删除不必要的信息后，手动粘贴到当前对话。仅它属于本次授权，不能据此要求全库或其它档案。网页可按用户单独授权整理输入文件、交付标准 JSON，由持有者在本机手动导入；当前普通网页不能直接调用导入 API。参考 [手动节录提示](manual-excerpt.md)。
- 若实际 ChatGPT 的本机工作模式/编码宿主支持本机 MCP，可在对应产品与版本通过 [Codex 本机配置](../codex/README.md) 另行测试。它不是普通网页聊天自动兼容证明。
- 未来若研究支持的自定义 MCP 应用或本机插件，先核查账号/工作区权限、执行位置、数据使用和独立端到端测试。本版本不要求用户安装任何插件、开放公网/局域网或外部中继。

第一方依据：[Connecting custom MCP servers in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)、[Desktop-only plugins](https://developers.openai.com/plugins/deploy/desktop-only)。

**状态：** 手动节录路径明确；自动接入未验证、未启用。
