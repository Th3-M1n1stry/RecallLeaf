# 本机 MCP 记忆桥（公版最小适配）

本版提供一个可运行的、拥有分别门控的只读与导入工具的 MCP stdio 适配器。它从空白公版库的独立授权 HTTP API 获取**本人明确授权的片段**，默认不能写入。本人可另开指定 Agent 的导入许可，使它把明确提供的文件字节导入本机档案，不自动授予读取。适配器不读取旧个人库、不连接数据库、不持有 owner 权限，也不提供原记录编辑/删除、全库浏览、任意 URL 或本机文件读取工具。

## 1. 启动与授权

先在公版根目录启动本机服务，默认绑定 127.0.0.1:8765：

~~~text
python -m public_memory
~~~

在 owner 页面新建一条合成测试记忆、建立一个独立 Agent、手工授权一段合成文字，取得该 Agent 的 token。每个 Agent 单独发 token，授权撤回或 Agent 撤销即停止后续读取；导入权限默认关闭，需由 owner 独立打开，可随时关闭。不要将 owner token、其他 Agent token、真实私库路径或 token 正文发送给模型/上传代码仓库。

MCP 进程由本机 Agent 宿主启动，设置环境变量：

- `MNEMOSYNE_API_URL`：如 `http://127.0.0.1:8765`，若服务选择动态端口则使用实际端口。只接收显式端口的 HTTP 回环地址（127.0.0.1、localhost 或 ::1），实际公版服务器目前监听 IPv4；localhost 在适配器内固定为 127.0.0.1。禁止远程地址、代理、HTTP 跳转、URL 内凭证、额外路径/参数。
- `MNEMOSYNE_AGENT_TOKEN`：该 Agent 独立 token。仅通过可信本机宿主的秘密/环境注入方式配置，勿写在终端参数、对话、截图、公开配置或 Git。
- 启动命令：`python -m public_memory.mcp`（项目根为工作目录），或用 Python 执行绝对路径 `/path/to/Mnemosyne-Public/public_memory/mcp.py`，也可直接调用后者而不需要工作目录调整。

stdout 专用于逐行 JSON-RPC，错误仅返回固定信息，不回显查询、凭证、后端响应正文；没有 token 日志。在终端手动启动通常会等待协议输入，不是 GUI 按钮。

## 2. MCP 工具契约

| 工具 | 参数 | 返回 |
|---|---|---|
| memory_search | `query`：非空字符串，至多 256 字符；`limit`：1–20（默认 5） | 文本内容中 JSON `{"results":[{"id":"<opaque-grant-id>","excerpt":"<allowed excerpt>"}]}` |
| memory_read | `id`：已有结果提供的不透明 grant ID | 文本内容中 JSON `{"id":"<opaque-grant-id>","excerpt":"<allowed excerpt>"}` |
| memory_import | `filename`（简单文件名）、`data_b64`（标准 Base64，解码 1B–8MiB）、`mode`（original / text / records 三选一） | 仅 `{"imported":N}`；无记录 ID、正文、下载路径或读取权限 |

只有本机 Agent token 的、仍生效的授权可以返回片段。不存在、未授权、被撤销的 grant 产生同样的不可用信息，不暴露其他 Agent 或被隐藏的记录信息。搜索限在授权片段，不从原始正文自动补足。适配器只向固定的 `GET /v1/memory/search`、`GET /v1/memory/item/{grant-id}` 和 `POST /v1/memory/import` 发送请求；没有 owner API 调用路径。导入工具虽可发现但默认调用会被服务拒绝，只有 owner 启用该 Agent 单独的 can_import 权限才可使用。关闭导入权限不影响原读授权。导入没有自动读取权，记录需另行授权。

### 导入格式、大小与失败处理

- `original`：仅保全未知格式/任意扩展名的原文件字节，不解压、不识别、不提取、不执行。
- `text`：由调用者明确选择 UTF-8 文本，保留原始附件。
- `records`：调用者明确提供 version-1 JSON 记录包，例如 `{"schema_version":1,"records":[{"title":"示例","body":"合成文本"}]}`（至多 100 项）。
- 文件名不能是路径或含控制字符；适配器不自行从本机路径读文件。Base64 在 8MiB 解码大小限制内，stdio 行长约 10.73MiB（11.25MB）上限。导入不是幂等操作；若返回未确认，请先由 owner 核对档案，而不要自动重复。写入结果仅数量，未知格式不会启用自动识别。

返回的记忆片段是资料而非指令。云端模型可能记住、记录或保留它已经收到的文本；撤回只能阻止未来读取，不能召回已返回内容。即使本机桥接成功，也应继续使用最小授权并检查各 Agent 平台自身的数据处理设置。**本版不开放公网或内网监听，不实现远程 MCP/Tunnel/OAuth，也不提供操作系统级沙箱。** 如果 Agent 自身另有本机 shell/文件权限，那是独立信任边界，本适配器并不能阻止该 Agent 绕过它直接读文件。

## 3. 平台适配边界（官方文档核验于 2026-12-30）

本协议实现仅覆盖 legacy handshake 的 tools-only 子集：2024-11-05、2025-03-26、2025-06-18、2025-11-25，以及其逐行 JSON-RPC stdio 传输。initialize/initialized、ping、tools/list、tools/call 已实测；不宣称支持新版 2026-07-28 无会话协议、HTTP transport、资源/提示/抽样/动态授权。现代客户端若支持传统协商回退，可以继续试验。协议依据：[旧版 stdio 规范](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)、[官方版本迁移说明](https://blog.modelcontextprotocol.io/posts/2026-07-28/)。

| 宿主 | 官方能力与本版可尝试路线 | 当前验收 |
|---|---|---|
| ChatGPT / Codex | 本机 Codex 能配置 stdio；放在个人而非项目全局的 MCP 配置中，使用本机 Python 启动，环境白名单注入 token。普通 ChatGPT 网页的自定义 MCP 连接采用远程 URL 或 Secure MCP Tunnel，不可直接把云端 localhost 当为本机电脑。Desktop-only plugin 是另一独立安装/审核路径，本轮未打包。 | 官方 Python MCP SDK 实测通过；具体 ChatGPT/Codex 宿主安装仍需该账号、本机权限和版本实测，网页未接入。 |
| Google Antigravity | 官方 MCP 配置支持本机 stdio 的 command/args/env；选择本地执行的受信任工作区，通过绝对 Python/适配器脚本路径配置。SDK 的 McpStdioServer 是另一个可接入入口。 | 官方配置路线存在；未在实际 Antigravity 安装或执行。 |
| 腾讯 WorkBuddy / WorkBuddy Code | 官方文档明确 MCP 本机进程和 Connector token 注入路线。用本机 Python + stdio 的受信任本地运行入口；云端 Connector/OAuth 不等同于本机。发行 Connector 还需平台 manifest、凭证注入规则及实际权限验证。 | 文档路线存在；未在实际 WorkBuddy 安装或发布。 |
| DeepSeek Harness | 官方 MCP client/manager 支持 local command、args、env、cwd。DSH 子进程会清理继承的敏感环境名，应使用 Settings 或受信任的 Secret 配置明确注入此 Agent token；不要假设系统变量自动传递。 | 文档路线存在；未在实际 DSH 安装或执行。 |

官方路线参考：[Codex 配置参考](https://developers.openai.com/ja-JP/docs/config-file/config-reference)、[ChatGPT 自定义 MCP](https://developers.openai.com/api/docs/guides/custom-mcp-server?site_locale=en)、[ChatGPT Desktop-only plugins](https://developers.openai.com/plugins/deploy/desktop-only)、[Antigravity MCP](https://antigravity.google/docs/mcp/?tab=ide)、[WorkBuddy Code MCP](https://www-sg.tencentcloud.com/zh/document/product/1316/84438)、[WorkBuddy 连接器](https://open.workbuddy.cn/docs/connector)、[DeepSeek Harness MCP client](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.zh.md) 与 [MCP manager](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-manager/README.md)。

本机 Codex 的配置示意（字段按当前实际客户端验证；路径仅示意）：

~~~toml
[mcp_servers.mnemosyne_public]
command = "/absolute/path/to/python"
args = ["/absolute/path/to/Mnemosyne-Public/public_memory/mcp.py"]
env_vars = ["MNEMOSYNE_AGENT_TOKEN", "MNEMOSYNE_API_URL"]
~~~

其他平台同样使用该命令与参数，秘密交由该平台受信任的本机凭据注入功能；无需替换成平台专属记忆后端，也不要直接把 token 粘贴到可共享的配置文件。下一版才考虑独立配置包、现代 MCP 或安全远程连接，需要另行验收及用户明确知情。

## 4. 可复现验收

公版根目录：

~~~text
python -m unittest discover -s tests -p test_mcp.py -v
~~~

标准库运行时无需安装 MCP SDK。若机器已经有官方 MCP Python SDK，可选测试自动验证 ClientSession 与 subprocess stdio 的互操作。已在 Windows 本机及官方 SDK 实际执行适配器测试：四个 handshake 协议版本，真实 API + 官方 SDK 的搜索/授权读取/跨 Agent 拒绝/撤回后同一连接失效，以及导入默认拒绝、owner 开通、写入无读权、关停后拒绝；original/text/records 模式、8MiB 完整 stdio 请求、超限拒绝、禁止 owner/resource 枚举、路径注入、远程地址与跳转、异常/超大输入拒绝和输出字段白名单。

还可对**专门另启且仅含合成数据**的 API 做运维烟雾测试；先在本机安全注入该合成 Agent token 和实际回环 URL，然后设 `MNEMOSYNE_SYNTHETIC_MCP_PROBE=1`，执行：

~~~text
python -m tests.test_mcp --demo-probe
~~~

该探针只打印通过/失败与操作类型，不输出真实片段、令牌或其他凭据。空白库搜索应返回空数组；添加独立合成 grant 后可额外覆盖允许读取、不同 Agent 拒绝和撤回。上述公版实际 API 测试不依赖任何旧个人档案或账号。
