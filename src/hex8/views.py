"""View models: Header, Text, Hex and Disasm rows rendered as rich Text.

All views share one cursor: a byte offset `pos` into the current buffer (the
payload, or the whole file in raw mode), so switching views keeps the place.
"""

from __future__ import annotations

from bisect import bisect_right

from rich.text import Text

from .decode import character, decode, hex2, hex4
from .listing import Region, Row, branch_target, code_rows, is_branch, operand_preview
from .palette import (
    ADDR,
    ARROW,
    BAD,
    BYTES,
    CHARS,
    COMMENT,
    CURSOR,
    DATA,
    DIM,
    FOOTER,
    HEADER,
    LABEL,
    MARK,
    MNEMONIC,
    NOTE,
    OK,
    OPCODE,
    OPERAND,
    SYSTEM,
    TARGET,
    TEXT,
    TITLE,
    UNDOC,
    VALUE,
)
from .rkfile import RKFile, from_image, with_checksum


class Document:
    """The opened file plus view settings shared by all views."""

    def __init__(self, file: RKFile, cpu: str = "8080", encoding: str = "RK", raw: bool = False):
        self.file = file
        self.saved = file.image  # bytes as on disk (after the last save)
        self.undo: list[tuple[int, bytes]] = []  # (file offset, bytes before the edit)
        self.cpu = cpu
        self.encoding = encoding
        self.raw = raw
        self.regions: list[Region] = []  # payload offsets
        self.boundary = 0
        self.hex_width = 16

    @property
    def modified(self) -> bool:
        return self.file.image != self.saved

    def file_offset(self, pos: int) -> int:
        return pos if self.raw else self.file.offset + pos

    def patch(self, pos: int, values: bytes) -> int:
        """Overwrite bytes at a buffer position (payload or raw); returns how many were written.

        Writes stop at the end of the current buffer (the payload, or the whole file in raw mode).
        The file is parsed again, so header and footer edits in raw mode take effect at once.
        """
        values = values[: max(0, len(self.data) - pos)]
        if not values:
            return 0
        at = self.file_offset(pos)
        image = bytearray(self.file.image)
        self.undo.append((at, bytes(image[at : at + len(values)])))
        image[at : at + len(values)] = values
        self.reparse(bytes(image))
        return len(values)

    def undo_last(self) -> tuple[int, int] | None:
        """Revert the last edit; returns (file offset, length) or None when there is nothing to undo."""
        if not self.undo:
            return None
        at, old = self.undo.pop()
        image = bytearray(self.file.image)
        image[at : at + len(old)] = old
        self.reparse(bytes(image))
        return at, len(old)

    def reparse(self, image: bytes) -> None:
        f = self.file
        self.file = from_image(f.name, image, f.requested, f.metadata, f.source)

    def image_to_save(self, update_checksum: bool) -> bytes:
        """What F9 writes; with update_checksum the stored checksum is set to match the payload."""
        return with_checksum(self.file) if update_checksum else self.file.image

    def mark_saved(self, image: bytes) -> None:
        self.reparse(image)
        self.saved = self.file.image

    @property
    def data(self) -> bytes:
        return self.file.image if self.raw else self.file.payload

    @property
    def base(self) -> int:
        return 0 if self.raw else self.file.start

    def address(self, pos: int) -> int:
        return self.base + pos

    def load_address(self, pos: int) -> int:
        """Load address of a buffer offset, also in raw mode (where the shown address is a file offset)."""
        return (self.file.start + pos - (self.file.offset if self.raw else 0)) & 0xFFFF

    def pos_of_address(self, address: int) -> int | None:
        pos = address - self.base
        return pos if 0 <= pos < len(self.data) else None

    def addr_text(self, pos: int) -> str:
        return f"{self.address(pos):05X}" if self.raw and len(self.data) > 0x10000 else hex4(self.address(pos))

    def in_region(self, pos: int) -> bool:
        """Is a buffer position inside a data region? Regions are kept as payload offsets."""
        offset = pos - (self.file.offset if self.raw else 0)
        return any(r.start <= offset <= r.end for r in self.regions)

    def zone(self, pos: int) -> str:
        """In raw mode: "header", "footer" or "payload" for a file offset."""
        if not self.raw or self.file.format == "bin":
            return "payload"
        if pos < self.file.offset:
            return "header"
        if pos >= self.file.offset + self.file.size:
            return "footer"
        return "payload"

    def char(self, b: int) -> str:
        return character(b, self.encoding)


def jump_arrow(here: int, target: int) -> str:
    """Hiew-style direction of a jump or call: ↑ backward, ↓ forward, ↺ to itself."""
    return "↑" if target < here else "↓" if target > here else "↺"


class View:
    name = ""
    follows_cursor = True  # cursor is a byte position (False: just scroll rows)

    def __init__(self, doc: Document):
        self.doc = doc

    def rebuild(self, width: int) -> None:
        pass

    def row_count(self) -> int:
        raise NotImplementedError

    def row_of(self, pos: int) -> int:
        raise NotImplementedError

    def pos_of(self, row: int) -> int:
        raise NotImplementedError

    def render(self, row: int, cursor: int, mark: int | None) -> Text:
        raise NotImplementedError

    def plain(self) -> list[str]:
        return [self.render(i, -1, None).plain for i in range(self.row_count())]


class HexView(View):
    name = "Hex"

    def row_count(self) -> int:
        return (len(self.doc.data) + self.doc.hex_width - 1) // self.doc.hex_width

    def row_of(self, pos: int) -> int:
        return pos // self.doc.hex_width

    def pos_of(self, row: int) -> int:
        return row * self.doc.hex_width

    def render(self, row: int, cursor: int, mark: int | None) -> Text:
        doc, w = self.doc, self.doc.hex_width
        data = doc.data
        start = row * w
        t = Text()
        t.append(doc.addr_text(start), ADDR)
        t.append(": ")
        chars = Text()
        for i in range(w):
            pos = start + i
            if i and i % 8 == 0:
                t.append(" ")
            if pos >= len(data):
                t.append("   ")
                continue
            b = data[pos]
            zone = doc.zone(pos)
            in_region = doc.in_region(pos)
            style = HEADER if zone == "header" else FOOTER if zone == "footer" else DATA if in_region else BYTES
            if mark is not None and min(mark, cursor) <= pos <= max(mark, cursor):
                style += " " + MARK
            if pos == cursor:
                style = CURSOR
            t.append(hex2(b), style)
            t.append(" ")
            cstyle = CURSOR if pos == cursor else (DATA if in_region else CHARS if 32 <= b < 128 else DIM)
            chars.append(doc.char(b), cstyle)
        t.append(" ")
        t.append_text(chars)
        return t


class TextView(View):
    name = "Text"

    def __init__(self, doc: Document):
        super().__init__(doc)
        self.starts: list[int] = [0]
        self.wrap = 64

    def rebuild(self, width: int) -> None:
        self.wrap = max(16, width - 7)
        data = self.doc.data
        starts, pos, col = [0], 0, 0
        n = len(data)
        while pos < n:
            b = data[pos]
            pos += 1
            col += 1
            if b == 0x0D and pos < n and data[pos] == 0x0A:
                pos += 1
            if (b in (0x0A, 0x0D) or col >= self.wrap) and pos < n:
                starts.append(pos)
                col = 0
        self.starts = starts

    def row_count(self) -> int:
        return len(self.starts) if self.doc.data else 0

    def row_of(self, pos: int) -> int:
        return max(0, bisect_right(self.starts, pos) - 1)

    def pos_of(self, row: int) -> int:
        return self.starts[row]

    def render(self, row: int, cursor: int, mark: int | None) -> Text:
        doc = self.doc
        start = self.starts[row]
        end = self.starts[row + 1] if row + 1 < len(self.starts) else len(doc.data)
        t = Text()
        t.append(doc.addr_text(start), ADDR)
        t.append("  ")
        for pos in range(start, end):
            b = doc.data[pos]
            if b in (0x0A, 0x0D):
                continue
            zone = doc.zone(pos)
            style = HEADER if zone == "header" else FOOTER if zone == "footer" else (TEXT if 32 <= b < 128 else DIM)
            t.append(doc.char(b), style)
        if row == self.row_of(cursor):
            t.stylize(CURSOR)
        return t


class DisasmView(View):
    name = "Disasm"

    def __init__(self, doc: Document):
        super().__init__(doc)
        self.rows: list[Row] = []
        self.starts: list[int] = []
        self.key = None

    def rebuild(self, width: int) -> None:
        doc = self.doc
        key = (doc.cpu, doc.raw, tuple(doc.regions), doc.boundary, id(doc.data))
        if key == self.key:
            return
        self.key = key
        regions = doc.regions
        if doc.raw:  # regions are kept as payload offsets
            regions = [Region(r.start + doc.file.offset, r.end + doc.file.offset) for r in regions]
        self.rows = code_rows(doc.cpu, doc.data, doc.base, regions, boundary=doc.boundary)
        self.starts = [r.pos for r in self.rows]

    def row_count(self) -> int:
        return len(self.rows)

    def row_of(self, pos: int) -> int:
        return max(0, bisect_right(self.starts, pos) - 1)

    def pos_of(self, row: int) -> int:
        return self.starts[row]

    def is_row_start(self, pos: int) -> bool:
        r = self.row_of(pos)
        return bool(self.starts) and self.starts[r] == pos

    def target16(self, row: int) -> int | None:
        """The 16-bit operand of a row (jump/call target or data address such as LXI H, 45EE)."""
        r = self.rows[row]
        if r.region:
            return None
        return next((t.target for t in r.tokens if t.operand_bytes == 2), None)

    def target(self, row: int) -> int | None:
        r = self.rows[row]
        return None if r.region else branch_target(r.tokens)

    def render(self, row: int, cursor: int, mark: int | None) -> Text:
        doc = self.doc
        r = self.rows[row]
        data = doc.data
        chunk = data[r.pos : r.pos + r.length]
        t = Text()
        t.append(doc.addr_text(r.pos), ADDR)
        t.append("  ")
        slots = 16 if r.region else (4 if doc.cpu == "Z80" else 3)
        t.append(" ".join(hex2(b) for b in chunk).ljust(3 * slots - 1), DATA if r.region else OPCODE)
        t.append("  ")
        if r.region:
            t.append("".join(doc.char(b) for b in chunk), DATA)
        else:
            first = r.tokens[0].text if r.tokens else ""
            mnemonic, _, rest = first.partition(" ")
            undoc = mnemonic.endswith("?")
            if mnemonic.startswith("DB"):
                t.append(first, DATA)
            else:
                t.append(mnemonic.ljust(6) if rest or len(r.tokens) > 1 else mnemonic, UNDOC if undoc else MNEMONIC)
                t.append(rest, OPERAND)
                branch = is_branch(r.tokens)
                for tok in r.tokens[1:]:
                    t.append(tok.text, TARGET if tok.target is not None else OPERAND)
                    if branch and tok.operand_bytes == 2 and tok.target is not None:
                        t.append(" " + jump_arrow(doc.load_address(r.pos), tok.target), ARROW)
                kind, preview = operand_preview(doc.cpu, data, doc.base, doc.encoding, r.tokens)
                if preview:
                    t.pad_right(max(0, 48 - t.cell_len))
                    t.append(preview, SYSTEM if kind == "system" else COMMENT)
        if doc.zone(r.pos) != "payload":
            t.stylize(HEADER if doc.zone(r.pos) == "header" else FOOTER, 0, 4)
        if mark is not None and min(mark, cursor) <= r.pos <= max(mark, cursor):
            t.stylize(MARK)
        if row == self.row_of(cursor):
            t.stylize(CURSOR)
        return t


class HeaderView(View):
    name = "Header"
    follows_cursor = False

    def __init__(self, doc: Document):
        super().__init__(doc)
        self.lines: list[Text] = []

    def rebuild(self, width: int) -> None:
        self.lines = header_lines(self.doc)

    def row_count(self) -> int:
        return len(self.lines)

    def row_of(self, pos: int) -> int:
        return 0

    def pos_of(self, row: int) -> int:
        return 0

    def render(self, row: int, cursor: int, mark: int | None) -> Text:
        return self.lines[row]


FORMAT_NAMES = {
    "rk": "Radio-86RK tape image (big-endian addresses)",
    "rks": "Specialist tape image (little-endian addresses)",
    "bin": "raw binary (no header)",
}


def _hexbytes(data: bytes, limit: int = 16) -> str:
    s = " ".join(hex2(b) for b in data[:limit])
    return s + (f" … (+{len(data) - limit})" if len(data) > limit else "")


def header_lines(doc: Document) -> list[Text]:
    f = doc.file
    lines: list[Text] = []

    def line(label: str = "", value: str | Text = "", style: str = VALUE) -> None:
        t = Text()
        t.append(f"  {label:<14}", LABEL)
        if isinstance(value, Text):
            t.append_text(value)
        else:
            t.append(value, style)
        lines.append(t)

    def title(s: str) -> None:
        lines.append(Text())
        lines.append(Text(" " + s, TITLE + " underline"))

    title("File")
    line("name", f.name)
    line(
        "file size",
        f"{len(f.image)} bytes ({hex4(len(f.image)) if len(f.image) <= 0xFFFF else hex(len(f.image))})"
        + (" decoded from #!rk86 hex text" if f.source == "hex text" else ""),
    )
    line("format", f"{f.format.upper()} — {FORMAT_NAMES[f.format]}" + (f", .{f.extension}" if f.extension else ""))
    if f.metadata:
        line("metadata", " ".join(f"!{k}={v}" for k, v in f.metadata.items()))

    if f.format != "bin":
        title("Header")
        i = 1 if f.prefix else 0
        hb = Text()
        hb.append(_hexbytes(f.image[: f.offset]), HEADER)
        hb.append(f"   (file offset 0000..{hex4(f.offset - 1)})", NOTE)
        line("bytes", hb)
        line("E6 prefix", "yes" if f.prefix else "no")
        endian = "LE" if f.format == "rks" else "BE"
        line("start", f"{hex4(f.start)}   (bytes {_hexbytes(f.image[i : i + 2])}, {endian})")
        line("end", f"{hex4(f.end)}   (bytes {_hexbytes(f.image[i + 2 : i + 4])}, {endian})")
        line(
            "size",
            f"{hex4(f.declared_size)} = {f.declared_size} bytes"
            + ("" if f.size == f.declared_size else f", only {f.size} present"),
        )
    title("Payload")
    line("load address", f"{hex4(f.start)}..{hex4(f.start + max(f.size, 1) - 1)}")
    line("entry", hex4(f.entry) + ("" if f.entry == f.start else "   (differs from start)"))
    line("file offset", f"{hex4(f.offset)}..{hex4(f.offset + max(f.size, 1) - 1)}" if f.size else "empty")
    line("first bytes", _hexbytes(f.payload))
    line("checksum", hex4(f.checksum) + "   (RK monitor F82A)")

    if f.footer is not None:
        ft = f.footer
        title("Footer")
        fb = Text()
        fb.append(_hexbytes(f.image[ft.offset :], 24) or "none", FOOTER)
        if ft.length:
            fb.append(f"   (file offset {hex4(ft.offset)}..{hex4(ft.offset + ft.length - 1)})", NOTE)
        line("bytes", fb)
        if f.format == "rk":
            line("padding", f"{ft.padding} zero byte(s)")
            line("sync E6", "yes" if ft.sync else "no", VALUE if ft.sync else BAD)
        if ft.stored is None:
            line("checksum", "not stored", NOTE)
        else:
            c = Text()
            c.append(f"stored {hex4(ft.stored)}, computed {hex4(f.checksum)}  ")
            c.append("OK" if f.checksum_ok else "MISMATCH", OK if f.checksum_ok else BAD)
            line("checksum", c)
        if ft.extra:
            line("trailing", f"{len(ft.extra)} byte(s): {_hexbytes(ft.extra)}", BAD)

    if f.warnings:
        title("Warnings")
        for w in f.warnings:
            line("", w, BAD)

    pos = doc.file.entry - doc.file.start
    if 0 <= pos < f.size:
        title(f"Entry {hex4(f.entry)} ({doc.cpu})")
        for _ in range(8):
            if pos >= f.size:
                break
            length, tokens = decode(doc.cpu, f.payload, pos, f.start + pos)
            t = Text()
            t.append(f"  {hex4(f.start + pos)}  ", ADDR)
            t.append(" ".join(hex2(b) for b in f.payload[pos : pos + length]).ljust(12), OPCODE)
            t.append("".join(tok.text for tok in tokens), MNEMONIC)
            kind, preview = operand_preview(doc.cpu, f.payload, f.start, doc.encoding, tokens)
            if preview:
                t.append("  " + preview, SYSTEM if kind == "system" else COMMENT)
            lines.append(t)
            pos += length
    lines.append(Text())
    return lines
