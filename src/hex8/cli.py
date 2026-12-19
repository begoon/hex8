"""Command line entry point: `hex8 FILE` (or `uvx hex8 FILE`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .decode import CPUS, ENCODINGS
from .rkfile import FORMATS, parse
from .views import DisasmView, Document, HeaderView, HexView, TextView

MODES = {"header": "Header", "text": "Text", "hex": "Hex", "disasm": "Disasm"}


def lookup(choices, value: str) -> str:
    for c in choices:
        if c.lower() == value.lower():
            return c
    raise argparse.ArgumentTypeError(f"choose from {', '.join(choices)}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="hex8",
        description="Hiew-like viewer for Radio-86RK files (.rk .rkr .gam .pki .rki .rks .bin, #!rk86 hex text).",
    )
    p.add_argument("file", type=Path)
    p.add_argument("-m", "--mode", type=lambda v: lookup(MODES, v), help="initial view: header, text, hex, disasm")
    p.add_argument(
        "-c",
        "--cpu",
        type=lambda v: lookup(CPUS, v.removeprefix("i")),
        default="8080",
        help="8080 (default), z80, 6502, 6800",
    )
    p.add_argument("-e", "--encoding", type=lambda v: lookup(ENCODINGS, v), default="RK", help="RK (default) or ASCII")
    p.add_argument("-f", "--format", choices=FORMATS, default="auto", help="file layout (default: by extension)")
    p.add_argument("-r", "--raw", action="store_true", help="show the whole file with header and footer bytes")
    p.add_argument("-a", "--address", type=lambda v: int(v, 16), help="initial address (hex)")
    p.add_argument("-d", "--dump", action="store_true", help="print the view to stdout instead of the TUI")
    p.add_argument("-w", "--width", type=int, default=100, help="line width for --dump of the text view")
    p.add_argument("-V", "--version", action="version", version=f"hex8 {__version__}")
    args = p.parse_args(argv)

    try:
        raw = args.file.read_bytes()
    except OSError as e:
        p.error(str(e))
    file = parse(args.file.name, raw, args.format)
    doc = Document(file, cpu=args.cpu, encoding=args.encoding, raw=args.raw and file.format != "bin")
    mode = MODES[args.mode] if args.mode else ("Header" if file.format != "bin" else "Hex")

    if args.dump:
        view = {"Header": HeaderView, "Text": TextView, "Hex": HexView, "Disasm": DisasmView}[mode](doc)
        view.rebuild(args.width)
        lines = view.plain()
        if args.address is not None and view.follows_cursor:
            pos = doc.pos_of_address(args.address) if not doc.raw else args.address
            if pos is not None:
                lines = lines[view.row_of(pos) :]
        try:
            sys.stdout.write("\n".join(line.rstrip() for line in lines) + "\n")
        except BrokenPipeError:
            pass
        return 0

    from .app import Hex8

    Hex8(doc, mode, args.address).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
