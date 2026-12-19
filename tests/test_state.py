import json
from pathlib import Path

import pytest

from hex8 import state
from hex8.app import Hex8
from hex8.cli import parser, prepare

FILES = Path(__file__).parent / "files"
TENNIS = FILES / "TENNIS.RK"


@pytest.fixture(autouse=True)
def state_file(tmp_path, monkeypatch):
    path = tmp_path / "hex8.json"
    monkeypatch.setenv("HEX8_STATE", str(path))
    return path


def session(*argv):
    args = parser().parse_args([str(TENNIS), *argv])
    raw = TENNIS.read_bytes()
    return prepare(args, raw, state.load(args.file, len(raw)))


async def test_save_and_restore(state_file):
    s = session()
    assert (s.mode, s.doc.cpu, s.offset) == ("Header", "8080", None)
    app = Hex8(s.doc, s.mode, None, s.offset, s.last_mode)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter", "c", "e", "r", "w")  # Disasm, Z80, ASCII, raw, width 32
        await pilot.press("g", *"\b" * 6, *"0105", "enter")
        await pilot.press("r", "asterisk", "down", "asterisk")
        pos, regions = app.pos, [[r.start, r.end] for r in app.doc.regions]
    assert regions and regions[0][0] == 0x101  # raw offset 0105 = payload offset 0101
    state.save(TENNIS, len(TENNIS.read_bytes()), app.snapshot())

    saved = json.loads(state_file.read_text())["files"][str(TENNIS.resolve())]
    assert saved["mode"] == "Disasm" and saved["cpu"] == "Z80" and saved["encoding"] == "ASCII"
    assert saved["raw"] is False and saved["hex_width"] == 32 and saved["offset"] == pos + 4
    assert saved["regions"] == regions

    s = session()
    assert (s.mode, s.doc.cpu, s.doc.encoding, s.doc.hex_width, s.offset) == ("Disasm", "Z80", "ASCII", 32, pos + 4)
    app = Hex8(s.doc, s.mode, None, s.offset, s.last_mode)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.pos == pos and [[r.start, r.end] for r in app.doc.regions] == regions
        row = app.view.row_of(app.pos)
        assert row - app.listing.scroll_offset.y == min(row, app.listing.size.height // 2)  # centered

    s = session("-c", "6502", "-m", "hex")  # options win over the saved state
    assert (s.doc.cpu, s.mode, s.doc.encoding) == ("6502", "Hex", "ASCII")


def test_changed_size_drops_position(state_file):
    state.save(TENNIS, 1, {"mode": "Text", "offset": 50, "regions": [[0, 1]]})
    s = session()
    assert s.mode == "Text" and s.offset is None and not s.doc.regions


def test_corrupt_state_is_ignored(state_file):
    state_file.write_text("{not json")
    assert session().mode == "Header"
    state.save(TENNIS, 10, {"mode": "Hex"})
    assert json.loads(state_file.read_text())["files"]
