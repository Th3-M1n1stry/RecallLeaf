# 续页 RecallLeaf 0.3.0 Beta

**公测版 · Public prerelease**　`v0.3.0-beta`　|　[中文首页](https://github.com/Th3-M1n1stry/RecallLeaf) · [English](https://github.com/Th3-M1n1stry/RecallLeaf/blob/v0.3.0-beta/README.en.md)

换一个 AI，也能接着上次的事聊。续页在本机保存笔记、对话和原件；需要时，你可以为一个助手挑选具体节录，而不是交出整个档案库。

### 下载哪一个？

| 文件 | 给谁用 |
| :--- | :--- |
| **RecallLeaf-0.3.0-Windows-Light.zip** | 想在 Windows 上试一试：完整解压，双击 `Start-RecallLeaf.cmd`。使用已有的 Python 3.11+；缺少 Python 时看包内 `Windows-START-HERE.txt`。 |
| **RecallLeaf-0.3.0-Source.zip** | 想看完整源码、开发或在 macOS / Linux 上用 Python 启动：解压后，在源码目录运行 `python3 -m recallleaf`。 |
| **SHA256SUMS.txt** | 两个发行 ZIP 的文件校验值。Windows 可用 PowerShell 的 `Get-FileHash <文件名> -Algorithm SHA256` 核对。 |

两个包都从空档案开始。安装包不附 Python、VC++ DLL、真实档案或任何账号凭据。Windows 用户可自行从 Python 官网安装运行环境；可选的官方 x64 嵌入包准备方式见安装说明。源码及随附原创图文使用 Apache-2.0，见 LICENSE、NOTICE。

### 第一眼看什么？

- 在「此刻」载入七条虚构的「青杉手账」示例，写一条笔记，然后搜「秋季」。
- 按原会话连续阅读、留书签；下次回来时接着看，不必重新找位置。
- 看看「记忆桥」怎么交接一段授权节录，再到「隐私控制台」预览或撤回后续访问。导入原件、给自己读和交给助手是不同的许可。

### 这轮做过的验证

Windows / Edge 上实际验证了启动、示例、随手记、搜索、会话续读、快照与正常恢复。**WorkBuddy 真实客户端完成了一次授权搜索，返回了预期的虚构记录**；不是所有读写功能都已验证。开发测试报告为 125 项中 124 项通过、1 项可选 SDK 测试跳过，不等于 125 项独立验收。

### 公测声明 / Beta limits

**本轮 Codex 实际接入未验证通过。** 命令行尝试没有返回预期示例，桌面端验证也未完成。其他平台的接入示例只供配置参考，不能视为当前版本已经实测兼容。

**剩余安全专项尚未完成。** 本版适合先用虚构或不敏感的资料本机体验，不作为已完成独立安全审核的正式版。管理页不应暴露到公网。撤回会挡住之后的请求，不能收回已经交给外部模型的文字。升级已有档案前，请先创建本机快照。

English: Windows local workflows and one ordinary WorkBuddy search using fictional data were observed. **Codex was not verified in this beta, and the remaining dedicated security checks are incomplete.** Start with sample data; do not publish the owner console.
