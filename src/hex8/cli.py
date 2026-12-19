"""Command line entry point: `hex8 FILE` (or `uvx hex8 FILE`)."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__, state
from .decode import CPUS, ENCODINGS
from .listing import Region
from .rkfile import FORMATS, parse
from .views import DisasmView, Document, HeaderView, HexView, TextView

MODES = {"header": "Header", "text": "Text", "hex": "Hex", "disasm": "Disasm"}


def lookup(choices, value: str) -> str:
    for c in choices:
        if c.lower() == value.lower():
            return c
    raise argparse.ArgumentTypeError(f"choose from {', '.join(choices)}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hex8",
        description="Hiew-like viewer for Radio-86RK files (.rk .rkr .gam .pki .rki .rks .bin, #!rk86 hex text).",
        epilog="The view state of each file (view, CPU, encoding, position, data regions) is kept in ~/.hex8.json.",
    )
    p.add_argument("file", type=Path)
    p.add_argument("-m", "--mode", type=lambda v: lookup(MODES, v), help="initial view: header, text, hex, disasm")
    p.add_argument(
        "-c", "--cpu", type=lambda v: lookup(CPUS, v.removeprefix("i")), help="8080 (default), z80, 6502, 6800"
    )
    p.add_argument("-e", "--encoding", type=lambda v: lookup(ENCODINGS, v), help="RK (default) or ASCII")
    p.add_argument("-f", "--format", choices=FORMATS, default="auto", help="file layout (default: by extension)")
    p.add_argument(
        "-r", "--raw", action="store_true", default=None, help="show the whole file with header and footer bytes"
    )
    p.add_argument("-a", "--address", type=lambda v: int(v, 16), help="initial address (hex)")
    p.add_argument("-n", "--no-state", action="store_true", help="neither restore nor save the state in ~/.hex8.json")
    p.add_argument("-d", "--dump", action="store_true", help="print the view to stdout instead of the TUI")
    p.add_argument("-w", "--width", type=int, default=100, help="line width for --dump of the text view")
    p.add_argument("-V", "--version", action="version", version=f"hex8 {__version__}")
    return p


@dataclass
class Session:
    doc: Document
    mode: str
    offset: int | None = None  # saved file offset of the cursor
    last_mode: str | None = None


def prepare(args: argparse.Namespace, raw: bytes, saved: dict) -> Session:
    """Command line options win over the saved state, which wins over the defaults."""
    file = parse(args.file.name, raw, args.format)

    def pick(value, key, choices, default):
        if value is not None:
            return value
        return saved[key] if saved.get(key) in choices else default

    doc = Document(
        file,
        cpu=pick(args.cpu, "cpu", CPUS, "8080"),
        encoding=pick(args.encoding, "encoding", ENCODINGS, "RK"),
        raw=bool(pick(args.raw, "raw", (True, False), False)) and file.format != "bin",
    )
    doc.hex_width = pick(None, "hex_width", (8, 16, 32), 16)
    for region in saved.get("regions") or []:
        try:
            start, end = int(region[0]), int(region[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= start <= end < file.size and not any(r.start <= end and r.end >= start for r in doc.regions):
            doc.regions.append(Region(start, end))
    doc.regions.sort(key=lambda r: r.start)
    default_mode = "Header" if file.format != "bin" else "Hex"
    mode = MODES[args.mode] if args.mode else pick(None, "mode", tuple(MODES.values()), default_mode)
    offset = saved.get("offset")
    return Session(doc, mode, offset if isinstance(offset, int) else None, saved.get("last_mode"))


def main(argv: list[str] | None = None) -> int:
    p = parser()
    args = p.parse_args(argv)
    try:
        raw = args.file.read_bytes()
    except OSError as e:
        p.error(str(e))
    use_state = not args.no_state and not args.dump
    session = prepare(args, raw, state.load(args.file, len(raw)) if use_state else {})
    doc, mode = session.doc, session.mode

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

    app = Hex8(doc, mode, args.address, session.offset, session.last_mode, path=args.file)
    app.run()
    if use_state and app.ready:
        state.save(args.file, len(raw), app.snapshot())
    return 0


if __name__ == "__main__":
    sys.exit(main())
