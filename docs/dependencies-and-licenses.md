0.6.1 Beta public release / 0.6.1 Beta 公开版：独立 Windows 与 Edge 验收已完成，当前状态见 README；以下保留候选阶段的技术说明及历史测试边界。

# 依赖与开源许可清单（Dependencies & Licenses）

## 1. 本项目许可

- **许可证**：Apache License, Version 2.0（详见根目录 `LICENSE` 与 `NOTICE`）
- **版本**：`0.6.1`（内部验收候选）

## 2. 核心运行时依赖

**零强制第三方运行时依赖（Zero Mandatory Third-Party Runtime Dependencies）**。

`recallleaf` 与 `public_memory` 核心模块（本机管理服务、桌面窗口与单实例协调器、Windows Win32 `ctypes` 系统托盘、纯标准库 PNG/ICO 图标生成器、Tkinter/CLI 离线安全恢复向导、SQLite 持久化与 Schema 迁移、MCP stdio/HTTP 桥接、独立远程网关、隐私规则引擎、本机静态 Web 导出、快照与离线回退工具、共享 Web/桌面前端界面）全部仅依赖 **Python 3.11+ 标准库** 与系统内置浏览器/WebView 引擎（HTML5 / CSS3 / Vanilla ES2022 / DOM SVG Namespace）：

- 数据库：`sqlite3`（Python 标准库）
- 网络与 HTTP：`http.server`、`urllib`、`ssl`、`socket`（Python 标准库）
- 密码学与安全摘要：`hashlib`、`hmac`、`secrets`、`base64`（Python 标准库）
- 桌面外壳与图形恢复：`ctypes`（Windows Win32 托盘，零依赖）、`zlib`/`struct`（运行期确定性生成绿叶 PNG/ICO 图标，源码树零二进制文件）、`tkinter`（Python 标准库可选 GUI，缺失时自动降级为 CLI 恢复向导）、系统 Edge / Chrome `--app` 独立应用窗口
- 前端界面：无 Electron/Chromium 捆绑包、无 React/Vue/Tailwind 构建链、无外部字体 CDN、无外部图片或脚本、无浏览器存储依赖

## 3. 可选扩展与开发验证工具（非核心必需依赖）

以下工具均为可选项，**不会**随 RecallLeaf 核心包强制安装或打包：

| 工具 | 用途 | 许可证 | 是否必需 |
| --- | --- | --- | --- |
| `pywebview`（`pip install -e ".[desktop]"`） | 可选：提供原生 OS WebView 窗口宿主；未安装时自动回退到 Edge/Chrome `--app` 或默认浏览器 | BSD-3-Clause | 否（自动探测降级） |
| `pystray` + `Pillow` | 可选：在 macOS / Linux 桌面环境提供系统托盘图标；Windows 已内置零依赖 Win32 `ctypes` 托盘 | LGPL-3.0 / HPND | 否（未装时保持主窗口与优雅退出） |
| `mcp`（官方 Python MCP SDK） | 可选：运行 `test_official_sdk_over_real_backend` 集成测试 | MIT | 否（缺失时自动跳过） |
| `Node.js` + `Playwright` + Edge/Chromium | 可选：运行 `public_memory/ui/browser-check.cjs` 浏览器验收 | MIT / Apache-2.0 | 否（独立脚本按需运行） |
| `setuptools` | 构建或 `pip install -e .` 安装可编辑包 | MIT | 仅安装模式需要 |

## 4. 版权与素材干净性声明

- 所有内置矢量品牌标识与图标均由 `public_memory/ui/brand.js` 通过标准几何路径原创绘制，桌面图标由 `public_memory/desktop_icon.py` 在用户本机数据目录运行期确定性生成，不引用第三方图标库、不嵌入受版权限制字体文件，源码树零二进制大文件。
- 所有示例与测试数据均为 100% 虚构合成内容（如「青杉手账」「林澄」「砚青」「阿禾」），不包含任何真实个人记录或私有项目内容。

## 公开资产的运行时边界

本次公开候选仅含 Apache-2.0 应用源码、文档、脚本和虚构示例，不包含 CPython、Visual C++ DLL、Electron 或其他二进制运行时。用户可独立获取上游 Python；上游许可与第三方分发条款独立于 RecallLeaf。详见 [运行环境说明](../RUNTIME-ACQUISITION.md)。

两幅 README 配图是为本项目原创绘制的静态矢量图，仅作说明，不嵌入字体文件或私人素材。

