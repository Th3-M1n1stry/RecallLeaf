# Contributing to RecallLeaf (续页)

Thank you for your interest in contributing to RecallLeaf.

## Core Principles

1. **Local-First & Zero Telemetry**: All personal archives stay in local SQLite.
   Never add analytics, external fonts, CDN scripts, or unprompted network calls.
2. **Default-Deny Privacy**: Every record is private by default. Cross-Agent
   sharing, Agent imports, Agent notes, cloud analysis, and local static Web
   sync must remain strictly opt-in.
3. **Zero Third-Party Runtime Dependencies**: Keep the core runtime (`recallleaf`
   and `public_memory`) on the Python 3.11+ standard library.
4. **Synthetic Fixtures Only**: Never commit real personal archives, real chat
   logs, private paths, credentials, or real contact identifiers. All examples
   and tests must use clearly fictional data.

## Local Development Setup

```bash
python3 -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -e .
```

## Running Tests & Preflight Audit

Run the full unit test suite (without writing `.pyc` files):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```

Run the browser end-to-end verification (requires Node.js and Playwright with Edge/Chromium):

```bash
node public_memory/ui/browser-check.cjs
```

Run the clean-room preflight auditor (supply an external denylist file outside the repo):

```bash
python3 -B tools/audit_public.py . --denylist ../external-denylist.txt
```

## Security & Code Rules

- Never store tokens or secrets in `localStorage`, `sessionStorage`, `document.cookie`,
  or `indexedDB`.
- Never use `innerHTML` or `outerHTML` in UI scripts.
- Never raise an exception inside a `with self._transaction():` block after
  recording an audit entry (enforced by static AST test).
- Any new repository file must be explicitly registered in `PUBLIC_TEXT_PATHS`
  in `tools/audit_public.py`.

## Licensing

By submitting a pull request, you agree that your contributions will be licensed
under the Apache License, Version 2.0 (see `LICENSE`).
