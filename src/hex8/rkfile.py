"""Radio-86RK file formats: .rk/.rkr, .gam/.pki/.rki (E6 prefix), .rks (Specialist), .bin, #!rk86 hex text.

Ported from rk86-js `rk86_file_parser.ts`, `rk86_file_emit.ts` and `rk86_check_sum.ts`.

Tape image layout (big-endian addresses):

    [E6]  start_hi start_lo  end_hi end_lo  payload...  [00 [00]]  E6  sum_hi sum_lo

The leading E6 is written for .gam/.pki/.rki. The footer is optional: some
files end right after the payload, some have one or two zero padding bytes
before the E6 sync byte, some carry extra trailing bytes.

.rks (Specialist) uses little-endian addresses and a little-endian checksum
right after the payload, without sync bytes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePath

SYNC = 0xE6
PREFIXED_EXTENSIONS = {"gam", "pki", "rki"}
RK_EXTENSIONS = {"rk", "rkr"} | PREFIXED_EXTENSIONS
FORMATS = ("auto", "rk", "rks", "bin")


def check_sum(data: bytes) -> int:
    """RK monitor checksum (F82A): high byte accumulates all but the last byte twice."""
    if not data:
        return 0
    total = 0
    for c in data[:-1]:
        total = (total + c + (c << 8)) & 0xFFFF
    return (total & 0xFF00) | ((total + data[-1]) & 0xFF)


@dataclass
class Footer:
    offset: int  # image offset where the footer starts (right after the payload)
    padding: int = 0  # zero bytes before the sync byte
    sync: bool = False  # E6 sync byte present
    stored: int | None = None  # checksum stored in the file
    extra: bytes = b""  # bytes after the checksum (or the whole tail when there is no sync)

    @property
    def length(self) -> int:
        return self.padding + (1 if self.sync else 0) + (2 if self.stored is not None else 0) + len(self.extra)


@dataclass
class RKFile:
    name: str
    image: bytes  # file bytes (decoded from hex text for #!rk86 files)
    format: str  # "rk", "rks" or "bin"
    source: str = "binary"  # "binary" or "hex text"
    prefix: bool = False  # leading E6 byte
    start: int = 0
    end: int = 0
    entry: int = 0
    offset: int = 0  # payload offset inside image
    payload: bytes = b""
    footer: Footer | None = None
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    requested: str = "auto"  # format asked for (by extension or --format), kept when re-parsing after edits

    @property
    def size(self) -> int:
        return len(self.payload)

    @property
    def declared_size(self) -> int:
        return self.end - self.start + 1

    @property
    def extension(self) -> str:
        return file_ext(self.name)

    @property
    def checksum(self) -> int:
        return check_sum(self.payload)

    @property
    def checksum_ok(self) -> bool | None:
        if self.footer is None or self.footer.stored is None:
            return None
        return self.footer.stored == self.checksum


def file_ext(name: str) -> str:
    suffix = PurePath(name).suffix
    return suffix[1:].lower() if suffix else ""


def is_hex_text(raw: bytes) -> bool:
    return raw[:6] == b"#!rk86"


def extract_metadata(text: str) -> dict[str, str]:
    return dict(re.findall(r"!([^ =\t\n\r]+?)=([^ \t\r\n]+)", text))


def convert_hex_to_binary(text: str) -> bytes:
    image = bytearray()
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped or stripped[0] in ";#!":
            continue
        for value in line[5:].split():
            try:
                image.append(int(value, 16) & 0xFF)
            except ValueError:
                pass
    return bytes(image)


def rk_header_plausible(image: bytes) -> bool:
    i = 1 if image[:1] == b"\xe6" else 0
    if len(image) < i + 4:
        return False
    start = image[i] << 8 | image[i + 1]
    end = image[i + 2] << 8 | image[i + 3]
    return end >= start and end - start + 1 <= len(image) - i - 4


def detect_format(name: str, image: bytes) -> str:
    ext = file_ext(name)
    if ext == "rks":
        return "rks"
    if ext in RK_EXTENSIONS:
        return "rk"
    if ext in ("bin", ""):
        return "bin"
    return "rk" if rk_header_plausible(image) else "bin"


def parse(name: str, raw: bytes, fmt: str = "auto") -> RKFile:
    image = raw
    metadata: dict[str, str] = {}
    source = "binary"
    if is_hex_text(raw):
        text = raw.decode("latin-1")
        image = convert_hex_to_binary(text)
        metadata = extract_metadata(text)
        source = "hex text"
    return from_image(name, image, fmt, metadata, source)


def from_image(
    name: str, image: bytes, fmt: str = "auto", metadata: dict[str, str] | None = None, source: str = "binary"
) -> RKFile:
    """Parse file bytes (already decoded from #!rk86 text). Used again after every edit."""
    name = PurePath(name).name
    if fmt == "auto":
        fmt = detect_format(name, image)
    file = RKFile(name=name, image=bytes(image), format=fmt, source=source, metadata=dict(metadata or {}))
    file.requested = fmt
    if len(image) > 0x10000 and fmt == "bin":
        file.warnings.append(f"file is {len(image)} bytes, more than 64K")
    if fmt == "rk":
        _parse_rk(file)
    elif fmt == "rks":
        _parse_rks(file)
    if file.format == "bin":
        _parse_bin(file)
    _apply_entry(file)
    return file


def with_checksum(file: RKFile) -> bytes:
    """File bytes with the stored footer checksum set to the payload checksum."""
    image = bytearray(file.image)
    footer = file.footer
    if footer is None or footer.stored is None:
        return bytes(image)
    s = file.checksum
    if file.format == "rks":
        image[footer.offset : footer.offset + 2] = bytes([s & 0xFF, s >> 8])
    else:
        at = footer.offset + footer.padding + 1  # after the zero padding and the E6 sync byte
        image[at : at + 2] = bytes([s >> 8, s & 0xFF])
    return bytes(image)


def _meta_hex(file: RKFile, key: str) -> int | None:
    value = file.metadata.get(key)
    if value is None:
        return None
    try:
        return int(value, 16) & 0xFFFF
    except ValueError:
        file.warnings.append(f"bad !{key}={value}")
        return None


def _parse_bin(file: RKFile) -> None:
    file.format = "bin"
    file.offset = 0
    file.payload = file.image
    start = _meta_hex(file, "start")
    if start is None:
        start = 0x10000 - len(file.image) if file.name.lower().startswith("mon") else 0
    file.start = start & 0xFFFF
    file.end = (file.start + max(len(file.payload), 1) - 1) & 0xFFFF


def _parse_rk(file: RKFile) -> None:
    image = file.image
    i = 1 if image[:1] == b"\xe6" else 0
    file.prefix = i == 1
    if len(image) < i + 4:
        file.warnings.append("too short for an RK header, shown as raw binary")
        file.format = "bin"
        return
    file.start = image[i] << 8 | image[i + 1]
    file.end = image[i + 2] << 8 | image[i + 3]
    if file.end < file.start:
        file.warnings.append(f"bad RK header: end {file.end:04X} < start {file.start:04X}, shown as raw binary")
        file.format = "bin"
        return
    expected_prefix = file.extension in PREFIXED_EXTENSIONS
    if file.prefix != expected_prefix and file.extension in RK_EXTENSIONS:
        file.warnings.append(
            f".{file.extension} files normally {'start' if expected_prefix else 'do not start'} with E6"
        )
    file.offset = i + 4
    file.payload = image[file.offset : file.offset + file.declared_size]
    if file.size < file.declared_size:
        file.warnings.append(f"truncated: {file.declared_size - file.size} payload bytes missing")
    file.footer = _parse_footer(image, file.offset + file.size)


def _parse_footer(image: bytes, offset: int) -> Footer:
    footer = Footer(offset=offset)
    tail = image[offset:]
    padding = len(tail) - len(tail.lstrip(b"\x00"))
    if padding < len(tail) and tail[padding] == SYNC:
        footer.padding = padding
        footer.sync = True
        if len(tail) >= padding + 3:
            footer.stored = tail[padding + 1] << 8 | tail[padding + 2]
            footer.extra = tail[padding + 3 :]
        else:
            footer.extra = tail[padding + 1 :]
    else:
        footer.extra = tail
    return footer


def _parse_rks(file: RKFile) -> None:
    image = file.image
    if len(image) < 4:
        file.warnings.append("too short for an RKS header, shown as raw binary")
        file.format = "bin"
        return
    file.start = image[0] | image[1] << 8
    file.end = image[2] | image[3] << 8
    if file.end < file.start:
        file.warnings.append(f"bad RKS header: end {file.end:04X} < start {file.start:04X}, shown as raw binary")
        file.format = "bin"
        return
    file.offset = 4
    file.payload = image[4 : 4 + file.declared_size]
    if file.size < file.declared_size:
        file.warnings.append(f"truncated: {file.declared_size - file.size} payload bytes missing")
    offset = 4 + file.size
    tail = image[offset:]
    footer = Footer(offset=offset)
    if len(tail) >= 2:
        footer.stored = tail[0] | tail[1] << 8
        footer.extra = tail[2:]
    else:
        footer.extra = tail
    file.footer = footer


def _apply_entry(file: RKFile) -> None:
    entry = _meta_hex(file, "entry")
    if entry is None:
        entry = file.start
        # Same special cases as rk86-js.
        if file.name == "PVO.GAM":
            entry = 0x3400
        elif file.name == "DSSM-CPM.RKR":
            entry = 0x0100
    file.entry = entry
