import os
from pathlib import Path

from hex8 import palette as P
from hex8.app import Hex8, find, parse_search
from hex8.rkfile import parse
from hex8.views import Document

FILES = Path(__file__).parent / "files"


def make(name="TENNIS.RK", mode="Header") -> Hex8:
    return Hex8(Document(parse(name, (FILES / name).read_bytes())), mode)


async def test_views_and_navigation():
    app = make()
    async with app.run_test(size=(120, 40)) as pilot:
        assert app.mode == "Header"
        await pilot.press("enter")
        assert app.mode == "Hex"
        await pilot.press("tab")
        assert app.mode == "Disasm"
        await pilot.press("down", "down", "down")  # 4000 NOP, 4001 LXI, 4004 CALL, 4007 CALL
        assert app.pos == 7
        await pilot.press("right")  # CALL F803 is outside the file
        assert "outside" in app.message
        await pilot.press("g")
        await pilot.press(*"4002", "enter")  # operand byte -> realign
        assert app.pos == 2 and app.doc.boundary == 2
        await pilot.press("backspace")
        assert app.pos == 7
        await pilot.press("c")
        assert app.doc.cpu == "Z80"
        await pilot.press("e")
        assert app.doc.encoding == "ASCII"
        await pilot.press("f8")
        assert app.mode == "Header"
        await pilot.press("f8")
        assert app.mode == "Disasm"


async def test_raw_mode_and_regions():
    app = make(mode="Disasm")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("asterisk", "down", "down", "asterisk")
        assert app.doc.regions and app.doc.regions[0].start == 0
        await pilot.press("u")
        assert not app.doc.regions
        await pilot.press("home", "r")
        assert app.doc.raw and app.pos == 0
        assert app.frame_status() == rf"\[ disasm ]═\[ 8080 ]═\[ RK ]═\[ [bold {P.LIGHT_RED}]Raw[/] ]═\[ Saved ]"
        await pilot.press("end")
        assert app.doc.zone(app.pos) == "footer"
        await pilot.press("r")
        assert not app.doc.raw
        await pilot.press("c", "e")
        assert app.frame_status() == r"\[ disasm ]═\[ z80 ]═\[ ASCII ]═\[ Parsed ]═\[ Saved ]"
    app = Hex8(Document(parse("t.bin", bytes(4))), "Hex")
    async with app.run_test(size=(120, 40)):
        assert app.frame_status() == r"\[ hex ]═\[ 8080 ]═\[ RK ]═\[ Binary ]═\[ Saved ]"


async def test_goto_centers():
    app = make(mode="Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("g", "backspace", "backspace", "backspace", "backspace", *"4400", "enter")
        listing = app.listing
        row = app.view.row_of(app.pos)
        assert app.pos == 0x400 and row - listing.scroll_offset.y == listing.size.height // 2
        await pilot.press("g", "backspace", "backspace", "backspace", "backspace", *"4010", "enter")
        assert listing.scroll_offset.y == 0  # near the top: no negative scroll


async def test_escape():
    app = make(mode="Disasm")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("g", "escape")  # closes the prompt only
        assert app.is_running and type(app.screen).__name__ != "Prompt"
        await pilot.press("asterisk", "escape")  # cancels the mark only
        assert app.is_running and app.mark is None
        await pilot.press("escape")
        assert not app.is_running


async def test_goto_from_header_centers():
    app = make(mode="Header")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("g", *"\b" * 4, *"4400", "enter")
        await pilot.pause()
        listing = app.listing
        assert app.mode == "Hex" and app.pos == 0x400
        assert app.view.row_of(app.pos) - listing.scroll_offset.y == listing.size.height // 2
        await pilot.press("f8", "f8")  # to Header and back keeps the cursor in view, centered
        await pilot.pause()
        assert app.mode == "Hex"
        assert app.view.row_of(app.pos) - listing.scroll_offset.y == listing.size.height // 2


async def test_view_switch_does_not_split_instructions():
    app = make(mode="Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        # 4004: CD 18 F8 CALL F818. Put the hex cursor on its operand, then switch to Disasm.
        await pilot.press("right", "right", "right", "right", "right")
        assert app.pos == 5
        app.set_mode("Disasm")
        await pilot.pause()
        view = app.view
        assert app.doc.boundary == 0
        row = view.rows[view.row_of(app.pos)]
        assert (row.pos, "".join(t.text for t in row.tokens)) == (4, "CALL F818")
        await pilot.press("g", *"\b" * 4, *"4005", "enter")  # an explicit jump still realigns
        assert app.doc.boundary == 5
        await pilot.press("g", *"\b" * 4, *"4010", "enter")  # and the next jump clears it
        assert app.doc.boundary == 0


async def test_enter_follows_imm16_with_history():
    app = make(mode="Disasm")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("down")  # 4001 LXI H, 45EE
        await pilot.press("enter")
        assert app.mode == "Disasm" and app.doc.address(app.pos) == 0x45EE
        await pilot.press("g", *"\b" * 4, *"40C8", "enter")  # CALL 40E0
        await pilot.press("enter")
        assert app.doc.address(app.pos) == 0x40E0
        await pilot.press("down", "enter")  # 40E3 MOV A, M: no 16-bit operand, stays and says why
        assert "no 16-bit operand" in app.message
        await pilot.press("backspace")
        assert app.doc.address(app.pos) == 0x40C8
        await pilot.press("backspace")
        assert app.doc.address(app.pos) == 0x45EE
        await pilot.press("backspace")
        assert app.doc.address(app.pos) == 0x4001
        await pilot.press("backspace")
        assert "no return address" in app.message
        await pilot.press("tab")
        assert app.mode == "Text"


async def test_find():
    app = make(mode="Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("slash", *"CD 18 F8", "enter")
        assert app.pos == 4
        await pilot.press("n")
        assert app.pos == 0x40
        await pilot.press("m", "1")
        assert app.mode == "Header"
        await pilot.press("f4")
        assert app.mode == "Text"
        await pilot.press("f4", "f4", "f4")
        assert app.mode == "Header"
        await pilot.press("shift+f4")
        assert type(app.screen).__name__ == "ModeMenu"
        await pilot.press("4")
        assert app.mode == "Disasm"


def test_search_patterns():
    assert parse_search("cd ?? f8", "RK") == (b"\xcd\x00\xf8", [True, False, True])
    assert parse_search("CD18F8", "RK")[0] == b"\xcd\x18\xf8"
    assert parse_search('"ОЧКОВ"', "RK")[0] == bytes([0x6F, 0x7E, 0x6B, 0x6F, 0x77])
    assert find(b"abcabc", b"bc", [True, True], 2) == 4
    assert find(b"abcabc", b"bc", [True, True], 5) == 1


async def test_snapshot(tmp_path):
    for mode in ("Header", "Disasm"):
        app = make(mode=mode)
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            app.save_screenshot(str(tmp_path / f"{mode}.svg"))
            if os.environ.get("HEX8_SHOTS"):
                app.save_screenshot(os.environ["HEX8_SHOTS"] + f"/{mode}.svg")


def test_jump_arrows():
    from hex8.views import DisasmView

    # 3000: JMP 3000 (self), 3003: JZ 3000 (back), 3006: CALL 3010 (forward), 3009: LXI H, 3000 (not a branch)
    code = bytes([0xC3, 0x00, 0x30, 0xCA, 0x00, 0x30, 0xCD, 0x10, 0x30, 0x21, 0x00, 0x30])
    f = parse("t.rk", bytes([0x30, 0x00, 0x30, len(code) - 1]) + code)
    for raw in (False, True):
        view = DisasmView(Document(f, raw=raw))
        view.rebuild(80)
        lines = [line for line in view.plain() if "30" in line[:4] or raw]
        text = "\n".join(lines)
        assert "JMP   3000 ↺" in text and "JZ    3000 ↑" in text and "CALL  3010 ↓" in text
        assert "LXI   H, 3000 ↑" not in text and "LXI   H, 3000 ↓" not in text


def test_hex_view_shows_regions():
    from hex8 import palette as P
    from hex8.listing import Region
    from hex8.views import HexView

    doc = Document(parse("TENNIS.RK", (FILES / "TENNIS.RK").read_bytes()))
    doc.regions = [Region(2, 5)]
    view = HexView(doc)

    def byte_styles(text):
        spans = [str(span.style) for span in text.spans if text.plain[span.start : span.end].strip()]
        return spans[1:]  # without the address

    styles = byte_styles(view.render(0, -1, None))
    assert styles[2:6] == [P.DATA] * 4 and P.DATA not in styles[:2] + styles[6:16]
    doc.raw = True  # the same payload bytes, now 4 bytes further on
    styles = byte_styles(view.render(0, -1, None))
    assert styles[6:10] == [P.DATA] * 4 and P.DATA not in styles[4:6]
