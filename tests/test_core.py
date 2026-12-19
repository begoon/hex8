from pathlib import Path

import pytest

from hex8.decode import CPUS, character, decode, encode_text
from hex8.listing import Region, code_rows, operand_preview
from hex8.rkfile import check_sum, parse

HERE = Path(__file__).parent
FILES = HERE / "files"
RK86_FILES = HERE.parent.parent / "rk86-js" / "docs" / "files"


def golden_data() -> bytes:
    return (HERE / "golden" / "input.bin").read_bytes()


@pytest.mark.parametrize("cpu", CPUS)
def test_decode_matches_rk86_js(cpu):
    """tests/golden/*.txt come from rk86-js decode.ts via tools/golden.ts."""
    data, base = golden_data(), 0x4000
    lines, pos = [], 0
    while pos < len(data):
        length, tokens = decode(cpu, data, pos, base + pos)
        kind, preview = operand_preview(cpu, data, base, "RK", tokens)
        if (cpu == "Z80" and kind == "system") or kind == "imm":
            preview = ""  # hex8 extras: monitor comments for Z80 too, imm8 comments
        if kind == "data":
            preview = preview.replace(" | ", " - ", 1)  # hex8 separates dump and chars with "|"
        lines.append(
            f"{base + pos:04X} {length} {''.join(t.text for t in tokens)}" + (f" {preview}" if preview else "")
        )
        pos += length
    expected = (HERE / "golden" / f"{cpu}.txt").read_text(encoding="utf-8").splitlines()
    assert lines == expected


@pytest.mark.parametrize(
    "cpu, code, expected",
    [
        ("8080", b"\x3e\x30", "; 30 (48) 0"),  # MVI A, 30
        ("8080", b"\xfe\x0d", "; 0D (13)"),  # CPI 0D: not printable, no char
        ("8080", b"\x3e\x61", "; 61 (97) А"),  # RK encoding: 61 is Cyrillic А
        ("8080", b"\xd3\x30", ""),  # OUT 30: a port
        ("Z80", b"\x3e\x41", "; 41 (65) A"),  # LD A,41
        ("Z80", b"\xdb\x41", ""),  # IN A,(41)
        ("6502", b"\xa9\x20", "; 20 (32)  "),  # LDA #20
        ("6502", b"\xa5\x20", ""),  # LDA 20: zero page
        ("6800", b"\x86\x7f", "; 7F (127) Ъ"),  # LDAA #7F
    ],
)
def test_immediate_comment(cpu, code, expected):
    _, tokens = decode(cpu, code, 0, 0)
    assert operand_preview(cpu, code, 0, "RK", tokens)[1] == expected


def test_check_sum():
    assert check_sum(b"") == 0
    assert check_sum(b"\x01") == 0x0001
    assert check_sum(b"\x01\x02") == 0x0103


@pytest.mark.parametrize(
    "name, start, end, prefix, padding",
    [
        ("TENNIS.RK", 0x4000, 0x47FF, False, 1),
        ("PUSHER.GAM", 0, 0x4A5, True, 0),
        ("CONSTMAG.RKR", 0x3000, 0x3071, False, 2),
    ],
)
def test_rk_files(name, start, end, prefix, padding):
    f = parse(name, (FILES / name).read_bytes())
    assert (f.format, f.start, f.end, f.prefix) == ("rk", start, end, prefix)
    assert f.footer.sync and f.footer.padding == padding and f.footer.extra == b""
    assert f.checksum_ok
    assert f.entry == start
    assert not f.warnings


def test_rks_and_bin():
    payload = bytes(range(10))
    s = check_sum(payload)
    rks = bytes([0x00, 0x30, 0x09, 0x30]) + payload + bytes([s & 0xFF, s >> 8])
    f = parse("x.rks", rks)
    assert (f.format, f.start, f.end, f.checksum_ok) == ("rks", 0x3000, 0x3009, True)
    f = parse("mon32.bin", bytes(0x800))
    assert (f.format, f.start, f.end) == ("bin", 0xF800, 0xFFFF)
    f = parse("dump", bytes(4))
    assert (f.format, f.start, f.footer) == ("bin", 0, None)


def test_hex_text():
    text = b"#!rk86 !start=1000 !entry=1003\n0000 C3 03 10\n; comment\n0003 76\n"
    f = parse("t.bin", text)
    assert (f.source, f.payload, f.start, f.entry) == ("hex text", b"\xc3\x03\x10\x76", 0x1000, 0x1003)


def test_truncated_and_bad_header():
    f = parse("t.rk", bytes([0x10, 0x00, 0x10, 0x0F, 1, 2, 3]))
    assert f.size == 3 and "truncated" in f.warnings[0]
    f = parse("t.rk", bytes([0x10, 0x00, 0x00, 0x0F, 1, 2, 3]))
    assert f.format == "bin" and "bad RK header" in f.warnings[0]


def test_encoding():
    assert character(0x60, "RK") == "Ю" and character(0x60, "ASCII") == "`"
    assert encode_text("Привет", "RK") == bytes([0x70, 0x72, 0x69, 0x77, 0x65, 0x74])


def test_regions_and_boundary():
    data = bytes([0x21, 0x34, 0x12, 0x00, 0x00, 0xC9])
    rows = code_rows("8080", data, 0, [Region(3, 4)])
    assert [(r.pos, r.length, r.region is not None) for r in rows] == [(0, 3, False), (3, 2, True), (5, 1, False)]
    rows = code_rows("8080", data, 0, [], boundary=1)
    assert [(r.pos, "".join(t.text for t in r.tokens)) for r in rows][:2] == [(0, "DB 21"), (1, "INR M")]


@pytest.mark.skipif(not RK86_FILES.exists(), reason="needs ../rk86-js checkout")
def test_rk86_js_corpus_checksums():
    bad = []
    for path in sorted(RK86_FILES.iterdir()):
        f = parse(path.name, path.read_bytes())
        if f.format == "rk" and not f.checksum_ok:
            bad.append(path.name)
    assert bad == ["I8080TST.GAM", "OilsWell.rkr"]  # genuinely bad checksums in those images
