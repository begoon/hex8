"""Disassembly rows and operand previews, ported from rk86-js `src/lib/hexview/listing.ts`."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .decode import Token, character, decode, hex2, hex4, load_table


@dataclass(frozen=True)
class Region:
    start: int
    end: int  # inclusive


@dataclass
class Row:
    pos: int
    length: int
    tokens: list[Token] = field(default_factory=list)
    region: Region | None = None


def code_rows(
    cpu: str, data: bytes, base: int, regions: list[Region], end: int | None = None, boundary: int = 0
) -> list[Row]:
    """Linear sweep from 0 to `end`. Data regions become 16-byte DB rows.

    `boundary` forces an instruction to start at that offset (a jump into an operand).
    """
    if end is None:
        end = len(data)
    rows: list[Row] = []
    regions = sorted(regions, key=lambda r: r.start)
    ri = 0
    pos = 0
    while pos < end:
        while ri < len(regions) and regions[ri].end < pos:
            ri += 1
        region = regions[ri] if ri < len(regions) else None
        if region and region.start <= pos:
            row = Row(pos, min(16, region.end + 1 - pos, end - pos), [], region)
        else:
            stop = boundary if pos < boundary else end
            length, tokens = decode(cpu, data, pos, base + pos, stop, region.start if region else None)
            row = Row(pos, length, tokens)
        rows.append(row)
        pos += row.length
    return rows


BRANCH = re.compile(r"^(?:JMP|JSR|JP|JNZ|JZ|JNC|JC|JPO|JPE|JM|CALL|CNZ|CZ|CNC|CC|CPO|CPE|CP|CM)\?? ")


def monitor_comment(cpu: str, target: int) -> str | None:
    if cpu not in ("8080", "Z80"):
        return None
    entry = load_table("8080-monitor.json").get(hex4(target))
    return entry["comment"] if entry else None


def is_branch(tokens: list[Token]) -> bool:
    return any(BRANCH.match(t.text) for t in tokens)


def branch_target(tokens: list[Token]) -> int | None:
    """Target of a jump/call/relative branch, or of a 16-bit operand."""
    for t in tokens:
        if t.target is not None:
            return t.target
    return None


def immediate8(cpu: str, tokens: list[Token]) -> int | None:
    """Value of an 8-bit immediate operand (MVI A, 30 / LD A,30 / LDA #30), not a port or zero-page address."""
    for i, t in enumerate(tokens):
        if t.operand_bytes != 1:
            continue
        before = "".join(x.text for x in tokens[:i])
        if cpu in ("6502", "6800"):
            immediate = before.endswith("#")
        elif cpu == "8080":
            immediate = not before.startswith(("IN ", "OUT "))
        else:  # Z80: IN A,(n) / OUT (n),A are ports
            immediate = not before.endswith("(")
        return int(t.text, 16) if immediate else None
    return None


def operand_preview(
    cpu: str, data: bytes, base: int, encoding: str, tokens: list[Token], end: int | None = None
) -> tuple[str, str]:
    """Returns (kind, text): kind is "system", "code", "data", "imm" or ""."""
    if end is None:
        end = len(data)
    target = next((t.target for t in tokens if t.operand_bytes == 2), None)
    if target is None:
        value = immediate8(cpu, tokens)
        if value is None:
            return "", ""
        ch = character(value, encoding)
        printable = 32 <= value < 127 or (encoding == "RK" and value == 127)
        return "imm", f"; {hex2(value)} ({value})" + (f" {ch}" if printable else "")
    branch = is_branch(tokens)
    comment = branch and monitor_comment(cpu, target)
    if comment:
        return "system", "; " + comment
    pos = target - base
    if pos < 0 or pos >= end:
        return "", ""
    if branch:
        instructions = []
        while len(instructions) < 6 and pos < end:
            length, toks = decode(cpu, data, pos, base + pos, end)
            instructions.append("".join(t.text for t in toks))
            pos += length
        return "code", "; " + ", ".join(instructions)
    chunk = data[pos : min(pos + 16, end)]
    return "data", "; " + " ".join(hex2(b) for b in chunk) + " | " + "".join(character(b, encoding) for b in chunk)
