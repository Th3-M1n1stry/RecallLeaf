# 用户自行获取 Python 的说明

本公开资产仅分发 RecallLeaf 源码、文档、Windows 启动/准备脚本及虚构示例，不包含 CPython、VC++ DLL 或其他可执行运行时。用户可以选择已有的 Python 3.11+、官网安装版，或自行取得官网 Windows x64 嵌入包。它们的许可均独立于 RecallLeaf 的 Apache-2.0 应用源码许可。

- 官方 3.14.11 发行日期：2026-12-08；截至验收时是 3.14 支持线最新维护版。
- 官网发布页：https://www.python.org/downloads/release/python-31411/
- 官方 x64 嵌入 ZIP：https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip
- SHA-256：52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964
- upstream SPDX：https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip.spdx.json
- 上游签名资料：https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip.sigstore

`Prepare-Local-Runtime.cmd` 仅处理用户自己下载且放在程序旁边的上述固定 ZIP；校验 SHA-256，展开后校验 Authenticode（签名者必须为 Python Software Foundation），把官方文件保留在本地并增加应用目录的模块查找路径。若校验失败即停止，不绕过系统安全提醒。不会自动下载 Python 或变更系统安全设置。用户可以使用官方正常安装，不必运行准备脚本。正式发行前维护者须再次确认所选版本仍适合支持与维护。

用户获取的运行时与下载 ZIP、本机档案、备份和缓存都不属于公开仓库或发行资产；请勿提交或重新打包这些文件。Python 官方许可： https://docs.python.org/3/license.html 。微软运行时条款如涉及，由上游分发来源及适用许可管理；本项目不以复制 Python ZIP 内容的方式主张二进制再分发权。

