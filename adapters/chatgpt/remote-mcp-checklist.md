# ChatGPT 双路径接入边界与验收清单（未实测云端账号）

> 状态：本仓库已实现物理隔离的 Streamable HTTP MCP 网关、短时窄作用域会话令牌（`rl_st_...`）与外部 OAuth/BFF 代理 HS256 JWT 验签契约及本地自动化测试，但**尚未在真实 ChatGPT 网页/团队账户上执行端到端连接验证**。不要将本清单视为已通过官方平台兼容性认证。

## 路径 A：普通 ChatGPT 网页聊天（零部署、立即可用）

1. **只读上下文**：在本机「记忆桥 → 预览启动简报」或隐私控制台撰写/预检节录，人工确认无敏感信息后，按 `manual-excerpt.md` 手动粘贴到当前对话。
2. **数据整理与导入**：由用户在对话中要求 ChatGPT 整理用户本人提供的文本/聊天记录片段，输出版本 1 标准 JSON；用户审阅后在本机「人生档案 → 导入本机文件 → records」手动导入。
3. **边界**：普通网页聊天不直连本机 `127.0.0.1`，不持有任何 Agent 或 Owner 令牌。

## 路径 B：ChatGPT Custom MCP（需按实际套餐核验）

若用户的 ChatGPT 套餐与工作区策略支持自定义远程 MCP 连接器（或官方支持的 Secure MCP Tunnel）：

1. **独立部署隔离网关**：启动：
   ```bash
   python3 -m recallleaf.gateway \
     --host 127.0.0.1 --port 8766 \
     --behind-tls-proxy \
     --allowed-host <your-domain> \
     --resource-url https://<your-domain> \
     --auth-server https://<your-oauth-bff-issuer> \
     --jwt-hs256-secret-file /path/to/external-hs256-secret.key \
     --jwt-issuer https://<your-oauth-bff-issuer>
   ```
   前置由用户控制的 HTTPS 反向代理及外部 OAuth 2.1 / CIMD（`https://chatgpt.com/oauth/client.json`）授权代理层；**禁止**将包含 `/owner/*` 的 Owner 控制台端口（默认 8765）暴露至公网。
2. **身份与授权前置检查**：
   - 在本机记忆桥创建 `trust_zone = cloud_remote` 的独立 Agent，默认保持 `can_import = false`、`allow_remote_import = false`、`can_write_notes = false`、`allow_remote_notes = false`。
   - 若使用外部 OAuth/BFF 代理签发短时 HS256 JWT，将 `sub` 绑定为该 `cloud_remote` Agent 的 ID、`aud` 绑定为 `--resource-url`、`scope` 仅限 `brief read`（JWT 只能缩窄权限，绝不可越权提权）。
   - 若使用静态代理测试，优先在「记忆桥」签发短时窄作用域会话令牌（`rl_st_...`，例如 2 小时 + 仅 `brief, read`），而非长期主令牌。
3. **实机必验项（全部待实测）**：
   - `memory_brief` / `memory_search` / `memory_read` / `note_list` / `note_read` 是否被识别为 `readOnlyHint: true`；
   - 开启全局紧急熔断、吊销短时令牌或撤回该 Agent 后，后续工具调用是否立即被网关拒绝；
   - 确认账号的“是否用于模型训练”与对话留存策略设置，明确已发送摘要不可召回。
