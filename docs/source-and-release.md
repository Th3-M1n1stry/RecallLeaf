0.6.1 Beta public release / 0.6.1 Beta 公开版：独立 Windows 与 Edge 验收已完成，当前状态见 README；以下保留候选阶段的技术说明及历史测试边界。

# Source provenance and release assets

RecallLeaf 0.6.1 is an Apache-2.0 internal verification candidate (not yet publicly released; latest public release remains `v0.4.0-beta`). Read [LICENSE](../LICENSE), [NOTICE](../NOTICE), and the [0.6.1 polish notes](../RELEASE-NOTES-0.6.1.md). No third-party Python runtime, VC++ DLL, owner archive, screenshot of a real account or previous private repository is included.

The release source tree contains the application, configuration examples, project-authored documentation and artwork, and fictional fixtures. The source ZIP includes developer tests and maintenance tools. Windows-Light omits those two folders. Both packages contain the same application and guides.

The two illustrations in `docs/visuals/` are original, static SVG drawings for the documentation. They use basic shapes and system font families, do not embed a font or screenshot, and load no external content. The interface illustration uses only fictional journal data and is not a screenshot.

The three PNG screenshots attached to this release come from the actual Windows browser interface using only fictional records. They are separate release assets, not embedded files in the software ZIPs.

The published ZIP checksums are listed in `SHA256SUMS.txt`. Source and Windows-Light are assembled from explicitly inventoried files, not from an existing working directory or previous Git history. Review every added or changed file, including artwork, before producing another release. The old template-stage `tools/audit_public.py` remains conservative and has a historical text-file inventory; it is not a certification for this beta. Do not loosen it to pass an unreviewed file.

Upstream Python, optional development tools and hosting platforms retain their own terms. Core features require only Python 3.11+ and its standard library. Any future bundled runtime or other third-party asset needs its own licensing review.

## Import and source boundary

The owner selects local material. An arbitrary-format original (including opaque DAT) may be preserved as an inert BLOB up to 8 MiB; never auto-identify, parse, execute, expose or share it. UTF-8 text may be imported verbatim. An Agent may prepare the documented structured JSON offline for owner review; additionally, after the owner explicitly enables independent import for that individual Agent, it may submit a bounded single payload via loopback HTTP POST or MCP memory_import. This flag defaults off, including migrated public databases. The import scope is checked again inside the write transaction and can be stopped or revoked; it only creates records with source and actual Agent attribution (maximum 100 records per structured payload), not modification/deletion of old records, grants, share or read access. A successful Agent response exposes only an imported count. The local import client reads a single explicitly supplied path, not a directory scan; MCP accepts payload data rather than filesystem access. Preserve the source and distinguish imported material from confirmed owner facts. No platform-specific automatic parsing, default document crawl, browser history, image/audio collection, former private archive access, cloud upload or inferred consent.
