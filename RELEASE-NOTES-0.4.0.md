# 续页 RecallLeaf 0.4.0 · BETA 公测版

**这是测试版，不是稳定版。Windows 启动问题已修复；最终整包尚未完成全流程独立测试。** 建议先用内置虚构示例体验，有旧档案请先做快照。

## 下载与第一次启动

| 适合谁 | 下载 | 怎么用 |
| --- | --- | --- |
| 想在 Windows 上试用 | [Windows 轻量桌面包](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/RecallLeaf-0.4.0-Windows-Light.zip) | 解压到自己的文件夹，用 Python 3.11 或更高版本，双击 `Start-RecallLeaf-Desktop.cmd`。 |
| 想检查或修改代码 | [完整源码包](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/RecallLeaf-0.4.0-Source.zip) | 含应用、测试、适配示例及开发文档。 |
| 想核对下载 | [SHA256SUMS.txt](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/SHA256SUMS.txt) | 对照下载文件的 SHA-256。两份文件清单可查看包内每项。 |

轻量包不是独立 EXE，不带 Python 或数据库。安装 Python 后仍不想用桌面窗口？运行 `Start-RecallLeaf-Web.cmd`，用浏览器访问同一份本机档案。两种入口不需要互相导出、导入；一个服务运行时不要再让第二个服务写同一份库。

## 日常使用有什么变化？

- **像桌面应用一样打开。** 独立窗口和系统托盘都能找到续页。`Create-Desktop-Shortcut.cmd` 可创建本机的快捷方式。修复了 Windows 命令脚本换行、带空格路径以及重复打开产生两个窗口的问题。
- **先预览，再决定是否入库。** 在页面拖入文件或一次选择多份：先看概览，再确认保存。把文件拖到桌面启动图标只暂存文件名，**不会擅自读取或保存正文**。常见历史格式仍可交给自己的 Agent 解析；续页不扫描其他目录。
- **长对话读得下去。** 检索时高亮多个关键词；连续阅读支持目录跳转、段内筛选、大字号与书签。真正的页面截图：[首页](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/home-1366.png) · [长档案阅读](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/reader-1366.png) · [隐私控制台](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.4.0-beta/privacy-1366.png)。均为虚构样本。
- **换助手不等于把档案全部交出去。** 先预览另一位助手将获准阅读的具体摘要与有效期，确认后才交接。权限在确认前发生变化，就要重新预览；令牌不随之复制。也可以切换到助手视角查看授权效果。
- **恢复前保住当前状态。** 快照支持校验并离线恢复；有 Tk 时可使用图形向导，没有时走命令行。独立验证用了虚构档案，实测从两条恢复到一条，并留下恢复前快照。

## 旧版用户先做什么？

1. 在旧版本创建快照并核对；妥善留存旧安装目录、原档案与快照。建议先用副本试新版。
2. 退出旧服务，将新版解压到**独立目录**，勿覆盖原目录。使用同一个资料目录才能看到原档案；不用把历史再次导入。新旧版不要同时写入。
3. 不满意可以先退出新服务、回到保留的旧版本与副本。需要恢复时，逐项核对快照、目标档案及恢复前保护快照。不要用旧库覆盖唯一的新资料。

## 实际验证到哪一步？

| 已有证据 | 边界 |
| --- | --- |
| Lab 候选自动回归：133 项通过，1 项可选 MCP SDK 检查跳过。独立 Windows 用最初候选复跑也得到 133 通过、1 跳过。 | 属于原始候选，不能当作最终整包 134 项全过。 |
| 修订后 Windows 桌面专项 9/9。真实打开独立窗口、注册 Win32 托盘、生成快捷方式，验证带空格路径、重复启动及命令行离线恢复。 | X 关闭后后台仍在，已收到再次唤醒请求；最后的托盘图标鼠标点击及恢复后的窗口未做完整复验。图形恢复向导也未完成最后一次界面验收。 |
| 修订后真实 Edge 网页专项 34/34。覆盖拖放预览、确认后入库、长文阅读、书签、助手授权交接与快照；另验证 27 组新旧界面布局。 | 只用了虚构记录。页面拖放用浏览器文件事件；不是逐个 Windows 资源管理器环境实测。 |
| 公开包采用公版源文件，保留来源、许可、文件清单和校验值；三个公开截图都来自虚构样例。 | 这些打包检查不等于安全审计。 |

## English summary

**0.4.0 is a beta, not a stable release. The Windows startup issue is fixed. The final combined package has not had a complete independent end-to-end test.** Extract the Windows-Light ZIP, use Python 3.11+ and launch `Start-RecallLeaf-Desktop.cmd` (or `Start-RecallLeaf-Web.cmd`). This release adds a desktop window and tray, preview-first multi-file import, bookmarks for long conversations and confirmation-bound sharing of selected excerpts between agents. Back up your archive first and try the fictional demo.

Lab candidate: 133 passed, 1 optional SDK check skipped. Independent targeted Windows checks: 9 desktop and 34 Edge UI checks passed; offline CLI restore was exercised with fictional data. The final graphical restore flow, all external hosts and non-Windows desktop environments remain unverified. [English guide](https://github.com/Th3-M1n1stry/RecallLeaf/blob/v0.4.0-beta/README.en.md).

**最后声明：本版 Codex、WorkBuddy 等真实外部宿主未完成新版接入验收；macOS/Linux 图形桌面和独立安全专项测试未完成。请先保留备份、使用本机回环地址，不建议把本机管理界面暴露到公网。**
