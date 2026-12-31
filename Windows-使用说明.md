# Windows 使用指南（续页 RecallLeaf 0.4.0 Beta 桌面端 + 轻量网页）

Windows-Light 是轻量源码发行包，不内置 Python、DLL 或其他可执行运行时。请使用本机 Python 3.11+，或按本文指引自行取得官方运行时。采用 Apache-2.0 的 **RecallLeaf 应用源码** 与用户自行获得的 Python 及其第三方组件分别授权。

## 三步开始

1. 完整解压整个 ZIP 到自己的文件夹；不要直接在 ZIP 预览窗口运行。
2. **桌面端（推荐）**：双击 `Start-RecallLeaf-Desktop.cmd` 打开独立桌面窗口；Windows 托盘可在右下角通知区域（含折叠图标）查看（也可双击 `Create-Desktop-Shortcut.cmd` 生成带森林绿图标的桌面快捷方式）。已安装 Python 3.11 或以上版本会自动识别，无需 pip 安装任何第三方包。
3. **轻量网页版**：若偏好直接在默认浏览器标签页打开，双击 `Start-RecallLeaf-Web.cmd` 或 `Start-RecallLeaf.cmd`。桌面端和网页版使用同一份本机档案库；桌面端运行时，直接通过其「在浏览器中打开网页版」入口即可共享当前服务，不需要再启动第二个服务。首次使用可加载「青杉手账」虚构样本，体验随手记、拖放导入、长档案检索续读与隐私控制台。

## 没有 Python？二选一

**推荐：官网安装版。** 双击 `Open-Official-Python.cmd` 打开 [Python 官网发行页](https://www.python.org/downloads/release/python-31411/)。选择适合电脑的 Windows 安装程序，按官网程序提示安装；如果安装器提供“Add python.exe to PATH”，可勾选。完成后重新双击 `Start-RecallLeaf-Desktop.cmd`。用户自行接受 Python 运行环境的条款，续页不会代替你安装。

**可选：x64 不安装 Python 的方式。** 在 [同一官方发行页](https://www.python.org/downloads/release/python-31411/) 自行下载 [Windows embeddable package (64-bit)](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip)，要求文件名为 `python-3.14.11-embed-amd64.zip`。将 ZIP 放到续页程序文件夹，与 `Start-RecallLeaf.cmd` 同级，不要手工解压。双击 `Prepare-Local-Runtime.cmd`，它会先核验固定官方 SHA-256，再提取到新的本机目录并检查 Python.exe 的 PSF 数字签名；不会自动联网下载、不覆盖已有 runtime。完成后双击 `Start-RecallLeaf-Desktop.cmd` 或 `Start-RecallLeaf.cmd`。此方式限定 Windows x64；若不能验证签名或用其他架构，使用官网正常安装版。（注：嵌入版 Python 不含 Tkinter，离线恢复向导会自动回退至交互式终端模式。）

官方 SHA-256：`52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`（仅适用于此 3.14.11 x64 嵌入 ZIP，不是普通安装程序；其他版本的哈希不可混用）。公开包没有分发这个运行时，用户自己获取的 Python 使用其原有许可证和组件条款；本地生成的 runtime 和官方 ZIP 不应再次提交到项目仓库或发行包。

## 日常使用（桌面端与托盘）

- **单实例防冲突**：续页桌面端已在运行时，再次双击桌面图标（或把文件拖放到桌面图标上）会向同一档案服务发送唤醒请求；Windows 已有独立窗口时优先复用该窗口。
- **关闭窗口与系统托盘**：默认关闭桌面窗口时最小化到右下角系统托盘（保持本机 AI 记忆桥在线）；右键托盘图标设计上可打开窗口、在浏览器同步打开网页版、切换紧急熔断、创建安全快照、打开本机档案文件夹或安全退出。你也可在「隐私控制台 → 桌面客户端与本机档案设置」随时改为「关闭窗口时直接安全退出」。
- **拖放文件**：直接拖到启动脚本或快捷方式可登记待导入文件名；界面出现提示后，将文件拖入「人生档案」的虚线框或点选文件，预览并确认才会实际导入。图标拖放本身不会读取文件正文或自动入库。若同窗唤醒后暂未显示新提示，可重新打开档案页或直接使用文件选择器。
- **轻量网页终端模式**：使用 `Start-RecallLeaf.cmd` 或 `Start-RecallLeaf-Web.cmd` 时保留启动窗口；页面误关后输入 `o` 回车重开，输入 `q` 回车或按 `Ctrl+C` 安全退出。
- **安全提示**：如果 Windows 显示安全警告，先核验来源、发布者；不要跳过系统警告。

## 升级和离线安全恢复

先在续页「隐私控制台 → 本机备份快照与安全回退」创建快照，安全退出旧版本后，将新包解压到另一个文件夹。0.4.0 沿用 `v0.3.0-beta` 与 `0.2.0` 的本机数据库结构（schema v8），默认档案保存在 `%LOCALAPPDATA%\RecallLeaf\memory.sqlite3`（某些历史版本会沿用已存在的 MnemosynePublic 公版数据目录），与程序文件夹分离。保留原程序和升级前快照直至验证正常。

恢复时，先退出续页再双击 `Restore-RecallLeaf.cmd`。桌面端还提供校验快照后移交给独立图形恢复向导的入口（Beta 阶段该完整 GUI 交接尚待实机复验；需要可靠回退时先完全退出，再运行恢复脚本）：确认目标档案路径、选择快照、明确输入 `RESTORE` 后才会执行。后端始终调用续页规范的离线恢复流程，先留存回退前保护快照，且会使原有助手令牌失效、清除恢复可能重新引入的旧授权。高级用户从页面复制恢复命令时，请使用 Windows 命令提示符 CMD，不是 PowerShell。

## 卸载

退出续页后，只删除解压出来的程序文件夹（及可选创建的桌面快捷方式）；自己记录的档案和备份仍留在原处。程序不安装 Windows 服务、驱动，不需要修改注册表。若另行安装了官方 Python，可在确认其他应用程序不依赖它后，从 Windows 的应用设置卸载。

## macOS / Linux

使用系统或官网下载的 Python 3.11+，运行 `./start-recallleaf.sh --desktop`（或不带参数，默认桌面模式）或 `./start-recallleaf.sh --web`（轻量网页模式）。Windows 本地运行时准备助手不适用于其他系统。更多细节见 `docs/desktop-client.md`。


## Beta 验收说明

本轮已在实际 Windows 电脑验证独立 Edge 应用窗口启动、带空格文件名参数、已有窗口复用、Win32 托盘注册及控制器暂停/恢复与创建快照、快捷方式及图标生成、窗口关闭后本机服务仍保留，以及 CLI 离线恢复虚构档案。完整托盘右键菜单逐项操作、关闭窗口直接退出、Tkinter 恢复 GUI、可选原生 WebView、macOS/Linux 图形环境以及本版本真实第三方 Agent 接入与剩余安全专项检查尚未完成。请先使用虚构或低敏感资料试用，不要把 Beta 当作私人资料的唯一备份。
