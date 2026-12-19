import shutil
from pathlib import Path

import pytest

from hex8.app import Hex8, parse_bytes
from hex8.rkfile import parse
from hex8.views import Document

FILES = Path(__file__).parent / "files"


@pytest.fixture
def tennis(tmp_path, monkeypatch):
    monkeypatch.setenv("HEX8_STATE", str(tmp_path / "state.json"))
    path = tmp_path / "TENNIS.RK"
    shutil.copy(FILES / "TENNIS.RK", path)
    return path


def make(path: Path, mode: str) -> Hex8:
    return Hex8(Document(parse(path.name, path.read_bytes())), mode, path=path)


def row_text(app, pos):
    view = app.view
    row = view.rows[view.row_of(pos)]
    return "".join(t.text for t in row.tokens)


async def type_bytes(pilot, text):
    await pilot.press("a")
    await pilot.pause()
    await pilot.press(*text, "enter")
    await pilot.pause()


async def test_hex_edit_undo_save(tennis):
    original = tennis.read_bytes()
    app = make(tennis, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await type_bytes(pilot, "CD 18 F8")
        assert app.doc.data[:3] == b"\xcd\x18\xf8" and app.pos == 3  # the hex cursor moves past the bytes
        assert app.doc.modified and "Modified" in app.frame_status()

        await pilot.press("A", "y")  # undo, confirmed
        await pilot.pause()
        assert app.doc.data[:3] == original[4:7] and not app.doc.modified

        await pilot.press("home")
        await type_bytes(pilot, '"HI"')
        await pilot.press("f9")
        await pilot.pause()
        assert type(app.screen).__name__ == "SaveDialog"
        assert app.screen.update_checksum()  # Parsed view: "Update checksum" is on
        await pilot.press("y")
        await pilot.pause()
        assert not app.doc.modified and "Saved" in app.frame_status()

    saved = parse(tennis.name, tennis.read_bytes())
    assert saved.payload[:2] == b"HI" and saved.payload[2:] == original[6 : 4 + 0x800]
    assert saved.checksum_ok  # the stored checksum was updated with the payload


async def test_disasm_edit_redisassembles(tennis):
    app = make(tennis, "Disasm")
    async with app.run_test(size=(120, 40)) as pilot:
        assert row_text(app, 0) == "NOP"
        await type_bytes(pilot, "C3 00 40")
        assert app.pos == 0 and row_text(app, 0) == "JMP 4000"
        assert row_text(app, 3) == "MOV B, L"  # 4003: 45, the rest is decoded again from the new end


async def test_raw_header_edit_moves_load_address(tennis):
    app = make(tennis, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("r", "home")
        await type_bytes(pilot, "50 00 57 FF")
        assert (app.doc.file.start, app.doc.file.end) == (0x5000, 0x57FF)


async def test_quit_asks_when_modified(tennis):
    app = make(tennis, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await type_bytes(pilot, "FF")  # the first byte is 00: writing 00 would change nothing
        await pilot.press("q")
        await pilot.pause()
        assert type(app.screen).__name__ == "Confirm"
        await pilot.press("n")
        await pilot.pause()
        assert app.is_running
        await pilot.press("escape")  # Esc quits too, and asks too
        await pilot.press("y")
        await pilot.pause()
        assert not app.is_running
    assert tennis.read_bytes() == (FILES / "TENNIS.RK").read_bytes()  # nothing saved


async def test_edit_only_in_hex_and_disasm_and_bad_input(tennis):
    app = make(tennis, "Header")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("a")
        assert "Hex or Disasm" in app.message
        await pilot.press("f8")  # back to Hex
        await type_bytes(pilot, "ZZ")
        assert "not a hex byte" in app.message and not app.doc.modified
        await pilot.press("A")
        assert "nothing to undo" in app.message


def test_parse_bytes():
    assert parse_bytes("cd 18 f8", "RK") == b"\xcd\x18\xf8"
    assert parse_bytes("CD18F8", "RK") == b"\xcd\x18\xf8"
    assert parse_bytes('"ПРИВЕТ"', "RK") == bytes([0x70, 0x72, 0x69, 0x77, 0x65, 0x74])
    assert parse_bytes(" ".join(["00"] * 17), "RK").startswith("at most 16")
    assert parse_bytes("123", "RK").startswith("odd number")
    assert parse_bytes("", "RK") == "nothing to write"


async def test_save_in_raw_mode_keeps_checksum_unless_checked(tennis):
    stored = parse(tennis.name, tennis.read_bytes()).footer.stored
    app = make(tennis, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("r", "g", *"\b" * 4, *"0004", "enter")  # raw: first payload byte
        await type_bytes(pilot, "FF")
        await pilot.press("f9")
        await pilot.pause()
        assert not app.screen.update_checksum()  # Raw view: off
        await pilot.press("y")
        await pilot.pause()
    f = parse(tennis.name, tennis.read_bytes())
    assert f.payload[0] == 0xFF and f.footer.stored == stored and not f.checksum_ok

    app = make(tennis, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("r", "g", *"\b" * 4, *"0005", "enter")
        await type_bytes(pilot, "EE")
        await pilot.press("f9")
        await pilot.pause()
        await pilot.press("u")  # tick "Update checksum"
        assert app.screen.update_checksum()
        await pilot.press("y")
        await pilot.pause()
    assert parse(tennis.name, tennis.read_bytes()).checksum_ok


async def test_save_cancel_and_no_checksum_box_for_bin(tmp_path, monkeypatch):
    monkeypatch.setenv("HEX8_STATE", str(tmp_path / "state.json"))
    path = tmp_path / "x.bin"
    path.write_bytes(bytes(8))
    app = make(path, "Hex")
    async with app.run_test(size=(120, 40)) as pilot:
        await type_bytes(pilot, "C3")
        await pilot.press("f9")
        await pilot.pause()
        assert not app.screen.query("TVCheckBox")  # no stored checksum: no box
        await pilot.press("escape")
        await pilot.pause()
        assert app.doc.modified and path.read_bytes() == bytes(8)
