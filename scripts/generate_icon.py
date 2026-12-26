"""Render the approved SVG without editing its geometry.

See `docs/windows-portable-distribution.md`.
"""

import argparse
import io
import struct
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def main() -> None:
    """Generate the PNG and ICO files from the SVG source, or compare them with ``--check``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare without writing.")
    args = parser.parse_args()
    render = import_module("resvg_py").svg_to_bytes
    image = import_module("PIL.Image")
    svg = (ROOT / "img/icon-concept.svg").read_text(encoding="utf-8")
    source = image.open(io.BytesIO(render(svg_string=svg, width=2048, skip_system_fonts=True)))
    source = source.convert("RGBA")
    png = io.BytesIO()
    source.resize((512, 512), image.Resampling.LANCZOS).save(png, format="PNG")
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    data = bytearray()
    for size in SIZES:
        frame = source.resize((size, size), image.Resampling.LANCZOS)
        # Tk and the Windows shell can both consume 32-bit bottom-up DIBs.
        frame = frame.transpose(image.Transpose.FLIP_TOP_BOTTOM)
        pixels = frame.tobytes("raw", "BGRA")
        stride = ((size + 31) // 32) * 4
        mask = bytearray(stride * size)
        for i, alpha in enumerate(pixels[3::4]):
            if not alpha:
                y, x = divmod(i, size)
                mask[y * stride + x // 8] |= 128 >> (x % 8)
        entry = struct.pack("<IIIHH6I", 40, size, size * 2, 1, 32, 0, len(pixels), 0, 0, 0, 0)
        offset = 6 + 16 * len(SIZES) + len(data)
        data.extend(entry + pixels + mask)
        directory.extend(
            struct.pack(
                "<BBBBHHII",
                size % 256,
                size % 256,
                0,
                0,
                1,
                32,
                len(entry) + len(pixels) + len(mask),
                offset,
            )
        )
    for path, content in (
        (ROOT / "img/icon.png", png.getvalue()),
        (ROOT / "src/mediatrack_forge/app.ico", bytes(directory + data)),
    ):
        if args.check:
            if path.read_bytes() != content:
                raise SystemExit(f"{path.name} differs from the approved render.")
        else:
            path.write_bytes(content)


if __name__ == "__main__":
    main()
