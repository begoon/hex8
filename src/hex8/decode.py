"""Table-driven 8080 / Z80 / 6502 / 6800 decoder, ported from rk86-js `src/lib/hexview/decode.ts`.

Templates use placeholders: {byte}, {word} (little-endian), {wordBE} (big-endian),
{rel} (signed 8-bit relative branch), {disp} (Z80 index displacement), {index} (IX/IY).
A trailing "?" on the mnemonic marks an undocumented alias.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources

CPUS = ("8080", "Z80", "6502", "6800")
ENCODINGS = ("RK", "ASCII")
RK_CYRILLIC = "ЮАБЦДЕФГХИЙКЛМНОПЯРСТУЖВЬЫЗШЭЩЧЪ"


def hex2(value: int) -> str:
    return f"{value & 0xFF:02X}"


def hex4(value: int) -> str:
    return f"{value & 0xFFFF:04X}"


def character(value: int, encoding: str) -> str:
    if encoding == "RK" and 96 <= value <= 127:
        return RK_CYRILLIC[value - 96]
    return chr(value) if 32 <= value < 127 else "."


def encode_text(text: str, encoding: str) -> bytes:
    """Inverse of `character` for search strings."""
    out = bytearray()
    for ch in text:
        if encoding == "RK":
            index = RK_CYRILLIC.find(ch.upper())
            if index >= 0:
                out.append(96 + index)
                continue
            ch = ch.upper()  # RK has no lowercase Latin: 60-7F are Cyrillic
        out.append(ord(ch) & 0xFF)
    return bytes(out)


@cache
def load_table(name: str) -> dict:
    return json.loads(resources.files("hex8").joinpath("tables", name).read_text(encoding="utf-8"))


def tables() -> dict:
    zilog = load_table("z80.json")
    return {
        "8080": load_table("8080.json"),
        "6502": load_table("6502.json"),
        "6800": load_table("6800.json"),
        "Z80": zilog,
    }


@cache
def parts(template: str) -> tuple[str, ...]:
    return tuple(p for p in re.split(r"(\{\w+\})", template) if p)


@dataclass(frozen=True)
class Token:
    text: str
    target: int | None = None
    operand_bytes: int = 0


def _signed(value: int) -> int:
    return value if value < 128 else value - 256


def decode(
    cpu: str, data: bytes, start: int, address: int, end: int | None = None, data_start: int | None = None
) -> tuple[int, list[Token]]:
    """Decode one instruction at data[start] (loaded at `address`). Returns (length, tokens).

    Never reads past `end`: an instruction that would cross it becomes `DB xx`.
    If the instruction overlaps `data_start` it becomes `DB` of the bytes up to it.
    """
    n = len(data)
    if end is None:
        end = n

    def at(i: int) -> int:
        return data[i] if 0 <= i < n else 0

    def key(i: int) -> str:
        return f"{at(i):02x}"

    fallback = (1, [Token("DB " + hex2(at(start)))])
    t = tables()
    cursor = start
    index = ""
    displacement: int | None = None
    if cpu == "Z80":
        zilog = t["Z80"]
        if at(cursor) in (0xDD, 0xFD):
            index = "IX" if at(cursor) == 0xDD else "IY"
            cursor += 1
        if at(cursor) == 0xCB:
            cursor += 1
            if index:
                displacement = at(cursor)
                cursor += 1
            template = (zilog["indexCB"] if index else zilog["cb"]).get(key(cursor))
            cursor += 1
        elif at(cursor) == 0xED:
            cursor += 1
            template = zilog["ed"].get(key(cursor))
            cursor += 1
        else:
            k = key(cursor)
            cursor += 1
            template = (index and zilog["index"].get(k)) or zilog["base"].get(k)
    else:
        template = t[cpu].get(key(cursor))
        cursor += 1
    if not template:
        return fallback

    tokens: list[Token] = []
    for part in parts(template):
        if part == "{index}":
            tokens.append(Token(index))
        elif part in ("{word}", "{wordBE}"):
            first, second = at(cursor), at(cursor + 1)
            cursor += 2
            target = first << 8 | second if part == "{wordBE}" else first | second << 8
            tokens.append(Token(hex4(target), target, 2))
        elif part == "{rel}":
            delta = _signed(at(cursor))
            cursor += 1
            target = (address + cursor - start + delta) & 0xFFFF
            tokens.append(Token(hex4(target), target))
        elif part == "{disp}":
            if displacement is None:
                displacement = at(cursor)
                cursor += 1
            delta = _signed(displacement)
            tokens.append(Token(("-" if delta < 0 else "+") + hex2(abs(delta))))
        elif part == "{byte}":
            tokens.append(Token(hex2(at(cursor)), operand_bytes=1))
            cursor += 1
        else:
            tokens.append(Token(part))
    if data_start is not None and data_start <= end and cursor > data_start:
        values = ", ".join(hex2(b) for b in data[start:data_start])
        return data_start - start, [Token("DB " + values)]
    return (cursor - start, tokens) if cursor <= end else fallback
