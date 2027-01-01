"""Fail-closed, local-only preflight for a fresh public repository.

The external denylist is never read from, written into, or included in this tree.
Output: paths of approved text files, SHA-256 and rules; no matched strings/lines.
A successful scan is not a license grant, publishing consent, or proof of anonymity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

TEXT_EXT = {'.py', '.md', '.txt', '.json', '.toml', '.html', '.css', '.js', '.cjs',
            '.yaml', '.yml', '.ini', '.ps1', '.cmd', '.bat', '.sh', '.gitignore',
            '.gitattributes', '.editorconfig', '.rst', '.psd1', '.lock', '.example'}
TEXT_NAMES = {'README', 'LICENSE', 'NOTICE', 'COPYING', 'Makefile', '.gitignore', '.gitattributes', '.editorconfig'}
PUBLIC_VISUAL_SVG_PATHS = {
    'docs/visuals/recallleaf-cover.svg',
    'docs/visuals/recallleaf-preview.svg',
}
# Explicitly reviewed source paths for the public template candidate. Any new source
# must be added deliberately and reviewed in the external SHA manifest.
PUBLIC_TEXT_PATHS = {
    '.gitignore', '.gitattributes', 'README.md', 'README.en.md', 'LICENSE', 'NOTICE', 'CONTRIBUTING.md', 'SECURITY.md', 'CHANGELOG.md',
    'RELEASE-NOTES-0.3.0.md', 'RELEASE-NOTES-0.4.0.md', 'RELEASE-NOTES-0.5.0.md', 'RELEASE-NOTES-0.6.0.md', 'RELEASE-NOTES-0.6.1.md', 'RUNTIME-ACQUISITION.md',
    'Windows-START-HERE.txt', 'Windows-使用说明.md',
    'pyproject.toml', 'Run-RecallLeaf.py', 'Restore_RecallLeaf.py',
    'Start-RecallLeaf.cmd', 'Start-RecallLeaf-Desktop.cmd', 'Start-RecallLeaf-Web.cmd',
    'Create-Desktop-Shortcut.cmd', 'Restore-RecallLeaf.cmd',
    'Open-Official-Python.cmd', 'Prepare-Local-Runtime.cmd', 'start-recallleaf.sh',
    'windows_help/python.txt', 'windows_help/restore.txt', 'windows_help/runtime.txt',
    'windows_help/setup-done.txt', 'windows_help/setup-existing.txt', 'windows_help/setup-failed.txt',
    'windows_help/setup-missing.txt', 'windows_help/startup.txt', 'windows_help/welcome.txt',
    'recallleaf/__init__.py', 'recallleaf/__main__.py', 'recallleaf/desktop.py', 'recallleaf/mcp.py',
    'recallleaf/gateway.py', 'recallleaf/import_client.py', 'recallleaf/snapshot.py',
    'public_memory/__init__.py', 'public_memory/__main__.py', 'public_memory/store.py',
    'public_memory/server.py', 'public_memory/desktop.py', 'public_memory/desktop_icon.py',
    'public_memory/desktop_tray.py', 'public_memory/restore_gui.py',
    'public_memory/mcp.py', 'public_memory/mcp_http.py',
    'public_memory/gateway.py', 'public_memory/jwt_auth.py', 'public_memory/privacy_guard.py',
    'public_memory/privacy_rules.py', 'public_memory/web_sync.py',
    'public_memory/importer.py', 'public_memory/import_client.py', 'public_memory/snapshot.py',
    'public_memory/ui/index.html', 'public_memory/ui/style.css', 'public_memory/ui/app.js',
    'public_memory/ui/brand.js', 'public_memory/ui/browser-check.cjs',
    'docs/integrations.md', 'docs/adapter-stdio.md', 'docs/source-and-release.md', 'docs/handoff.md',
    'docs/quick-start.md', 'docs/desktop-client.md', 'docs/user-guide.md', 'docs/privacy-and-rules.md',
    'docs/dependencies-and-licenses.md', 'docs/release-checklist.md',
    'docs/visuals/recallleaf-cover.svg', 'docs/visuals/recallleaf-preview.svg',
    'examples/synthetic-archive-v2.json',
    'tests/test_store.py', 'tests/test_api.py', 'tests/test_mcp.py', 'tests/test_importer.py',
    'tests/test_public_audit.py', 'tests/test_cloud_privacy_redteam.py', 'tests/test_recallleaf_013.py',
    'tests/test_recallleaf_014_merge_ux.py', 'tests/test_recallleaf_015_fixes.py',
    'tests/test_recallleaf_016.py', 'tests/test_recallleaf_017.py',
    'tests/test_recallleaf_018.py', 'tests/test_recallleaf_020.py', 'tests/test_recallleaf_030_ux.py',
    'tests/test_recallleaf_040_desktop.py', 'tests/test_recallleaf_050_hardening.py',
    'tests/test_recallleaf_060_experience.py', 'tests/test_recallleaf_061_polish.py',
    'tools/audit_public.py',
    'adapters/README.md', 'adapters/antigravity/README.md',
    'adapters/antigravity/mcp_config.json.example',
    'adapters/antigravity/remote-mcp_config.json.example',
    'adapters/chatgpt/README.md', 'adapters/chatgpt/manual-excerpt.md',
    'adapters/chatgpt/remote-mcp-checklist.md',
    'adapters/codex/README.md', 'adapters/codex/config.toml.example',
    'adapters/codex/remote-http.toml.example',
    'adapters/deepseek-harness/README.md', 'adapters/deepseek-harness/memory.cordis.yml.example',
    'adapters/deepseek-harness/memory-http.cordis.yml.example',
    'adapters/generic/README.md', 'adapters/generic/mcp.json.example',
    'adapters/shared/recallleaf-memory/SKILL.md',
    'adapters/shared/recallleaf-memory/record-import.json.example',
    'adapters/workbuddy/README.md', 'adapters/workbuddy/mcp.json.example',
    'adapters/workbuddy/connector-token-schema.json.example',
}
BLOCK_DIRS = {'.git', '.hg', '.svn', '.venv', 'venv', '__pycache__', '.pytest_cache',
              '.mypy_cache', '.ruff_cache', 'node_modules', '.idea', '.vscode',
              'dist', 'build', '.private', 'private', 'vault', 'backups',
              'snapshots', 'runtime', 'logs', '.ssh', '.worktrees', 'worktrees',
              '.sites-checkout', '.env', 'uploads', 'attachments', 'exports',
              'recordings', 'images', 'photos'}
BLOCK_NAME = re.compile(r"^(?:\.env(?:\..*)?|id_(?:rsa|ed25519|ecdsa)|credentials(?:[._-].*)?|"
                        r"secrets?(?:[._-].*)?|.*(?:\.sqlite(?:3)?|\.db|\.wal|\.shm|\.journal|\.log|\.pkl|\.pyc))$", re.I)
MAX_FILE = 1_000_000
MAX_TOTAL = 20_000_000

# Assigned credential-looking values; references to environment-variable names remain fine.
PATTERNS = {
    'absolute-private-path': re.compile(r'(?i)(?:\b[a-z]:[\\/](?:users|documents and settings)[\\/][^\s"\x27\\/]+[\\/]|'
        r'/(?:home|users)/[^\s/"\x27]+/|file://(?:/[^\s"\x27]+)|'
        r'\\\\[^\\\s]+\\(?:users|home)\\[^\s"\x27]+)'),
    'email-address': re.compile(r'(?i)\b[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,24}\b'),
    'credential-assignment': re.compile(r'(?im)\b(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|client[_ -]?secret|'
        r'password|passwd|secret[_ -]?key|authorization|cookie)\b\s*["\x27]?\s*[:=]\s*["\x27]'
        r'(?!(?:replace|example|your|placeholder|dummy|test|fake|sample|local)[_\-])[A-Za-z0-9+/_=\-.:]{12,}["\x27]'),
    'credential-shape': re.compile(r'(?i)\b(?:sk-[a-z0-9_-]{18,}|gh[pousr]_[a-z0-9]{20,}|'
        r'github_pat_[a-z0-9_]{20,}|eyj[a-z0-9_\-]{12,}\.[a-z0-9_\-]{12,}\.[a-z0-9_\-]{12,}|'
        r'akia[a-z0-9]{16}|xox[abprs]-[a-z0-9-]{15,}|aiza[a-z0-9_\-]{30,})\b'),
    'large-encoded-payload': re.compile(r'(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{256,}={0,2}(?![A-Za-z0-9+/_-])'),
    'private-key-pem': re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    'embedded-image': re.compile(r'(?i)data:image/[a-z0-9.+-]+;base64,|<' + r'svg\b[^>]*>'),
    'personal-id-shaped': re.compile(r'(?<![0-9])[1-9][0-9]{5}(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[0-9]{3}[0-9Xx](?![0-9A-Za-z])'),
    'contact-phone-shaped': re.compile(r'(?<![0-9])(?:\+?86[ -]?)?1[3-9][0-9]{9}(?![0-9])'),
}
RESERVED_EMAIL = {'example.com', 'example.org', 'example.net', 'localhost', 'invalid', 'example.test'}
NEUTRAL_IDENTITY = ('RecallLeaf Template','template@localhost')
NEUTRAL_IDENTITIES = {
    ('RecallLeaf Template', 'template@localhost'),
    ('Mnemosyne Template', 'template@localhost'),
}
REVIEW = 'manually-reviewed-new-project-source'
UNREVIEWED = 'review-required'


def norm(text: str) -> str:
    return unicodedata.normalize('NFKC', text).casefold().replace('\\', '/')


def inside(child: Path, root: Path) -> bool:
    return child.is_relative_to(root)


def path_label(relative: str, *, redact: bool = False) -> str:
    return ('redacted-path-sha256:' + hashlib.sha256(relative.encode('utf-8')).hexdigest()[:16]
            if redact else relative)


def load_terms(path: Path, root: Path) -> tuple[str, ...]:
    source = path.resolve(strict=True)
    if inside(source, root) or not source.is_file() or source.is_symlink():
        raise ValueError('external denylist must be a regular file outside the public root')
    if source.stat().st_size > MAX_FILE:
        raise ValueError('denylist too large')
    terms = {norm(line.strip()) for line in source.read_text('utf-8-sig').splitlines()
             if line.strip() and not line.strip().startswith('#')}
    if not terms or any(len(t)<2 or len(t)<3 and t.isascii() for t in terms):
        raise ValueError('nonempty denylist of specific terms required; terms must be at least three ASCII or two non-ASCII characters')
    return tuple(sorted(terms))


def findings(text: str, terms: tuple[str, ...], *, allow_standalone_svg: bool = False) -> list[str]:
    normalized = norm(text)
    result = ['private-denylist-match'] if any(t in normalized for t in terms) else []
    for name, pattern in PATTERNS.items():
        if name=='email-address':
            if any(m.group().rsplit('@',1)[1].casefold() not in RESERVED_EMAIL for m in pattern.finditer(text)):
                result.append(name)
        elif name=='embedded-image' and allow_standalone_svg:
            if re.search(r'(?i)data:image/[a-z0-9.+-]+;base64,', text):
                result.append(name)
        elif pattern.search(text):
            result.append(name)
    return sorted(set(result))


def linkish(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, 'is_junction', lambda: False)())


def run_git(root: Path, *args: str) -> str:
    env = dict(os.environ)
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
        if name in env:
            raise ValueError('external git context environment variable present')
    completed = subprocess.run(['git','-C',str(root),*args], capture_output=True,
                               text=True, encoding='utf8', errors='replace', timeout=30, env=env)
    if completed.returncode:
        raise ValueError('git preflight failed')
    return completed.stdout.strip()


def git_check(root: Path, known_public_root: str | None, known_public_head: str | None = None, *, prepare_next=False, known_public_middle: str | None = None) -> list[str]:
    """Without reading commit text or tree contents, require independent local metadata."""
    alerts=[]
    local=root/'.git'
    if not local.is_dir() or linkish(local):
        return ['missing-independent-local-git-directory']
    for relative in ('objects/info/alternates','objects/info/http-alternates','commondir','shallow',
                     'modules','worktrees','remotes','rr-cache','objects/info/grafts','info/grafts'):
        if (local/relative).exists():
            alerts.append('unexpected-git-metadata:'+relative)
    for target in (local/'objects',local/'refs',local/'logs',local/'config'):
        if target.exists() and linkish(target):
            alerts.append('linked-git-metadata')
    # Do not read/print personal local config values, account addresses, URLs, or commit subjects.
    if Path(run_git(root,'rev-parse','--show-toplevel')).resolve()!=root:
        alerts.append('git-toplevel-mismatch')
    if Path(run_git(root,'rev-parse','--absolute-git-dir')).resolve()!=local.resolve():
        alerts.append('gitdir-external')
    common=Path(run_git(root,'rev-parse','--git-common-dir'))
    if not common.is_absolute():
        common=root/common
    if common.resolve()!=local.resolve():
        alerts.append('git-common-dir-external')
    local_keys=run_git(root,'config','--local','--name-only','--list').splitlines()
    allowed={'core.repositoryformatversion','core.filemode','core.bare','core.logallrefupdates',
             'core.symlinks','core.ignorecase','core.precomposeunicode','core.autocrlf',
             'extensions.objectformat'}
    if any(k.casefold() not in allowed for k in local_keys):
        alerts.append('unexpected-local-git-configuration')
    if run_git(root,'remote'):
        alerts.append('remote-present')
    hooks=local/'hooks'
    if hooks.exists() and any(p.is_file() and not p.name.endswith('.sample') for p in hooks.iterdir()):
        alerts.append('active-git-hook')
    refs=run_git(root,'for-each-ref','--format=%(refname)').splitlines()
    num=int(run_git(root,'rev-list','--count','--all') or '0')
    if known_public_root:
        chain=[known_public_root] + ([known_public_middle] if known_public_middle else []) + ([known_public_head] if known_public_head else [])
        expected_head=chain[-1]
        expect_count=len(chain)
        valid=lambda x: bool(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',x or ''))
        if not all(valid(c) for c in chain) or len(set(chain))!=len(chain) or (prepare_next and known_public_middle) or (known_public_middle and not known_public_head):
            alerts.append('invalid-reviewed-git-history-parameters')
        elif num==0 or run_git(root,'rev-list','--max-parents=0','--all').splitlines()!=[known_public_root]:
            alerts.append('unapproved-git-history-root')
        if num!=expect_count:
            alerts.append('multi-commit-history-needs-separate-review')
        if num and run_git(root,'rev-parse','HEAD')!=expected_head:
            alerts.append('unapproved-git-head')
        branch=run_git(root,'branch','--show-current')
        if not branch or refs!=['refs/heads/'+branch]:
            alerts.append('unexpected-git-refs')
        if not alerts:
            expected_chain=[chain[i]+' '+chain[i-1] for i in range(len(chain)-1,0,-1)]+[chain[0]]
            if run_git(root,'rev-list','--parents','--all').splitlines()!=expected_chain:
                alerts.append('unapproved-or-nonlinear-git-chain')
            else:
                approved_tuples = {pair + pair for pair in NEUTRAL_IDENTITIES}
                for rev in chain:
                    identity=tuple(run_git(root,'show','-s','--no-show-signature','--format=%an%x00%ae%x00%cn%x00%ce',rev).split(chr(0)))
                    if identity not in approved_tuples:
                        alerts.append('unapproved-reviewed-commit-identity')
        if prepare_next:
            if run_git(root,'diff','--cached','--name-only'):
                alerts.append('staged-changes-before-review')
        elif run_git(root,'status','--porcelain=v1','--untracked-files=all'):
            alerts.append('committed-tree-and-working-tree-differ')
        # A fresh release candidate must not contain hidden/unreachable reused objects.
        # Do not print object IDs or inspect any private history.
        if run_git(root,'fsck','--no-reflogs','--unreachable'):
            alerts.append('unreachable-git-objects')
    else:
        if known_public_head or known_public_middle or prepare_next:
            alerts.append('reviewed-git-root-required')
        if refs or num:
            alerts.append('unexpected-git-history')
        stats=run_git(root,'count-objects','-v')
        for line in stats.splitlines():
            key,_,value=line.partition(':')
            if key in ('count','in-pack','garbage') and int(value.strip()):
                alerts.append('nonempty-git-object-store-before-review')
            if key=='alternate':
                alerts.append('external-object-store')
    # A distinct Git root is necessary but cannot, alone, prove provenance of its source.
    return sorted(set(alerts))



def reviewed_tree(root: Path, revision: str, items: list[dict]) -> list[str]:
    """Compare exact committed blob bytes with an already-approved source inventory.

    Only called after git_check admits the specified public commit chain. Never
    enumerate unknown objects, commit messages, or private history.
    """
    if not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',revision):
        return ['unapproved-tree-revision']
    expected={r['path']:r for r in items}
    if len(expected)!=len(items):
        return ['committed-review-duplicate-paths']
    tree=run_git(root,'ls-tree','-r','-z','--full-tree',revision)
    entries=tree.split(chr(0))
    if entries and not entries[-1]:
        entries.pop()
    actual={}
    for entry in entries:
        details,sep,path=entry.partition('	')
        if not sep:
            return ['invalid-committed-tree-metadata']
        mode,kind,oid=details.split()
        if (kind!='blob' or mode not in ('100644','100755') or path in actual or
                not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',oid)):
            return ['unsupported-committed-object']
        actual[path]=oid
    if set(actual)!=set(expected):
        return ['committed-tree-paths-not-reviewed']
    total=0
    for path,oid in actual.items():
        declared=expected[path]
        size=int(run_git(root,'cat-file','-s',oid))
        total+=size
        if size>MAX_FILE or total>MAX_TOTAL or size!=declared.get('bytes'):
            return ['committed-tree-file-size-mismatch']
        # Binary-safe bytes; no conversion via text-mode stdout.
        result=subprocess.run(['git','-C',str(root),'cat-file','blob',oid],
                              capture_output=True,timeout=30)
        if result.returncode or len(result.stdout)!=size or hashlib.sha256(result.stdout).hexdigest()!=declared.get('sha256'):
            return ['committed-tree-blob-hash-mismatch']
    return []



def scan(root: Path, terms: tuple[str, ...], *, allowed_paths=None) -> dict:
    """Traverse everything, including ignored files; only the verified root .git is excluded."""
    root=root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('repository directory required')
    inventory=[]
    alerts=[]
    total=0
    for parent, dirs, files in os.walk(root, followlinks=False):
        parent=Path(parent)
        for name in sorted(list(dirs)):
            child=parent/name
            rel=child.relative_to(root).as_posix()
            if rel=='.git':
                dirs.remove(name)
                continue
            issues=findings(rel, terms)
            if name.casefold() in BLOCK_DIRS or name.casefold().startswith('.private'):
                issues.append('private-or-generated-directory')
            if linkish(child) or not inside(child.resolve(),root):
                issues.append('linked-directory')
            if issues:
                # Do not descend into runtime/secret/linked directories.
                dirs.remove(name)
                alerts.append({'file':path_label(rel,redact=True),'rules':sorted(set(issues))})
        for name in sorted(files):
            path=parent/name
            rel=path.relative_to(root).as_posix()
            issues=findings(rel,terms)
            if allowed_paths is not None and rel not in allowed_paths:
                issues.append('unlisted-public-source-path')
            if linkish(path) or not inside(path.resolve(),root):
                issues.append('linked-file')
            if BLOCK_NAME.fullmatch(name):
                issues.append('runtime-or-secret-file')
            if path.suffix.casefold() not in TEXT_EXT and name not in TEXT_NAMES and rel not in PUBLIC_VISUAL_SVG_PATHS:
                issues.append('unsupported-file-type')
            if issues:
                alerts.append({'file':path_label(rel,redact=True),'rules':sorted(set(issues))})
                continue
            if not path.is_file():
                alerts.append({'file':path_label(rel,redact=True),'rules':['nonregular-file']})
                continue
            size=path.stat().st_size
            total+=size
            if size>MAX_FILE or total>MAX_TOTAL:
                alerts.append({'file':path_label(rel,redact=True),'rules':['size-limit']})
                continue
            raw=path.read_bytes()
            if len(raw)!=size:
                alerts.append({'file':path_label(rel,redact=True),'rules':['changed-during-scan']})
                continue
            try:
                text=raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                alerts.append({'file':path_label(rel,redact=True),'rules':['not-utf8-text']})
                continue
            if any(ord(c)<32 and c not in '\r\n\t' for c in text):
                issues.append('binary-control-bytes')
            issues.extend(findings(text,terms,allow_standalone_svg=(rel in PUBLIC_VISUAL_SVG_PATHS)))
            if issues:
                alerts.append({'file':path_label(rel,redact=True),'rules':sorted(set(issues))})
                continue
            inventory.append(dict(path=rel,bytes=size,sha256=hashlib.sha256(raw).hexdigest(),
                                  origin=UNREVIEWED, license='decision-required'))
    return dict(files=sorted(inventory,key=lambda x:x['path']),alerts=alerts,bytes=total)


def review_manifest(result: dict, path: Path, root: Path) -> list[str]:
    path=path.resolve(strict=True)
    if inside(path,root):
        return ['external-review-manifest-required']
    doc=json.loads(path.read_text('utf8'))
    items=doc.get('files',[])
    reviewed={i['path']:i for i in items}
    scanned={i['path']:i for i in result['files']}
    if len(items)!=len(reviewed) or set(reviewed)!=set(scanned):
        return ['inventory-incomplete-or-extra']
    errors=[]
    for name,item in scanned.items():
        old=reviewed[name]
        if old.get('sha256')!=item['sha256']:
            errors.append('reviewed-file-content-changed')
        if old.get('origin')!=REVIEW and not str(old.get('origin','')).startswith('third-party-reviewed:'):
            errors.append('origin-review-unconfirmed')
        if old.get('license') not in ('project-license-pending','third-party-license-verified'):
            errors.append('license-provenance-unconfirmed')
    return sorted(set(errors))


def main(argv=None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--denylist',required=True,type=Path,help='private terms file outside repository')
    parser.add_argument('--review-manifest',type=Path,help='explicit reviewer inventory outside repository; not publication approval')
    parser.add_argument('--public-history-root',help='explicit initial public commit id after first reviewed commit')
    parser.add_argument('--public-history-head',help='explicit reviewed head commit (second or third)')
    parser.add_argument('--prepare-next-commit',action='store_true',help='preflight changed worktree against the explicitly reviewed root or two-commit chain, before staging')
    parser.add_argument('--root-review-manifest',type=Path,help='original root reviewed SHA inventory outside the repository (required when preparing or verifying the second commit)')
    parser.add_argument('--public-history-middle',help='explicit reviewed second commit when verifying third')
    parser.add_argument('--second-review-manifest',type=Path,help='prior second commit inventory, required for preparing or verifying third')
    args=parser.parse_args(argv)
    try:
        root=args.root.resolve(strict=True)
        terms=load_terms(args.denylist,root)
        result=scan(root,terms,allowed_paths=PUBLIC_TEXT_PATHS)
        result['git_alerts']=git_check(root,args.public_history_root,args.public_history_head,prepare_next=args.prepare_next_commit,known_public_middle=args.public_history_middle)
        result['review_alerts']=review_manifest(result,args.review_manifest,root) if args.review_manifest else ['manual-inventory-review-required']
        if args.public_history_root and not result['git_alerts']:
            if args.prepare_next_commit or args.public_history_head:
                baseline=args.root_review_manifest.resolve(strict=True) if args.root_review_manifest else None
                if baseline is None or inside(baseline,root):
                    result['review_alerts'].append('external-reviewed-root-manifest-required')
                else:
                    initial=json.loads(baseline.read_text('utf8'))['files']
                    # This is not a generic history walk: only the explicit prior
                    # reviewed root is checked with its preserved original manifest.
                    if review_manifest({'files':initial},baseline,root):
                        result['review_alerts'].append('unconfirmed-root-review-inventory')
                    else:
                        result['git_alerts']+=reviewed_tree(root,args.public_history_root,initial)
            previous_second=args.public_history_middle or (args.public_history_head if args.prepare_next_commit else None)
            if previous_second:
                prior=args.second_review_manifest.resolve(strict=True) if args.second_review_manifest else None
                if prior is None or inside(prior,root):
                    result['review_alerts'].append('external-reviewed-second-manifest-required')
                else:
                    second=json.loads(prior.read_text('utf8'))['files']
                    if review_manifest({'files':second},prior,root):
                        result['review_alerts'].append('unconfirmed-second-review-inventory')
                    else:
                        result['git_alerts']+=reviewed_tree(root,previous_second,second)
            if not args.prepare_next_commit and not result['git_alerts'] and not result['alerts']:
                result['git_alerts']+=reviewed_tree(root,args.public_history_head or args.public_history_root,result['files'])
        result['content_scan_pass']=not result['alerts'] and not result['git_alerts']
        result['license_grant']=False
        result['publishing_authorized']=False
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return 0 if result['content_scan_pass'] and not result['review_alerts'] else 1
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print(json.dumps({'preflight':'unable-to-verify','license_grant':False,'publishing_authorized':False}))
        return 2


if __name__=='__main__':
    sys.exit(main())

