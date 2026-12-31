# 依赖与开源许可清单（Dependencies & Licenses）

## 1. 本项目许可

- **许可证**：Apache License, Version 2.0（详见根目录 `LICENSE` 与 `NOTICE`）
- **版本**：`0.3.0`

## 2. 核心运行时依赖

**零第三方运行时依赖（Zero Third-Party Runtime Dependencies）**。

`recallleaf` 与 `public_memory` 核心模块（本机管理服务、SQLite 持久化与 Schema 迁移、MCP stdio/HTTP 桥接、独立远程网关、隐私规则引擎、本机静态 Web 导出、快照与离线回退工具、前端 Web 界面）全部仅依赖 **Python 3.11+ 标准库** 与浏览器原生 Web API（HTML5 / CSS3 / Vanilla ES2022 / DOM SVG Namespace）：

- 数据库：`sqlite3`（Python 标准库）
- 网络与 HTTP：`http.server`、`urllib`、`ssl`、`socket`（Python 标准库）
- 密码学与安全摘要：`hashlib`、`hmac`、`secrets`、`base64`（Python 标准库）
- 前端界面：无 React/Vue/Tailwind 构建链、无外部字体 CDN、无外部图片或脚本、无浏览器存储依赖

## 3. 可选开发与验证工具（非运行时依赖）

以下工具仅用于可选的本地端到端验收测试，**不会**随 RecallLeaf 核心包安装或打包：

| 工具 | 用途 | 许可证 | 是否必需 |
| --- | --- | --- | --- |
| `mcp`（官方 Python MCP SDK） | 可选：运行 `test_official_sdk_over_real_backend` 集成测试 | MIT | 否（缺失时自动跳过） |
| `Node.js` + `Playwright` + Edge/Chromium | 可选：运行 `public_memory/ui/browser-check.cjs` 浏览器验收 | MIT / Apache-2.0 | 否（独立脚本按需运行） |
| `setuptools` | 构建或 `pip install -e .` 安装可编辑包 | MIT | 仅安装模式需要 |

## 4. 版权与素材干净性声明

- 所有内置矢量品牌标识与图标均由 `public_memory/ui/brand.js` 通过标准几何路径原创绘制，不引用第三方图标库或受版权限制字体文件。
- 所有示例与测试数据均为 100% 虚构合成内容（如「青杉手账」「林澄」「砚青」「阿禾」），不包含任何真实个人记录或私有项目内容。

## 公开资产的运行时边界

本次 GitHub 公测发行仅含 Apache-2.0 应用源码、文档、脚本和虚构示例，不包含 CPython、Visual C++ DLL 或其他二进制运行时。用户可独立获取上游 Python；上游许可与第三方分发条款独立于 RecallLeaf。详见 [运行环境说明](../RUNTIME-ACQUISITION.md)。

两幅 README 配图是为本项目原创绘制的静态矢量图，仅作说明，不嵌入字体文件或私人素材。
