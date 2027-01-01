"""Generate a crisp multi-resolution Windows .ico file locally (zero external tools)."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
OUT_ICO = ASSETS_DIR / "app_icon.ico"


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _render_icon_png(size: int) -> bytes:
    """Render a clean rounded dark studio badge with 4 cyan waveform bars."""
    buf = bytearray(size * size * 4)
    pad = size * 0.08
    r_corner = size * 0.24

    def inside_round_rect(x: float, y: float, x0: float, y0: float, x1: float, y1: float, r: float) -> float:
        # Signed distance approximation for smooth anti-aliased edge
        cx = max(x0 + r, min(x1 - r, x))
        cy = max(y0 + r, min(y1 - r, y))
        dx = x - cx
        dy = y - cy
        return (dx * dx + dy * dy) ** 0.5 - r

    bars = [
        (0.27, 0.34, 0.66),
        (0.42, 0.22, 0.78),
        (0.58, 0.29, 0.71),
        (0.73, 0.40, 0.60),
    ]
    bar_half_w = size * 0.042
    stroke_w = max(1.2, size * 0.042)

    for y in range(size):
        fy = y + 0.5
        t = y / max(1, size - 1)
        for x in range(size):
            fx = x + 0.5
            sd = inside_round_rect(fx, fy, pad, pad, size - pad, size - pad, r_corner)
            if sd > 1.0:
                continue
            alpha = max(0.0, min(1.0, 0.5 - sd))
            # Subtle dark navy gradient background
            rr = int(12 + 8 * t)
            gg = int(20 + 14 * t)
            bb = int(34 + 18 * t)

            # Cyan border ring
            if -stroke_w < sd <= 0.6:
                rr, gg, bb = 34, 211, 238

            # 4 rounded cyan/mint waveform bars
            for bx_f, y0_f, y1_f in bars:
                bx = bx_f * size
                by0 = y0_f * size
                by1 = y1_f * size
                by = max(by0 + bar_half_w, min(by1 - bar_half_w, fy))
                bd = ((fx - bx) ** 2 + (fy - by) ** 2) ** 0.5 - bar_half_w
                if bd < 0.8:
                    mix = max(0.0, min(1.0, 0.5 - bd))
                    c_r = int(34 + 18 * (bx_f))
                    c_g = int(211 + 8 * (1.0 - t))
                    c_b = int(238 - 40 * (bx_f - 0.25))
                    rr = int(rr * (1.0 - mix) + c_r * mix)
                    gg = int(gg * (1.0 - mix) + c_g * mix)
                    bb = int(bb * (1.0 - mix) + c_b * mix)

            i = (y * size + x) * 4
            buf[i] = max(0, min(255, rr))
            buf[i + 1] = max(0, min(255, gg))
            buf[i + 2] = max(0, min(255, bb))
            buf[i + 3] = int(alpha * 255)

    raw_rows = b"".join(b"\x00" + bytes(buf[y * size * 4:(y + 1) * size * 4]) for y in range(size))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw_rows, 9))
        + _png_chunk(b"IEND", b"")
    )


def build_ico() -> None:
    sizes = [16, 32, 48, 64, 128, 256]
    images = [_render_icon_png(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = []
    for s, data in zip(sizes, images):
        w = 0 if s >= 256 else s
        h = 0 if s >= 256 else s
        entries.append(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_ICO.write_bytes(header + b"".join(entries) + b"".join(images))
    print(f"Generated {OUT_ICO} ({OUT_ICO.stat().st_size} bytes)")


if __name__ == "__main__":
    build_ico()
