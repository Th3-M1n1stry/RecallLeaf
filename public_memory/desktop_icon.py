"""Pure-stdlib deterministic RecallLeaf desktop icon generator (PNG & Windows ICO).

Generates the forest-green turned-page + leaf-vein + bronze-dot RecallLeaf mark
at runtime in the user's local data directory so the public source repository
remains 100% clean, reviewable plain text with zero binary blobs.
"""
from __future__ import annotations

import math
from pathlib import Path
import struct
import zlib

# RecallLeaf 0.6.1 Brand Palette (RGBA)
_PAPER = (0xFA, 0xF8, 0xF3, 0xFF)
_SAGE = (0xEB, 0xF2, 0xEC, 0xFF)
_FOREST = (0x1F, 0x4E, 0x3D, 0xFF)
_FOREST_DARK = (0x17, 0x3B, 0x2E, 0xFF)
_PINE = (0x5C, 0xA6, 0x84, 0xFF)
_BRONZE = (0x9A, 0x6B, 0x2F, 0xFF)
_BORDER = (0xC9, 0xC1, 0xB2, 0xFF)
_TRANSPARENT = (0, 0, 0, 0)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    body = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + body
        + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    )


def _point_in_rounded_rect(x: float, y: float, left: float, top: float, right: float, bottom: float, radius: float) -> bool:
    if x < left or x > right or y < top or y > bottom:
        return False
    cx = min(max(x, left + radius), right - radius)
    cy = min(max(y, top + radius), bottom - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def _dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render_recallleaf_rgba(size: int = 32) -> bytes:
    """Render an RGBA pixel buffer of the RecallLeaf turned-page & leaf mark."""
    if not 16 <= size <= 128:
        raise ValueError("icon size must be between 16 and 128")
    pixels = bytearray(size * size * 4)
    scale = size / 32.0
    for py in range(size):
        y = (py + 0.5) / scale
        for px in range(size):
            x = (px + 0.5) / scale
            color = _TRANSPARENT
            # Outer rounded app tile (forest green frame + warm paper interior)
            if _point_in_rounded_rect(x, y, 1.5, 1.5, 30.5, 30.5, 6.2):
                color = _FOREST
                if _point_in_rounded_rect(x, y, 3.6, 3.6, 28.4, 28.4, 4.4):
                    color = _PAPER
                    # Turned page corner at top-right (x >= 20.5, y <= 11.5)
                    if x >= 20.5 and y <= 11.5:
                        if (x - 20.5) + (11.5 - y) >= 10.6:
                            color = _FOREST
                        else:
                            color = _SAGE
                    # Inner page outline accent
                    if _dist_to_segment(x, y, 20.5, 3.8, 20.5, 11.5) <= 0.7 or _dist_to_segment(x, y, 20.5, 11.5, 28.2, 11.5) <= 0.7:
                        color = _BORDER
                    # Stylized diagonal forest leaf body
                    # Rotate around (15.5, 17.5) by -38 degrees
                    rx = (x - 15.2) * 0.788 - (y - 17.4) * 0.616
                    ry = (x - 15.2) * 0.616 + (y - 17.4) * 0.788
                    if (rx / 8.0) ** 2 + (ry / 4.2) ** 2 <= 1.0:
                        color = _FOREST if ry <= 0 else _FOREST_DARK
                        # Crisp center leaf vein
                        if abs(ry) <= 0.65 and -6.2 <= rx <= 6.2:
                            color = _SAGE
                        # Subtle side veins
                        elif (
                            _dist_to_segment(rx, ry, -2.5, 0.0, 0.5, -2.6) <= 0.45
                            or _dist_to_segment(rx, ry, 1.0, 0.0, 3.6, -2.1) <= 0.45
                            or _dist_to_segment(rx, ry, -1.8, 0.0, 1.2, 2.5) <= 0.45
                        ):
                            color = _PINE
                    # Leaf stem
                    elif _dist_to_segment(x, y, 7.6, 24.4, 11.0, 21.0) <= 0.95:
                        color = _FOREST
                    # Bronze bookmark dewdrop at turned corner
                    if math.hypot(x - 23.6, y - 8.4) <= 2.15:
                        color = _BRONZE
            idx = (py * size + px) * 4
            pixels[idx : idx + 4] = bytes(color)
    return bytes(pixels)


def build_recallleaf_png(size: int = 32) -> bytes:
    """Build a valid PNG byte payload for the RecallLeaf icon."""
    rgba = render_recallleaf_rgba(size)
    rows = []
    stride = size * 4
    for row in range(size):
        rows.append(b"\x00" + rgba[row * stride : (row + 1) * stride])
    raw = b"".join(rows)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, level=9))
        + _png_chunk(b"IEND", b"")
    )


def build_recallleaf_ico(sizes: tuple[int, ...] = (32, 48)) -> bytes:
    """Build a valid multi-size PNG-in-ICO Windows icon file in pure Python."""
    pngs = [(sz, build_recallleaf_png(sz)) for sz in sizes]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries = []
    for sz, payload in pngs:
        dim = 0 if sz >= 256 else sz
        entries.append(
            struct.pack(
                "<BBBBHHII",
                dim,
                dim,
                0,
                0,
                1,
                32,
                len(payload),
                offset,
            )
        )
        offset += len(payload)
    return header + b"".join(entries) + b"".join(p for _, p in pngs)


def ensure_desktop_icon(target_dir: Path, *, filename: str = "recallleaf.ico") -> Path:
    """Materialize the RecallLeaf .ico inside the user's local runtime/data folder."""
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    ico_path = target_dir / filename
    if ico_path.is_symlink():
        raise ValueError("icon destination may not be a symbolic link")
    payload = build_recallleaf_ico()
    if not ico_path.exists() or ico_path.read_bytes() != payload:
        tmp = target_dir / f".{filename}.tmp"
        tmp.write_bytes(payload)
        tmp.replace(ico_path)
    return ico_path
