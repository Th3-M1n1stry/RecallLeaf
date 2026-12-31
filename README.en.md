<p align="center"><img src="docs/visuals/recallleaf-cover.svg" width="100%" alt="RecallLeaf: keep your memory, choose what your AI sees."></p>

<div align="center">

# RecallLeaf · 续页

**Pick up where you left off, even with a different AI.**

A local-first personal archive. Keep the originals on your computer; hand a particular assistant only the excerpts it needs.

[简体中文](README.md) · **English**　|　`0.3.0 · Public beta`　|　[Apache 2.0](LICENSE)

[Download for Windows](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip) · [Source and checksums](https://github.com/Th3-M1n1stry/RecallLeaf/releases/tag/v0.3.0-beta) · [Beta notes](RELEASE-NOTES-0.3.0.md)

</div>

## A date, not a diary

Suppose you planned an autumn journal with one assistant. Next week a different assistant helps you proofread it. The next assistant needs the proof deadline, not a six-month transcript. RecallLeaf keeps the full conversation for you and lets you share just that date.

<p align="center"><img src="docs/visuals/recallleaf-preview.svg" width="100%" alt="Illustrated preview: a two-part fictional journal conversation on the left; only the selected proof deadline is shared on the right."></p>

*Illustration, not a screenshot. The app includes a fictional journal you can try. The current interface is in Chinese.*

| What you want to do | Where to do it |
| :--- | :--- |
| **Save something** | Write a note in 此刻 (Now), keep an original file, or import text or structured records from your own agent. Records retain their source. |
| **Find your place** | Search 人生档案 (Archive), read a conversation in sequence, and mark where you stopped. |
| **Hand over some context** | In 记忆桥 (Memory Bridge), prepare a short brief and grant one assistant selected excerpts for on-demand retrieval. Agent notes stay separate from your original material. |
| **Change your mind** | Inspect permissions in 隐私控制台 (Privacy). Preview bulk changes or revoke access. Revocation stops future reads; it cannot take back text already delivered. |

## Try seven fictional records before connecting anything

1. **Windows:** download [Windows-Light.zip](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Windows-Light.zip), extract the whole ZIP, then double-click `Start-RecallLeaf.cmd`. If Python 3.11+ is already installed, nothing else is required. Otherwise install it from [python.org](https://www.python.org/downloads/) first. No Python runtime or DLLs are bundled.
2. Open **此刻** (Now) and choose **1 分钟体验示例档案** to load seven fictional records. Try searching for **秋季** (autumn), open a conversation and place a bookmark.
3. No account, model key or connected assistant is required to use the local archive. Open **记忆桥** only when you are ready to share an excerpt.

**macOS / Linux or developers:** unpack the [source ZIP](https://github.com/Th3-M1n1stry/RecallLeaf/releases/download/v0.3.0-beta/RecallLeaf-0.3.0-Source.zip), open a terminal in the source folder and run `python3 -m recallleaf` using Python 3.11+. Everyday core features use only the standard library. Take a local snapshot before upgrading an existing archive.

## Bringing in another assistant

Your own agent can translate chat histories into generic records; RecallLeaf does not guess proprietary export formats. It accepts original files, UTF-8 text or structured records. Permission to import does not grant permission to read back. Start with one assistant and a fictional excerpt.

[Adapter examples](adapters/README.md) · [Integration guide (中文)](docs/integrations.md) · [Privacy controls (中文)](docs/privacy-and-rules.md) · [Contributing](CONTRIBUTING.md)

## What this beta actually validated

- **Observed on Windows / Edge:** sample loading, note-taking, search, reading progress, snapshots and a normal restore. A real WorkBuddy client retrieved one authorized fictional record. This was not a full read/write validation.
- **Unverified in this release:** Codex did not return the expected test result and desktop validation did not complete. Examples for other hosts are configuration references, not current end-to-end certifications.
- **The remaining dedicated security checks are incomplete.** Start with fictional or non-sensitive data; never expose the owner console to the public internet. A local MCP client may still send excerpts it receives to its model provider.

[Beta notes](RELEASE-NOTES-0.3.0.md) · [Security policy](SECURITY.md) · [License](LICENSE)
