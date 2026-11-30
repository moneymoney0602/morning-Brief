"""Draw simple gold-coin PNG icons (no dependencies)."""
import struct, zlib
from pathlib import Path
def png(n, path):
    rows = []
    for y in range(n):
        row = b"\x00"
        for x in range(n):
            dx, dy = x - (n - 1) / 2, y - (n - 1) / 2; r = (dx * dx + dy * dy) ** .5 / (n / 2)
            if r > 0.96: px = (0, 0, 0, 0)
            elif r > 0.80: px = (176, 120, 10, 255)
            elif abs(dy) < n * 0.07 and abs(dx) < n * 0.3: px = (255, 244, 214, 255)
            else: px = (232, 172, 30, 255)
            row += bytes(px)
        rows.append(row)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
for n in (16, 48, 128): png(n, Path(__file__).resolve().parents[1] / "extension" / "icons" / f"{n}.png")
