<p align="center"><img src="docs/visuals/recallleaf-cover.svg" width="100%" alt="RecallLeaf: keep your memory, choose what your AI sees."></p>

<div align="center">

# RecallLeaf · 续页

**Pick up where you left off, even with a different AI.**

Your own digital archive, with a memory bridge for the assistants you choose.

Model-independent · Local-first · Permission-based sharing · Traceable sources

[简体中文](README.md) · **English**　|　`0.3.0 · Public beta`　|　[Apache 2.0](LICENSE)

[Download for Windows](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip) · [Source and checksums](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.3.0-beta) · [Beta notes](RELEASE-NOTES-0.3.0.md)

[Why RecallLeaf?](#why-recallleaf) · [Features](#five-spaces-for-your-memory) · [Agents](#memory-bridge) · [Privacy](#your-archive-your-permissions) · [Get started](#get-started)

</div>

---

## Why RecallLeaf?

We talk with AI about learning, writing, work and life. Over time, a conversation becomes valuable not only for the final answer, but also for the decisions, revisions, preferences and unfinished ideas that came before it.

That history can become scattered among chat windows, services and local files. Each new conversation or model may require you to explain everything again.

**RecallLeaf is not another chatbot. It is a separate memory layer, between you and the assistants you choose.**

- For you: a local archive to read, search, organize and back up.
- For your assistants: a permission-based way to retrieve relevant excerpts, receive a lightweight brief and leave attributable notes.
- For the future: your records need not be tied to one model provider.

Suppose you planned an autumn journal with one assistant. Next week a different assistant helps you proofread it. The next assistant needs the proof deadline, not a six-month transcript. RecallLeaf keeps the full archive for you and lets you share just that date.

<p align="center"><img src="docs/visuals/recallleaf-preview.svg" width="100%" alt="Illustrated preview: a two-part fictional journal conversation on the left; only the selected proof deadline is shared on the right."></p>

*Illustration, not a screenshot. The fictional journal is available in the app as sample data. The current application interface is in Chinese.*

## Who is it for?

| Your situation | What RecallLeaf offers |
| :--- | :--- |
| Keeping a private journal or knowledge collection | Everyday notes, original-file storage, a timeline and past discussions, with no AI connection required. |
| Working with several different assistants | One archive you control and selected excerpts for assistants you authorize. |
| Running a long research, learning or writing project | Connect discussions to decisions, source references and revisions. |
| Preserving a long-running dialogue with an assistant | Keep the original messages and attribution; let assistants create separate notes instead of rewriting your history. |

Rather than competing with every note-taking application, RecallLeaf focuses on conversation continuity, provenance and agent handoffs. Rather than asking you to adopt another model, it keeps your archive and sharing settings independent of the assistants you use.

## Five spaces for your memory

<details open>
<summary><strong>01 · 此刻 (Now)</strong>　Record today; return to yesterday</summary>

- Write a title, note and tags directly on the home page.
- Optional folders, participants and source-confidence labels help with later organization.
- An onboarding guide and seven entirely fictional journal records.
- Paper-light, pine-dark and system theme choices.

</details>

<details open>
<summary><strong>02 · 人生档案 (Archive)</strong>　Find, read and trace a memory</summary>

- Timeline, keyword search, quick tags and source filters.
- Read records in conversation order and place a bookmark to resume later.
- Keep revision history and inspect changes rather than silently replacing older text.
- Uncertain authorship, attribution and source details remain visibly marked.
- Verify original bytes, source-version anchors, quotes and locations separately.

</details>

<details open>
<summary><strong>03 · Agent 手记 (Agent Notes)</strong>　A place for an assistant's own contribution</summary>

When separately authorized, an assistant can write or revise its own notes: unsaid thoughts, reflections, suggestions, open questions and handoff notes. They are attributable AI-generated notes with revision history, not verified facts or edits to your original messages. Cross-agent access requires its own owner authorization.

</details>

<details open>
<summary><strong>04 · 记忆桥 (Memory Bridge)</strong>　Give the right assistant the right context</summary>

Create individual credentials and choose which excerpts each assistant can access. A startup brief, on-demand retrieval, controlled notes and generic imports are available through the interface. A setup guide provides configuration examples for compatible hosts.

</details>

<details open>
<summary><strong>05 · 隐私控制台 (Privacy)</strong>　See what is shared; change your mind</summary>

Inspect permissions for local reading, local static web export, MCP sharing and cloud-model analysis. Apply a scenario preset, filter records, preview bulk changes and undo them. Pause access, revoke individual credentials and create local archive snapshots.

</details>

### Bringing your existing material

RecallLeaf offers three generic import modes, without assuming a particular chat product:

| Mode | What it does |
| :--- | :--- |
| Original | Store selected bytes and their fingerprint without guessing or executing the contents. The current limit is 8 MiB per original file. |
| UTF-8 text | Store selected text as written, with its source. Useful for Markdown and TXT files. |
| Structured records | Import generic JSON containing records, dates, roles, tags, sources and conversation relationships. |

If you have archives from other applications, your trusted agent can interpret them and prepare generic records for review. An opaque DAT or other file can be retained as bytes. RecallLeaf does not claim to interpret every chat-export format.

[Sample import](examples/synthetic-archive-v2.json) · [User guide (Chinese)](docs/user-guide.md)

---

## Memory bridge

MCP (Model Context Protocol) is an open protocol for exposing tools to AI hosts. RecallLeaf provides configuration examples for MCP hosts; you can also share an authorized brief manually and import generic records without a live integration.

### A lightweight brief, not a full transcript

| Moment | What RecallLeaf can provide |
| :--- | :--- |
| Starting a new conversation | A **startup brief**: selected preferences, recent notes, active threads and authorized handoff notes. |
| Discussing something from the past | **On-demand retrieval**: focused queries for excerpts accessible to this specific assistant. |
| Finishing a task | **Agent notes**: independent reflections, suggestions and handoffs, where writing is separately authorized. |
| Bringing material back | **Controlled import**: an authorized assistant may submit records for owner review without gaining permission to read them back. |

### Connect one assistant

1. Create a dedicated credential for the assistant in **记忆桥**.
2. Choose a fictional example and grant only the needed excerpt and channels.
3. Open the connection wizard and follow the relevant host example.
4. Preview what the assistant can see, then try reading the fictional excerpt from the actual host.

If you only want to use the archive, skip this entire step. You do not need a RecallLeaf account or an AI API key.

### Integration status in this beta

| Platform or interface | Release 0.3.0 evidence |
| :--- | :--- |
| **WorkBuddy** | One ordinary search in the real client retrieved the specified authorized fictional record. This is not complete read/write validation. |
| **Codex** | Local stdio and remote configuration examples. The expected test result was not returned in this round, and desktop validation did not complete. |
| **Generic MCP clients** | Local stdio and Streamable HTTP examples; validate each actual host. |
| **Google Antigravity / DeepSeek Harness** | Configuration examples; no current release end-to-end host verification. |
| **ChatGPT** | Manual briefs and generic record imports. A remote Custom MCP design is documented, subject to host capabilities, HTTPS and separate authentication. Real end-to-end access is not verified in this round. |

Read tools such as `memory_brief`, `memory_search` and `memory_read` have permissions distinct from agent notes and imports. For parameters, host limitations and historical verification details, see the [integration guide](docs/integrations.md), [adapter examples](adapters/README.md) and [shared agent skill](adapters/shared/recallleaf-memory/SKILL.md).

---

## Your archive, your permissions

| Channel | Meaning |
| :--- | :--- |
| **Local reading** | You read originals and records on your computer. |
| **Local static web export** | Write explicitly allowed records to a chosen local folder, not an automatic internet upload. |
| **Local MCP sharing** | Give a chosen assistant authorized briefs or excerpts; history is not shared by default. |
| **Cloud-model analysis** | A separate opt-in for records intended for external models. |

Each assistant uses its own credential. Explicit denials and sensitive-record protections take precedence over general permission rules. Preview the impact of a bulk change before applying it; assistant imports remain pending review and do not automatically become shareable.

Revoke an excerpt, disable a credential or pause external access as needed. Revocation controls **future requests**, not text that a third party has already received. A local MCP client may still send its results to a remote model.

### Local data and backups

The core uses Python's standard library, SQLite and native browser technology. No external fonts, remote analytics scripts or third-party Python runtime packages are included. Local storage is not itself a claim of disk encryption or complete production security.

- Create a snapshot before upgrades, large imports or major edits.
- Stop the service before using the offline restore workflow.
- Do not expose the local owner console to the public internet.

[Privacy rules](docs/privacy-and-rules.md) · [Security policy](SECURITY.md)

---

## Get started

### Windows

1. Download the **[Windows-Light ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip)** and extract the whole archive.
2. Use Python 3.11 or later. If it is not installed, obtain it from [python.org](https://www.python.org/downloads/). For the optional user-supplied x64 local runtime, consult the bundled Windows instructions.
3. Double-click `Start-RecallLeaf.cmd`. The local management page opens in a browser.
4. In **此刻** (Now), click **1 分钟体验示例档案**. Try the seven fictional records: write a note, search for **秋季** (autumn), resume a conversation and place a bookmark. Remove demo records when you finish.

Keep the launcher window open. Enter `o` to reopen the manager, `s` for status or `q` to stop. The light package bundles no Python runtime or DLLs.

### macOS / Linux or developers

Unpack the [full source ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Source.zip), open a terminal in the source folder and run with Python 3.11+:

```bash
python3 -m recallleaf
```

A `start-recallleaf.sh` script is also included. Set `--data` to use a separate archive database, or `--port` to choose a local port. This beta's ordinary real-machine validation focused on Windows and Edge; other operating systems need further testing.

| Download | Intended use |
| :--- | :--- |
| [Windows-Light ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip) | Everyday users; includes the application, launchers and guides, without developer tests and tools. |
| [Source ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Source.zip) | Developers and users running directly from source; includes tests. |
| [SHA256SUMS](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/SHA256SUMS.txt) | Verify downloaded archives. |

[Quick start (Chinese)](docs/quick-start.md) · [User guide (Chinese)](docs/user-guide.md) · [All release assets](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.3.0-beta)

## FAQ

<details>
<summary><strong>Will it automatically know my old AI conversations?</strong></summary>

No. You explicitly choose what to import, or ask your own agent to organize and submit generic records. RecallLeaf does not automatically collect other applications' chat history.

</details>

<details>
<summary><strong>Do I need to connect an AI assistant?</strong></summary>

No. Notes, search, history, bookmarks, timeline and backup work independently of model credentials.

</details>

<details>
<summary><strong>Can every new assistant access my entire history?</strong></summary>

You can reuse the archive, but access has to be set for the selected assistant. Automatic retrieval depends on the actual host. A new agent does not automatically receive every original record.

</details>

<details>
<summary><strong>Where is my archive? What about upgrading?</strong></summary>

The default archive is a local SQLite file. Windows normally uses `%LOCALAPPDATA%\RecallLeaf`; macOS and Linux normally use `~/.local/share/RecallLeaf`. Create a snapshot before upgrading. Removing the application's directory alone does not delete your default archive.

</details>

## Roadmap and contributions

We welcome focused improvements that make everyday memory management more pleasant:

- Simpler onboarding, accessibility and long-text reading.
- Independent tests of more real agent clients.
- Generic import workflows, provenance, backups and upgrades.
- Completion of dedicated security checks and clarification of remote-access boundaries.

These are directions for future work, not promised delivery dates or completed features. Report ordinary usability issues in [Issues](https://github.com/Th3-M1n1stry/RecallLeaf/issues) using fictional examples. Never include private archives, real conversations, credentials or account information. Follow the [security policy](SECURITY.md) for private security reports.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Apache-2.0 License](LICENSE)

## What this beta actually validated

- **Observed on Windows / Edge:** launch, sample loading, note-taking, search, conversation reading, snapshots and normal restore. A WorkBuddy client retrieved one authorized fictional record.
- The development team's report covered 125 tests: 124 passed and one optional SDK test was skipped. This was not 125 independently verified real-machine tests.
- **Codex was not verified in this release:** the expected result was not returned and desktop validation did not complete. Examples for the other clients are not current end-to-end certifications.
- **Remaining independent dedicated security checks are incomplete.** The release is a public beta, not a production security endorsement. Start with fictional or non-sensitive data and do not expose the owner console to the internet.

[Read the full beta notes](RELEASE-NOTES-0.3.0.md)

---

<div align="center">

**RecallLeaf · 续页**

A place for your memories, and a next page you own.

</div>
