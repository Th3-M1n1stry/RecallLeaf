<p align="center"><img src="docs/visuals/recallleaf-cover.svg" width="100%" alt="RecallLeaf"></p>

<div align="center">

# RecallLeaf · 续页

**0.6.1 BETA · Your local archive and cross-assistant memory bridge**

**Pick up where you left off, even with a different AI.**

Local-first · Explicit permissions · Traceable sources · Your archive stays yours

[简体中文](README.md) · [Apache-2.0](LICENSE) · [Release](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.6.1-beta)

[Download Windows-Light](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Windows-Light.zip) · [Quick start](docs/quick-start.md) · [Release notes](RELEASE-NOTES-0.6.1.md)

</div>

> [!WARNING]
> Public beta, independently tested on Windows and real Edge, not a production security certification. Use fictional or non-sensitive records first, retain independent backups, and never expose the owner-console port publicly.

## What it does

RecallLeaf is a local memory layer, not a chatbot. Keep, read, search, organize and back up your records; share selected excerpts with assistants you choose, without handing them your entire archive.

- **Now:** quick notes, local status and customizable backdrop.
- **Memories:** timeline, reading continuity and conversation browsing.
- **Archive:** sources, attachments, search, master-detail reading and visible review status.
- **Memory Hall:** individual assistant permissions, revocation, handoff notes and separate import authorization.
- **Settings:** appearance, recording, handoff, privacy, devices, backup and advanced controls.

### Actual 0.6.1 interface (fictional data; UI in Chinese)

<img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/home-1366.png" width="100%" alt="Actual home interface">

<details open><summary>Archive reader and attachments</summary><img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/reader-1366.png" width="100%" alt="Actual archive interface"></details>

<details><summary>Privacy and permissions</summary><img src="https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/privacy-1366.png" width="100%" alt="Actual privacy interface"></details>

## What's new

Since the previous public 0.4.0 beta: five-space warm-paper forest-green UI, reading-first archive, customizable backdrop, source and attachment preview, local health diagnostics. Fixed isolated desktop-window exit/restore handoff, attachment filenames, Windows UTF-8 CLI and shutdown lifecycle. Strict CSP remains intact.

## Get started

1. Download and extract [Windows-Light](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Windows-Light.zip).
2. Use Python 3.11+ from [python.org](https://www.python.org/downloads/) if needed (no bundled runtime or DLLs).
3. Double-click `Start-RecallLeaf-Desktop.cmd` for the desktop window or `Start-RecallLeaf-Web.cmd` for web mode.

Developer options: [Source ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Source.zip), [unchanged tested candidate ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/RecallLeaf-0.6.1-Candidate.zip), or the offline wheel:

```bash
python -m pip install --no-index recallleaf-0.6.1-py3-none-any.whl
recallleaf-desktop
```

Create a local snapshot before upgrading. [Quick start](docs/quick-start.md) · [Desktop and backup guide](docs/desktop-client.md) · [Agent adapters](docs/integrations.md) · [SHA256SUMS](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.6.1-beta/SHA256SUMS.txt).

## Independent validation

| Area | Result |
| --- | --- |
| Windows Python 3.14 | 160 tests: 159 passed, one POSIX Bash environment skip; no PYTHONUTF8 override or thread errors |
| Real Edge | 30 light + 3 dark viewport checks, zero CSP violations, external requests, page errors or browser storage |
| Desktop | Actual isolated window quit and restore handoff; regular Edge windows preserved; space-containing path launcher HTTP 200 |
| Archive | Source and filename, byte-identical attachment round trip, permissions and revocation, custom backdrop upload/clear |
| Upgrade and rollback | 0.6.0 → 0.6.1 offline install, existing records, snapshot restore and downgrade verified |
| MCP | Official Python SDK 2.4.1 local stdio contract passed |

**Not yet independently verified:** actual external AI hosts (Codex / WorkBuddy etc.), optional native WebView, actual graphical restore wizard, macOS/Linux GUI, full embedded-runtime installer, and a dedicated independent security assessment. Adapter templates are not live host certifications.

[Privacy rules](docs/privacy-and-rules.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Please report usability feedback using fictional examples in [Issues](https://github.com/Th3-M1n1stry/RecallLeaf/issues). Never include private records or credentials.
