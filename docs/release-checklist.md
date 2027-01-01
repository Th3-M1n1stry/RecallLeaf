0.6.1 Beta public release / 0.6.1 Beta 公开版：独立 Windows 与 Edge 验收已完成，当前状态见 README；以下保留候选阶段的技术说明及历史测试边界。

# 续页 RecallLeaf 开源发布前检查清单（Pre-Release Checklist）

> **0.6.1 内部验收候选当前状态：**无头自动回归（159 通过 / 1 跳过 / 0 失败）与洁净审计（119 文件 / 0 告警）已通过；Windows 真实 Edge 零 CSP 与自定义背景复验、无 `PYTHONUTF8=1` 原样单测复验、可选原生 WebView、真实外部宿主、图形恢复向导 GUI、macOS/Linux GUI 与独立安全专项待实机完成。详见 [0.6.1 修订说明](../RELEASE-NOTES-0.6.1.md)。

> **0.4.0 BETA 历史状态：**最终整包未完成完整独立验收，本版 Codex、WorkBuddy 等外部宿主与剩余安全专项尚未验收。Windows 单项已实测内容和限制见[0.4.0 说明](../RELEASE-NOTES-0.4.0.md)。下文的旧版证据不代表本版通过。


> 这是后续稳定版的检查表，不是公测版已经全部通过的记录。0.3.0 公测的实际范围、未完成的 Codex 验证和安全检查见[本次公测说明](../RELEASE-NOTES-0.3.0.md)。

## 1. 干净性与隐私隔离

- [ ] 运行 `python3 -B tools/audit_public.py . --denylist <外部禁用词表>`，确认 `alerts: []`、`content_scan_pass: true`。
- [ ] 确认仓库内无任何真实个人数据、私有路径、真实邮箱/手机号、真实令牌、`.sqlite3`、`.pyc` 或 `__pycache__`。
- [ ] 确认所有新增文件均已登记在 `tools/audit_public.py` 的 `PUBLIC_TEXT_PATHS` 中。
- [ ] 确认前端 UI 无 `localStorage`、`sessionStorage`、`document.cookie`、`indexedDB`、`innerHTML`、`outerHTML`、外部字体/CDN 或内联 SVG 标签字面量。

## 2. 许可与开源治理

- [ ] `LICENSE`（Apache-2.0）、`NOTICE`、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`、`pyproject.toml` 许可标识一致。
- [ ] 稳定版前核实私密漏洞反馈通道可用；不要公开邮箱占位符或私人联系方式。
- [ ] 确认仓库仅包含零第三方运行时依赖的纯标准库实现，并核对 `docs/dependencies-and-licenses.md`。

## 3. 自动化与实机回归验收

- [ ] 本机完整运行 `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v`，全量通过（无失败、无意外跳过）。
- [ ] Windows 实机安装官方 `mcp` Python SDK 后复验全部测试（确认 `test_official_sdk_over_real_backend` 通过）。
- [ ] Windows + Edge 实机运行 `node public_memory/ui/browser-check.cjs`，验证 6 种视窗宽度、明暗双主题切换、零横向溢出、零 CSP/外部请求与完整业务流。
- [ ] 使用真实 v7 合成旧库验证自动升级到 v8（自动生成 `pre-upgrade` 快照 + 完整迁移 + 离线安全回退不复活已撤销令牌）。

## 4. 打包与独立 Git 历史

- [ ] 在全新独立的干净 Git 根目录（无私有历史对象与 alternates）建立提交。
- [ ] 记录候选压缩包 SHA-256 与文件清单，由维护者人工签核后再决定公开发布时机。
