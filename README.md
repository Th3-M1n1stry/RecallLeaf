<p align="center"><img src="docs/visuals/recallleaf-cover.svg" width="100%" alt="续页 RecallLeaf"></p>

<div align="center">

# 续页 RecallLeaf

**0.6.1 BETA · 本地记忆档案与跨 AI 记忆交接**

**换一个 AI，也能接上上次的话。**

本地优先 · 原文归你 · 按需授权 · 来源可追溯

[English](README.en.md) · [Apache-2.0](LICENSE) · [本次发布](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.6.1-beta)

[下载 Windows-Light](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Windows-Light.zip) · [快速开始](docs/quick-start.md) · [更新说明](RELEASE-NOTES-0.6.1.md)

</div>

> [!WARNING]
> **Beta 公开试用版**：已通过独立 Windows 与实际 Edge 验收，不代表完整生产安全认证。请先用虚构或非敏感资料试用，保留独立备份，不要公开暴露本机管理端口。

## 它能做什么

续页不是另一个聊天机器人，而是由你掌握的独立记忆层。你可以在本机保存、阅读、搜索、整理和备份资料；需要换助手时，只交出选定的摘要或记录，而不是整份人生档案。

- **此刻**：轻量记录，首页状态与自定义背景。
- **回忆**：时间线、继续阅读和长对话浏览。
- **档案**：原件、来源、附件、检索与主从式阅读；未确认资料明确区分。
- **记忆馆**：按助手分别授权，撤回权限、交接手记和独立导入开关。
- **设置**：外观、录入、交接、隐私、设备、备份及高级选项分区展示。

### 真实界面（0.6.1，虚构数据）

| 此刻 · 首页 |
| :---: |
| <img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/home-1366.png" width="100%" alt="首页实际界面"> |

<details open><summary>档案阅读与附件</summary>
<img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/reader-1366.png" width="100%" alt="档案实际界面">
</details>

<details><summary>隐私与授权</summary>
<img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/privacy-1366.png" width="100%" alt="隐私实际界面">
</details>

## 本版改进

相较上次公开的 0.4.0 Beta，增加暖纸森林绿五区界面、阅读优先档案、可自定义首页背景、来源与附件预览、本地健康诊断；并修复独立窗口退出残留、原件名显示、Windows 中文 CLI 输出以及停服异常。严格 CSP 策略保持，不为样式放宽安全边界。

## 开始使用

1. 下载并完整解压 [Windows-Light](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Windows-Light.zip)。
2. 使用本机 Python 3.11+；若尚未安装，请从 [Python 官方网站](https://www.python.org/downloads/) 获取。Light 包不内嵌 Python 或 DLL。
3. 双击 `Start-RecallLeaf-Desktop.cmd` 打开桌面版，或双击 `Start-RecallLeaf-Web.cmd` 使用网页界面。

开发者可下载 [完整源码](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Source.zip) 或 [已验收候选原包](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Candidate.zip)。亦可离线安装 wheel：

```bash
python -m pip install --no-index recallleaf-0.6.1-py3-none-any.whl
recallleaf-desktop
```

升级前请创建本地快照。详见 [Windows 指南](Windows-使用说明.md) · [备份与恢复](docs/desktop-client.md) · [Agent 接入](docs/integrations.md) · [SHA256SUMS](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/SHA256SUMS.txt)。

## 独立验收与边界

| 项目 | 结果 |
| :--- | :--- |
| Windows Python 3.14 | 160 项：159 通过、1 项 POSIX Bash 环境跳过；未设置 PYTHONUTF8，零线程异常 |
| 实际 Edge | 30 组亮色 + 3 组暗色视窗；CSP 阻断、外部请求、JS 页面错误、浏览器存储均为 0 |
| 本地桌面 | 实际隔离窗口退出与恢复移交通过；普通 Edge 窗口保留；路径带空格启动 HTTP 200 |
| 档案 | 来源、文件名、字节一致附件、授权与撤权、自定义背景上传/清除通过 |
| 升级回滚 | 0.6.0 → 0.6.1 离线安装、旧库读取、快照恢复、降级读取通过 |
| MCP | 官方 Python SDK 2.4.1 本地 stdio 契约测试通过 |

**仍未完成**：Codex / WorkBuddy 等真实外部 AI 宿主接入实测、可选原生 WebView、实际图形恢复向导、macOS/Linux GUI、全内嵌运行时安装包、独立安全专项。兼容接入模板不等于实测认证。

[隐私与规则](docs/privacy-and-rules.md) · [安全报告](SECURITY.md) · [贡献](CONTRIBUTING.md) · [历史变更](CHANGELOG.md)

欢迎通过 [Issues](https://github.com/Th3-M1n1stry/RecallLeaf/issues) 提交使用建议，请勿上传私人档案或凭据。
