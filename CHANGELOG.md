# Changelog

## [0.6.1-candidate] – Strict-CSP zero inline styles, explicit attachment filenames & Windows encoding/teardown polish | 2026-12-31

Targeted polish candidate built on real-machine-accepted 0.6.0 without altering the approved warm-paper forest-green visual direction or relaxing CSP. [Release notes](RELEASE-NOTES-0.6.1.md).

- **Zero CSP inline-style violations (`style-src 'self'` preserved)**: Replaced all 26 static `style="..."` attributes in `public_memory/ui/index.html` and 2 dynamic `.style.*` mutations in `public_memory/ui/app.js` with external stylesheet classes in `public_memory/ui/style.css`; hardened `.hero.has-custom-backdrop` contrast overlay across all scenes and extended `public_memory/ui/browser-check.cjs` to enforce zero console + DOM `securitypolicyviolation` events across custom PNG backdrop upload, rendering, and clear.
- **Always-visible real attachment filenames**: Updated `libraryRowNode()` and `recordNode()` in `public_memory/ui/app.js` so archive cards with non-empty body/summary still explicitly render `.file-row-file` (`原件：<filename> · <size>`) and home badges display the attachment filename, with updated `browser-check.cjs` assertions for `original.dat` and `sample.md`.
- **Windows UTF-8 CLI output without `PYTHONUTF8=1`**: Added safe `stdout`/`stderr` UTF-8 reconfiguration in CLI entrypoints (`snapshot.py`, `server.py`, `desktop.py`, `gateway.py`, `restore_gui.py`, `Restore_RecallLeaf.py`, `Run-RecallLeaf.py`) without altering `mcp.py` binary JSON-RPC framing or in-process `io.StringIO` capture, and added explicit UTF-8 decoding in subprocess tests.
- **Race-free HTTP server & test teardown lifecycle (eliminates Windows `WinError 10038`)**: Added `_serving_active`, `_serving_started`, and `_serving_done` tracking to `MemoryHTTPServer.serve_forever()`, introduced `DesktopAppSession.start_http_thread()`, synchronized shutdown-before-close in `DesktopAppSession.stop()` (while preserving non-deadlocking pre-serve `stop()` and normal runtime behavior), and updated the 6 desktop tests in `tests/test_recallleaf_040_desktop.py` and `tests/test_recallleaf_050_hardening.py`.

## [0.6.0-candidate] – Modern warm-paper experience, 5-space task IA, and Surface-Max P1 desktop lifecycle fix | 2026-12-31

Independent runnable candidate built on 0.5.0 Candidate and independent Surface-Max Windows real-machine acceptance findings. [Release notes](RELEASE-NOTES-0.6.0.md).

### Desktop Window Lifecycle P1 Fix & Platform / SDK Compatibility
- **Isolated desktop window cleanup on quit & restore handoff**: `DesktopAppSession.close_app_window()` now closes RecallLeaf's own isolated Edge/Chrome `--app` window/process on `request_quit()`, `stop()`, and strictly before `_launch_restore_after_shutdown()`—sending graceful Win32 `WM_CLOSE`, terminating tracked PIDs (`/PID <own_pid> /T /F`), and matching only exact isolated `desktop-profile` main windows (`_parse_isolated_profile_pids_json()`, never `/IM`, never touching user's regular browser). Also fixed a `BaseServer.shutdown()` deadlock when `stop()`/`request_quit()` is invoked before `serve_forever()` enters.
- **Windows & official MCP Python SDK 2.4.1 test compatibility**: Made the Bash launcher syntax test gracefully skip when `bash` is absent on Windows (`tests/test_recallleaf_050_hardening.py`) and updated `tests/test_mcp.py` to accept both MCP SDK v1 (`camelCase`) and v2.4.1+ (`snake_case`) response attributes.
- **Version alignment across launchers & docs**: Synchronized stale `0.3.0`/`0.4.0`/`0.5.0` headers across `Run-RecallLeaf.py`, `Start-RecallLeaf-Desktop.cmd`, `Start-RecallLeaf-Web.cmd`, `windows_help/welcome.txt`, root READMEs/Windows guides, and `docs/*.md`.

### Modern Warm-Paper Forest-Green UI & 1366×768 First-Fold Ergonomics
- **Five task-oriented destinations**: Reorganized the interface around ordinary-user tasks: `此刻` (Home), `回忆` (Memories), `档案` (File Library), `记忆馆` (Memory Hall: Agents / Grants & Handoff / Agent Notes), and `设置` (Settings: Appearance / Recording / AI & Handoff / Privacy & Grants / Device & Runtime / Storage & Backup / Advanced & Help).
- **1366×768 first-fold composer & live real-action rail**: Compact panoramic hero (`#heroBanner`, 4 procedural scenes + owner-uploaded PNG/JPEG/WebP backdrop via `/owner/ui/backdrop` with magic-byte XSS rejection and CSP isolation), immediate above-the-fold quick composer, live `#homeActionBar` surfacing real connection/pending-review/backup/kill-switch states from `GET /owner/system/health` (embedded in `/owner/state`), and default-collapsed `#importDrawer` on the File Library view.
- **Non-mixed 5-category File Library & inline warm-paper reader**: Added `GET /owner/library/summary` separating personal notes (`条`), original files (`份文件`), conversation threads (`段会话`), agent imports (`条`), and agent notes (`篇`); added master-detail `#librarySplit` + sticky warm-paper `#libraryReader` with safe UTF-8/GB18030 inline attachment preview (`GET /owner/attachment/<id>/preview`, 128 KiB cap, honest `binary_download_only` for binaries) and 4 inspection layers.
- **Zero-migration compatibility**: Preserved `SCHEMA_VERSION = 8` and `journal_mode = DELETE`; compatible with 0.2.0 / 0.3.0 / 0.4.0 / 0.5.0 databases without migration.

## [0.5.0-candidate] – Long-archive scaling, privacy & handoff hardening, and cross-platform fixes | 2026-12-31

Candidate build prepared from published `v0.4.0-beta` (`a4cccfc`) for independent verification. [Release notes](RELEASE-NOTES-0.5.0.md).

### Security & Privacy Hardening
- **Single-use loopback launch tickets**: Desktop and web browser launches now pass a short-lived (30 s), single-use `#ticket=` redeemed via `POST /owner/session/redeem` (audit-logged as `owner.session.redeem`) instead of exposing the session-long `owner_token` in OS process command-line arguments (`--app=...`). Direct `#<owner_token>` activation remains supported for compatibility.
- **Channel enforcement on Agent notes**: `agent_list_notes` and `agent_read_note` now enforce `allowed_channels` (`local_read`, `mcp_share`, `cloud_analysis`) across local API, MCP HTTP, and Cloud Gateway with persistent `channel_denied` audit entries.
- **Full 5-tier protection in Switch-AI handoff**: `handoff_agent_grants` now enforces both single-record overrides and active `privacy_rules` across the target agent's allowed channels (preventing rule bypass when copying excerpts from a local assistant to a cloud assistant).

### Long-Archive Scaling & Reading Experience
- **SQLite secondary indexes (zero-migration `SCHEMA_VERSION = 8`)**: Added 10 idempotent secondary indexes (`records`, `grants`, `record_privacy_overrides`, `note_grants`, `agent_notes`, `audit`) applied post-migration while preserving `journal_mode = DELETE` for Windows offline restore safety.
- **Eliminated N+1 queries and redundant scans**: Replaced per-record protection SQL queries in `search()`, `read()`, `_build_brief()`, and `preview_agent_search()` with joined metadata + O(1) override lookup; eliminated 3x redundant full-table record loads in `GET /owner/state`; switched desktop tray status snapshots to lightweight SQL `quick_counts()`.
- **Whole-thread search, automatic bookmark page jump & archive pagination**: `GET /owner/thread` now supports whole-thread `q=` search and `jump_to_bookmark=1` automatic bookmark page calculation, fixing cross-source pagination counts. The archive list now renders in 40-item windows with 120 ms debounced search.

### Cross-Agent Continuous Memory & Cross-Platform Compatibility
- **Switch-AI note handoff & active-source guard**: `POST /owner/agents/handoff-grants` and the UI card now optionally include active cross-Agent handoff notes and `handoff`-type notes authored by the source agent (version-locked inside `preview_id`, respecting target `notes_read` scope), and filter the source dropdown to active agents only.
- **Live MCP bridge probe (`--probe`)**: Added `python -m public_memory.mcp --probe` for live loopback/token/kill-switch diagnostics without printing secrets, plus updated Connect Wizard guidance.
- **Cross-platform polish**: Fixed macOS Bash 3.2 `set -u` empty-array error in `start-recallleaf.sh`, unblocked macOS `pystray` tray backend, restricted POSIX `desktop-profile` permissions (`0700`) with 4 s double-spawn deduplication, and added `store.close()` in `CloudAgentGatewayServer.server_close()`.

## [0.4.0-beta] – Windows desktop and local web | 2026-12-31

Test release, not a stable build. [Release notes, downloads and test coverage](RELEASE-NOTES-0.4.0.md).

- Fixed Windows batch startup, including paths containing spaces. Starting again now targets the same desktop window rather than launching a second copy.
- File selection now supports multiple files, and the preview button becomes available as soon as a batch is ready. Dropping more files onto the desktop shortcut stages file names without importing the original or replacing an unsaved edit.
- An owner can preview exactly which active excerpts move to another assistant before confirming. Changing the selections or grants invalidates the previous preview; no credentials move.
- Independent Windows component checks covered the desktop launcher, browser workflows and offline command-line restore. The final combined distribution has not had a complete end-to-end run. Current-version external hosts, other desktop platforms and the independent security assessment remain unverified.

### Lightweight Local Desktop Client & System Tray
- Added zero-mandatory-dependency desktop shell (`public_memory/desktop.py`,
  `recallleaf/desktop.py`) sharing the exact same local archive core and UI with
  lightweight web mode: optional `pywebview` native window -> Edge/Chrome `--app`
  isolated `desktop-profile` window -> default browser fallback (`headless` for CI).
- Added native Windows Win32 `ctypes` `Shell_NotifyIconW` system tray
  (`public_memory/desktop_tray.py`, with optional `pystray` and testable headless
  backends) supporting Open Window, Open Web, Kill-Switch toggle, 1-click Snapshot,
  Open Data Folder, and Safe Quit.
- Added pure-stdlib deterministic forest-green turned-page/leaf PNG + multi-size
  `.ico` generator (`public_memory/desktop_icon.py`) and `/favicon.ico` serving
  with zero binary files committed in source.
- Added single-instance `0600` `.recallleaf-desktop-<port>.json` wake nonce
  (`POST /desktop/wake`), `POST /owner/desktop/action`, and on-demand
  `GET /owner/desktop/info` (keeping `/owner/state` free of full local paths).
- Added `Start-RecallLeaf-Desktop.cmd`, `Start-RecallLeaf-Web.cmd`, and
  `Create-Desktop-Shortcut.cmd`, updated `Run-RecallLeaf.py` and
  `start-recallleaf.sh`, and persisted `close_behavior` (`tray`|`exit`) in SQLite.

### Drag-and-Drop Universal Import, Long-Archive Reading, Offline GUI Restore & Handoff
- Added drag-and-drop single/batch import zone, OS-dropped file safe staging banner,
  and 1-click「复制给 AI 助手整理指令」prompt while preserving strict separation of
  originals, personal facts, and AI notes.
- Upgraded archive search & long-thread reading with multi-term safe `<mark>`
  highlighting, date sorting, `/` search shortcut, in-thread search, sidebar TOC,
  persisted `reader_font_size` (`normal`|`large`), and pinned `reading_bookmarks`.
- Added forest-green Tkinter offline graphical snapshot restore wizard
  (`public_memory/restore_gui.py`, automatic CLI fallback) delegating to canonical
  `public_memory/snapshot.py restore --archive-id ... --yes`, plus desktop verified
  shutdown-and-handoff and `GET`/`POST /owner/snapshots/verify`.
- Added cross-Agent grant handoff (`POST /owner/agents/handoff-grants`, dry-run +
  apply, strictly skipping `sensitive_exclude`/`explicit_deny` and never copying
  tokens) and Privacy Console「助手视角透视镜」.
- Preserved `SCHEMA_VERSION = 8` for seamless compatibility with `v0.3.0-beta` DBs.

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
