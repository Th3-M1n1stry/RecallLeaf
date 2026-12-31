# Changelog

## 0.3.0 Windows release-preparation (packaging only)

- Improved Windows launch, localized errors, and local setup from an independently downloaded official Python ZIP; public package contains no binary runtime.
- Added a guided offline restore launcher using the existing snapshot utility; Windows UI identifies Command Prompt for advanced copied commands.


All notable changes to **RecallLeaf (续页)** are documented in this file.

## [0.3.0] - Public Beta Candidate (Pre-Release)

### Consumer-First Daily-Use UX
- **First Launch & Demo Lifecycle**: Elevated the 1-minute「青杉手账」fictional
  demo tryout on the Home page, added a collapsible「30 秒看懂续页」beginner FAQ,
  and added safe 1-click「清空示例档案」(`POST /owner/demo/clear`) that strictly
  deletes only records tagged `"演示样本"` without touching user records.
- **Plain-Language Privacy Posture & Presets**: Added a live「当前隐私安全状态」
  posture banner, clickable built-in scenario preset cards, real live 4-channel
  counters, and progressive disclosure (`<details>`) for advanced batch filters.
- **Archive Browsing, Search & Continuous Reading (续读)**: Added a persistent
  「继续上次阅读」bookmark strip at the top of Archive, live search match counts,
  quick filter chips (全部 / 敏感保护 / 待确认归属 / 示例档案), instant clear
  control, and human-friendly thread titles & dates.
- **Guided 3-Step Agent Connection Flow**: Added a direct「下一步：打开连接配置向导」
  button in the one-time token panel, 3-step plain-language per-platform paste
  guidance inside the wizard, and a direct「测试这位助手现在能看到什么」preview
  shortcut.
- **Everyday Launch, Backup & Friendly Error Messages**:
  - Upgraded `Start-RecallLeaf.cmd` (UTF-8 `chcp 65001`, Python 3.11+ detection
    with install tips, friendly port-busy guidance) and `start-recallleaf.sh`.
  - Added interactive console `s` (status summary, zero token output) and `h`
    (help) shortcuts alongside `o` (reopen) and `q` (quit).
  - Enriched `/owner/snapshots/restore-command` with `data_path` and 3-step
    plain-Chinese `steps[]`, paired with a dedicated `#restoreGuideDialog` modal.
  - Added centralized plain-Chinese error translator `friendlyError()` in
    `public_memory/ui/app.js` and plain-Chinese stderr guidance in
    `public_memory/snapshot.py` (stdout remains pure JSON).
  - Defaulted empty `export_dir` in local static Web Sync to
    `<db_dir>/web_sync_export`, and returned HTTP `409` (`web_sync_disabled` /
    `kill_switch_paused`) after owner auth passes so disabled exports never lock
    out the owner UI session.
  - Added `docs/quick-start.md` for non-technical beginners.

### UI-to-Backend Schema & Interaction Fixes (from 0.2.0)
- Fixed `renderPrivacyOverview()` to read the real `store.privacy_overview()`
  payload (`summary`, `channels[]`, `agents[]`) so live 4-channel counts and
  audit totals display accurately instead of zeros.
- Fixed all 4 `source_reliability` dropdowns and `reliabilityLabel()` to use the
  validated backend enum (`original`, `supplement`, `derived`, `unverified`)
  instead of invalid `summary`/`inferred`.
- Fixed `openEvidenceVerify()` to match real backend `version_binding_status`
  values (`unpinned_legacy`, `pinned_mismatch`, `own_attachment`,
  `pinned_missing`, `unpinned_missing`, `not_applicable`) so the one-click
  「一键锚定原件版本」button appears properly for unpinned legacy links.
- Fixed `renderThreadsDirectory()` to read `first_title`, `first_at`, `last_at`,
  `gap_count`, `participants`, and `has_attachments`.
- Fixed `renderBatchCenter()` to read `operation_type`, `summary`,
  `affected_count`, `skipped_protected_count`, `channels`, and `undone`.
- Fixed `renderRulesAndPresets()` to read plural rule criteria (`folders`,
  `record_kinds`, `participants`, `source_reliabilities`, `date_from`,
  `date_to`) and `preset.builtin`.
- Guarded disabled/paused Web Sync exports in UI state and `setBusy()`.

## [0.2.0] - Candidate (Pre-Release)

### Brand & Visual Identity
- Introduced the independent **RecallLeaf (续页)** visual system replacing the
  0.1.x transitional styling: turned book page + botanical leaf vector emblem
  rendered cleanly via DOM SVG elements (`public_memory/ui/brand.js`, zero
  remote assets or data URIs).
- Added dual editorial themes: **Warm Paper & Forest (暖纸森林)** for daytime
  reading and **Pine Ink Night (松墨夜读)** for night reading, plus an in-UI
  theme switcher (`跟随系统 / 暖纸日间 / 松墨夜间`) persisted in local SQLite
  `settings` (zero browser storage).
- Elevated the core product statement: 「你可以更换 AI，而不必一次次重新介绍自己。」

### Consumer-First Product Experience
- Redesigned first-launch onboarding with a 3-step loop and an optional 1-click
  fictional starter archive loader (`POST /owner/demo/load`,「青杉手账」) so
  new users can explore continuous reading, version-pinned evidence, unknown-author
  prompts, and sensitive protection safely.
- Added plain-language copy across Archive, Bridge, and Privacy Console while
  preserving every existing keyboard/screen-reader accessibility and DOM contract.

### Privacy & Authorization Center (Schema v8)
- Added 4-channel local-first privacy architecture (`local_read`, `web_sync`,
  `mcp_share`, `cloud_analysis`) enforced across REST, MCP stdio/HTTP, cloud
  gateway, and local static export.
- Added multi-dimensional record filtering (`folder`, `tags`, `participants`,
  `record_kind`, `source_reliability`, `date_from`, `date_to`, `query`) with
  select-all / invert / clear, pre-execution impact preview, batch grant/revoke/
  override, and **Undo Last Batch Operation** (`POST /owner/privacy/batch/undo`).
- Added long-term `privacy_rules` supporting `auto_apply_future` (for
  owner-confirmed records only; never auto-granting unreviewed Agent imports)
  and optional `retroactive` application.
- Enforced strict precedence: `explicit_deny` > `sensitive_exclude` >
  `explicit_allow` / manual grant > `privacy_rules` allow > `default_deny`.
- Added built-in and custom `permission_presets` and per-Agent `model_name`,
  `device_name`, and `allowed_channels` controls.
- Added plain-language `privacy_overview` summarizing 4-channel counts and
  actual historical access/denial statistics from the audit log.
- Added default-OFF local static Web sync export channel (`public_memory/web_sync.py`),
  exporting only explicitly authorized `web_sync` records to a local directory.

### Memory Quality & Archive Integrity
- Upgraded evidence verification to 4 axes (`current_bytes_status`,
  `version_binding_status`, `quote_status`, `locator_status`), automatically
  pinning `original_sha256` and `original_record_version` on creation/import,
  explicitly reporting `verified_unpinned_version`, and adding one-click
  `POST /owner/evidence/pin`.
- Added `source_reliability` (`original` / `summary` / `inferred` / `unverified`),
  unknown-author flagging (`needs_attribution_prompt`), and one-click owner
  attribution confirmation (`POST /owner/records/confirm-attribution`).
- Added Continuous Threads Directory (`GET /owner/threads`), paginated thread
  reading (`offset`/`limit`), and persistent reading bookmarks
  (`POST /owner/threads/bookmark`).
- Added non-destructive `record_revisions` preserving every prior version with
  line-by-line diffs (`GET /owner/records/revisions`) plus `supersedes_record_id`
  and `correction_note`.

### Open-Source Readiness
- Adopted **Apache-2.0** license (`LICENSE`, `NOTICE`, `CONTRIBUTING.md`,
  `SECURITY.md`, `CHANGELOG.md`, `docs/user-guide.md`, `docs/privacy-and-rules.md`,
  `docs/dependencies-and-licenses.md`, `docs/release-checklist.md`, and
  `examples/synthetic-archive-v2.json`).

## [0.1.8] - Verified Baseline
- Cross-Agent source conflict privacy isolation, strict `source_conversation_ref`
  source boundaries, exact `record_ids` + `expected_versions` batch review
  confirmation, and Windows test reliability fixes (`105/105` Windows + Edge verified).
