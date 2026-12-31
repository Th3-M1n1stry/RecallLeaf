# Windows 使用指南（续页 RecallLeaf 0.3.0）

这是轻量源码公测准备包，不包含 Python、DLL 或其他可执行运行时。采用 Apache-2.0 的 **RecallLeaf 应用源码** 与用户自行获得的 Python 及其第三方组件分别授权。

## 三步开始

1. 完整解压整个 ZIP 到自己的文件夹；不要直接在 ZIP 预览窗口运行。
2. 双击 `Start-RecallLeaf.cmd`。已安装 Python 3.11 或以上版本会自动识别；无需 pip 安装第三方包。
3. 浏览器自动打开续页。首次使用可加载虚构样本，一键搜索、浏览和随手记。

## 没有 Python？二选一

**推荐：官网安装版。** 双击 `Open-Official-Python.cmd` 打开 [Python 官网发行页](https://www.python.org/downloads/release/python-31411/)。选择适合电脑的 Windows 安装程序，按官网程序提示安装；如果安装器提供“Add python.exe to PATH”，可勾选。完成后重新双击 Start-RecallLeaf.cmd。用户自行接受 Python 运行环境的条款，续页不会代替你安装。

**可选：x64 不安装 Python 的方式。** 在 [同一官方发行页](https://www.python.org/downloads/release/python-31411/) 自行下载 [Windows embeddable package (64-bit)](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip)，要求文件名为 `python-3.14.11-embed-amd64.zip`。将 ZIP 放到续页程序文件夹，与 Start-RecallLeaf.cmd 同级，不要手工解压。双击 `Prepare-Local-Runtime.cmd`，它会先核验固定官方 SHA-256，再提取到新的本机目录并检查 Python.exe 的 PSF 数字签名；不会自动联网下载、不覆盖已有 runtime。完成后双击 Start-RecallLeaf.cmd。此方式限定 Windows x64；若不能验证签名或用其他架构，使用官网正常安装版。

官方 SHA-256：`52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`（3.14.11 的 x64 嵌入 ZIP，不是普通安装程序；维护者应在正式发布前再次检查官网最新维护版本和哈希）。公开包没有分发这个运行时，用户自己获取的 Python 使用其原有许可证和组件条款；本地生成的 runtime 和官方 ZIP 不应再次提交到项目仓库或发行包。

## 日常使用

- 使用期间保留启动窗口；页面误关，在该窗口输入 o 再按回车，即可重开。
- 输入 q 再按回车正常退出；也可按 Ctrl+C。
- 若提示端口占用，先关闭当前运行的续页实例。
- 如果 Windows 显示安全警告，先核验来源、发布者；不要跳过系统警告。

## 升级和普通恢复

先在续页“本机备份快照与安全回退”创建快照，正常退出旧版本后，将新包解压到另一个文件夹。已安装系统 Python 可以直接启动；本地嵌入运行时方式需在新文件夹重新按上述步骤准备。默认档案保存在 `%LOCALAPPDATA%\RecallLeaf\memory.sqlite3`（某些历史版本会沿用已经存在的 MnemosynePublic 公版数据目录），与程序文件夹分离。保留原程序和升级前快照直至验证正常。

恢复时，先退出续页再双击 `Restore-RecallLeaf.cmd`，确认目标档案路径、选择快照序号，明确输入 RESTORE 后才会执行。直接回车取消。后端仍采用续页既有的离线恢复流程，并保存回退前备份。不要直接用旧版本打开已迁移的库；如需回退，按原版本说明使用升级前备份。高级用户从页面复制恢复命令时，请使用 Windows 命令提示符 CMD，不是 PowerShell。

## 卸载

退出续页后，只删除解压出来的程序文件夹；自己记录的档案和备份仍留在原处。程序不安装 Windows 服务、驱动，不需要修改注册表。若另行安装了官方 Python，可在确认其他应用程序不依赖它后，从 Windows 的应用设置卸载。

## macOS/Linux

使用系统或官网下载的 Python 3.11+，按项目说明运行 `./start-recallleaf.sh`。Windows 本地运行时准备助手不适用于其他系统。

