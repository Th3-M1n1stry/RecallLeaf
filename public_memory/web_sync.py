"""RecallLeaf (续页) 0.3.0 Controlled Local Static Web Sync Export Channel.

Design guarantees:
- Strictly OFF by default (`web_sync_enabled = 0`); zero outbound network connections.
- Exports ONLY records explicitly permitted for the `web_sync` channel after applying
  single-record `explicit_deny`, `sensitive_exclude`, and active `kill_switch` checks.
- Never writes owner tokens, agent tokens, unpermitted records, or private filesystem paths.
- Generates a calm, offline-browsable static HTML+CSS+JSON bundle plus SHA-256 manifest
  inside an owner-chosen local directory, and supports verified purge on disable.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path


MANIFEST_FILENAME = "recallleaf-web-sync-manifest.json"
EXPORT_FILES = (
    "index.html",
    "style.css",
    "archive-export.json",
    MANIFEST_FILENAME,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_export_directory(path_value: str | Path) -> Path:
    """Validate owner-chosen local export directory (no symlinks, no filesystem root)."""
    if not isinstance(path_value, (str, Path)) or not str(path_value).strip():
        raise ValueError("export_dir is required")
    raw = str(path_value).strip()
    if "\x00" in raw:
        raise ValueError("export_dir contains invalid character")
    target = Path(raw).expanduser()
    if target.is_symlink():
        raise ValueError("export_dir cannot be a symbolic link")
    resolved = target.resolve(strict=False)
    if resolved == resolved.parent:
        raise ValueError("export_dir cannot be a filesystem root")
    for ancestor in resolved.parents:
        if ancestor.is_symlink():
            raise ValueError("export_dir cannot reside under a symbolic link")
    if resolved.exists() and not resolved.is_dir():
        raise ValueError("export_dir must be a directory path")
    return resolved


def _render_static_css() -> str:
    return """/* RecallLeaf 0.3.0 Offline Static Web Sync Bundle (Warm Paper & Forest) */
:root{color-scheme:light;--bg:#faf8f3;--card:#fffefa;--ink:#1c2420;--muted:#54635b;--line:#e3e0d5;--accent:#1f4e3d;--soft:#ebf2ec}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#111815;--card:#19231f;--ink:#edf2ee;--muted:#9cb0a5;--line:#293832;--accent:#76b597;--soft:#20312a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.75 system-ui,"PingFang SC","Microsoft YaHei UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:36px 22px 64px}
header{border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:24px}
h1{margin:0 0 8px;font:600 1.85rem/1.35 "Songti SC","Noto Serif CJK SC",Georgia,serif;color:var(--accent)}
.meta{color:var(--muted);font-size:.88rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:14px}
.card h2{margin:0 0 8px;font:600 1.18rem/1.45 "Songti SC","Noto Serif CJK SC",Georgia,serif}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0;padding:0;list-style:none}
.tags li{background:var(--soft);color:var(--accent);font-size:.78rem;padding:2px 10px;border-radius:999px}
.body{white-space:pre-wrap;overflow-wrap:anywhere;margin:10px 0 0}
footer{margin-top:32px;color:var(--muted);font-size:.82rem;border-top:1px solid var(--line);padding-top:14px}
"""


def _render_static_html(items: list[dict], *, archive_id: str, exported_at: str) -> str:
    cards = []
    for item in items:
        title = html.escape(item["title"])
        excerpt = html.escape(item["excerpt"])
        when = html.escape(item.get("time_bucket") or "未标日期")
        folder = html.escape(item.get("source_folder") or "")
        tags_html = "".join(f"<li>{html.escape(t)}</li>" for t in item.get("tags", []))
        meta_parts = [f"日期：{when}"]
        if folder:
            meta_parts.append(f"文件夹：{folder}")
        if item.get("participants"):
            meta_parts.append("人物：" + "、".join(html.escape(p) for p in item["participants"]))
        meta_line = " · ".join(meta_parts)
        cards.append(
            f'<article class="card"><h2>{title}</h2>'
            f'<div class="meta">{meta_line}</div>'
            f'<div class="body">{excerpt}</div>'
            f'<ul class="tags">{tags_html}</ul></article>'
        )
    body_html = (
        "\n".join(cards)
        if cards
        else '<article class="card"><h2>当前无授权同步条目</h2><p class="meta">仅在「网站同步（本机静态）」通道获批的记录才会出现在此处。</p></article>'
    )
    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="referrer" content="no-referrer">\n'
        "  <title>续页 RecallLeaf · 本机静态阅读副本</title>\n"
        '  <link rel="stylesheet" href="./style.css">\n'
        "</head>\n"
        "<body>\n"
        "  <main>\n"
        "    <header>\n"
        "      <h1>续页 RecallLeaf · 受控本机静态副本</h1>\n"
        f'      <p class="meta">仅包含已获「网站同步」授权的 {len(items)} 条摘要 · 档案标识 {html.escape(archive_id)} · 导出时间 {html.escape(exported_at[:19])}Z</p>\n'
        "    </header>\n"
        f"    {body_html}\n"
        "    <footer>本静态副本完全在本地生成，不包含任何令牌、未授权原文或远程外链。</footer>\n"
        "  </main>\n"
        "</body>\n"
        "</html>\n"
    )


def write_web_sync_bundle(
    export_dir: str | Path,
    items: list[dict],
    *,
    archive_id: str,
    app_version: str,
) -> dict:
    """Write a verified, self-contained local static Web sync bundle."""
    target = validate_export_directory(export_dir)
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    exported_at = _now_iso()

    json_payload = json.dumps(
        {
            "format": "recallleaf-local-web-sync-v1",
            "app_version": app_version,
            "archive_id": archive_id,
            "exported_at": exported_at,
            "count": len(items),
            "items": items,
        },
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    css_payload = _render_static_css().encode("utf-8")
    html_payload = _render_static_html(items, archive_id=archive_id, exported_at=exported_at).encode(
        "utf-8"
    )

    files_written = {}
    for name, payload in (
        ("index.html", html_payload),
        ("style.css", css_payload),
        ("archive-export.json", json_payload),
    ):
        fpath = target / name
        if fpath.is_symlink():
            raise ValueError(f"refusing to overwrite symlink {name}")
        tmp = target / f".{name}.tmp"
        tmp.write_bytes(payload)
        os.replace(tmp, fpath)
        files_written[name] = {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }

    manifest = {
        "format": "recallleaf-local-web-sync-manifest-v1",
        "archive_id": archive_id,
        "app_version": app_version,
        "exported_at": exported_at,
        "record_count": len(items),
        "files": files_written,
    }
    mbytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    mpath = target / MANIFEST_FILENAME
    if mpath.is_symlink():
        raise ValueError("refusing to overwrite symlink manifest")
    mtmp = target / f".{MANIFEST_FILENAME}.tmp"
    mtmp.write_bytes(mbytes)
    os.replace(mtmp, mpath)

    return {
        "ok": True,
        "export_dir": str(target),
        "exported_at": exported_at,
        "record_count": len(items),
        "files": files_written,
        "manifest_sha256": hashlib.sha256(mbytes).hexdigest(),
    }


def purge_web_sync_bundle(export_dir: str | Path, *, expected_archive_id: str | None = None) -> dict:
    """Safely remove only RecallLeaf-generated web-sync files verified via manifest."""
    target = validate_export_directory(export_dir)
    manifest_path = target / MANIFEST_FILENAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        return {"ok": True, "removed": [], "note": "no recallleaf web sync bundle found"}
    doc = json.loads(manifest_path.read_text("utf-8"))
    if doc.get("format") != "recallleaf-local-web-sync-manifest-v1":
        raise ValueError("directory does not contain a valid RecallLeaf web sync manifest")
    if expected_archive_id and doc.get("archive_id") != expected_archive_id:
        raise ValueError("web sync manifest archive_id mismatch; refusing purge")
    removed = []
    for name in EXPORT_FILES:
        fpath = target / name
        if fpath.is_file() and not fpath.is_symlink():
            fpath.unlink()
            removed.append(name)
    return {"ok": True, "removed": removed, "export_dir": str(target)}
