<p align="center"><img src="docs/visuals/recallleaf-cover.svg" width="100%" alt="续页 RecallLeaf：记忆留在你手里。"></p>

<div align="center">

# 续页 RecallLeaf

**换一个 AI，也能接着上次的事聊。**

本地个人档案馆。你保留原件，只把这次需要的几段记忆交给指定的助手。

**简体中文** · [English](README.en.md)　|　`0.3.0 Beta · 公测版`　|　[Apache 2.0](LICENSE)

[下载 Windows 轻量版](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip)　·　[三分钟入门](docs/quick-start.md)　·　[公测说明](RELEASE-NOTES-0.3.0.md)

</div>

## 不从自我介绍开始

今天你和一个助手商量好了秋季手账的版式，下周换另一个助手校样。它需要知道的是「十月中旬完成校样」，不是过去半年的全部聊天。续页把**你能读的原件**和**助手能读的节录**分开。

<p align="center"><img src="docs/visuals/recallleaf-preview.svg" width="100%" alt="界面示意：左侧连读青杉手账的两段讨论，右侧单独选出一句校样日期给指定助手。"></p>

*图为依据「青杉手账」虚构数据绘制的界面示意，不是实机截图。程序内可载入示例亲自试用。*

| 想做什么 | 在哪里做 |
| :--- | :--- |
| **把事情记下来** | 在「此刻」写随手记；也能保留原文件、导入文本或由自己的 Agent 整理好的记录，留下出处。 |
| **找回上次聊到哪儿** | 在「人生档案」搜一个词，打开原会话连续阅读；加个书签，下次从这里接着看。 |
| **让下一位助手接得住** | 在「记忆桥」准备简短交接，给指定助手授权节录，让它按需检索；助手自己的手记与原文分开。 |
| **收回之后的访问** | 在「隐私控制台」检查各通道的共享范围、预览批量调整或撤回授权。撤回可阻止未来读取，不能收回对方已经收到的文字。 |

## 先用虚构档案试一圈

1. **Windows：**下载 [Windows-Light.zip](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip)，完整解压，双击 `Start-RecallLeaf.cmd`。已安装 Python 3.11 或更新版本就够了；没有 Python 则打开 [Windows 安装说明](Windows-START-HERE.txt)。轻量包不捆绑 Python 或 DLL。
2. 浏览器打开后，在「此刻」点 **1 分钟体验示例档案**，载入七条虚构记录。试着搜「秋季」，打开一个会话，标记读到的位置。
3. 想接助手时再打开「记忆桥」。只想给自己记东西，**不用注册账号、不用模型密钥，也不必连接 AI**。

**macOS / Linux 或开发者：**解压 [源码包](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Source.zip)，在源码目录运行 `python3 -m recallleaf`（Python 3.11+）。日常核心功能只用标准库。升级已有档案前，先在「隐私控制台」创建快照。[备份与恢复](docs/user-guide.md) · [发行文件与校验值](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.3.0-beta)

## 连接 Agent 是可选项

可以请自己的 Agent 把不同软件的历史整理成通用记录。续页接收原件、UTF-8 文本或结构化记录，**不负责猜测每种聊天软件的私有格式**；同意导入也不等于允许读回。给每个助手单独授权，先用虚构节录核对它实际能看到什么。

[宿主与 MCP 接入指南](docs/integrations.md) · [适配器与示例](adapters/README.md) · [隐私与授权](docs/privacy-and-rules.md) · [参与贡献](CONTRIBUTING.md)

## 本次公测验证到了哪里

- **实际跑通：**Windows / Edge 上载入示例、记笔记、搜索、会话续读、创建快照与普通恢复；WorkBuddy 已在真实客户端搜到一条获准的虚构记录。这不代表它的所有读写流程都通过。
- **还没跑通：**本轮 Codex 没有返回预期的示例结果，桌面端验证也未完成。其他宿主的配置示例不是当前版本的实测证明。
- **安全专项仍未完成。** 建议先拿虚构或不敏感的数据试用。不要把本机管理页放上公网；即使连接的是本机 MCP，宿主也可能把收到的节录交给云端模型。

[完整公测说明](RELEASE-NOTES-0.3.0.md) · [安全反馈](SECURITY.md) · [许可证](LICENSE)
