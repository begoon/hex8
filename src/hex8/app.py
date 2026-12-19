"""Textual TUI: a Hiew-style viewer over the views in `views.py`."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from rich.markup import escape
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.widgets import Static

from . import __version__
from . import palette as P
from .decode import CPUS, ENCODINGS, encode_text, hex2, hex4
from .dialogs import Confirm, Help, ModeMenu, Prompt, SaveDialog
from .listing import Region
from .views import CURSOR, DisasmView, Document, HeaderView, HexView, TextView, View

MODES = ("Header", "Text", "Hex", "Disasm")
CYCLE = ("Text", "Hex", "Disasm")
HEX_WIDTHS = (8, 16, 32)

KEYS = [
    ("1", "Help"),
    ("2", "CPU"),
    ("3", "Enc"),
    ("4", "Mode"),
    ("5", "Goto"),
    ("6", "Raw"),
    ("7", "Find"),
    ("8", "Header"),
    ("9", "Save"),
    ("10", "Quit"),
]

HELP = """\
[b]hex8[/b] {version} — Radio-86RK file viewer

[b]Views[/b]
  Tab             cycle Text → Hex → Disasm
  Enter           Disasm: go to the 16-bit operand address; elsewhere: like Tab
  F4              next view: Header → Text → Hex → Disasm
  Shift+F4  m     choose the view from a menu
  F8  i           header / footer of the RK file (again: back)

[b]Settings[/b]
  F2  c           CPU: 8080 → Z80 → 6502 → 6800
  F3  e           encoding: RK (60-7F Cyrillic) ↔ ASCII
  F6  r           raw file with header/footer bytes ↔ payload at load addresses
  w               hex bytes per row: 8 / 16 / 32

[b]Navigation[/b]
  ↑ ↓ PgUp PgDn   move; ← → move by byte in Hex
  Home End        start / end
  F5  g           go to address (hex; file offset in raw mode), or "entry"
  →               follow jump/call/operand target (Disasm, Text)
  ← Backspace     return from a follow or goto (any number of steps back)
  F7  /           find hex bytes (CD 18 F8, ?? = any) or "text"
  Shift+F7  n     find next

[b]Editing[/b] (Hex, Disasm)
  a               overwrite up to 16 bytes at the cursor: hex (CD 18 F8) or "text"
  A               undo the last edit (asks first)
  F9              save (asks first; "Update checksum" is on in Parsed, off in Raw)

[b]Data regions[/b] (Disasm)
  *               mark start, then * again at end: show the range as DB rows
  u               turn the region under the cursor back into code
  Esc             cancel the mark

  F10  q  Esc     quit (Esc cancels a pending mark first)
"""


def help_text() -> str:
    """HELP with the key column (the first 18 characters of indented lines) in white."""
    lines = []
    for line in HELP.format(version=__version__).splitlines():
        if line.startswith("  ") and line[2] != " " and len(line) > 18:
            keys = line[:18].rstrip()
            line = f"  [b {P.WHITE}]{keys[2:]}[/]" + line[len(keys) :]
        lines.append(line)
    return "\n".join(lines) + "\n"


class Listing(ScrollView, can_focus=True):
    DEFAULT_CSS = """
    Listing {
        background: #0000AA; color: #FFFF55; overflow-x: hidden;
        border: double #FFFFFF; border-title-align: center; border-title-color: #FFFFFF; border-title-style: bold;
        border-subtitle-align: right; border-subtitle-color: #FFFFFF;
        scrollbar-background: #0000AA; scrollbar-background-hover: #0000AA; scrollbar-background-active: #0000AA;
        scrollbar-color: #00AAAA; scrollbar-color-hover: #55FFFF; scrollbar-color-active: #55FFFF;
        scrollbar-size-vertical: 1;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("up", "move(-1)", show=False),
        Binding("down", "move(1)", show=False),
        Binding("pageup", "page(-1)", show=False),
        Binding("pagedown", "page(1)", show=False),
        Binding("left", "left", show=False),
        Binding("right", "right", show=False),
        Binding("home", "edge(0)", show=False),
        Binding("end", "edge(1)", show=False),
        Binding("ctrl+home", "edge(0)", show=False),
        Binding("ctrl+end", "edge(1)", show=False),
        Binding("tab", "app.cycle", show=False),
        Binding("enter", "app.enter", show=False),
    ]

    @property
    def viewer(self) -> Hex8:
        return self.app  # type: ignore[return-value]

    def render_line(self, y: int) -> Strip:
        app = self.viewer
        view = app.view
        row = self.scroll_offset.y + y
        width = self.size.width
        style = self.rich_style
        if row >= view.row_count():
            if row == 0:
                return (
                    Strip(list(Text(" (empty)", P.NOTE).render(app.console, end="")))
                    .apply_style(style)
                    .adjust_cell_length(width, style)
                )
            return Strip.blank(width, style)
        text = view.render(row, app.pos if view.follows_cursor else -1, app.mark)
        text.no_wrap = True
        if view.follows_cursor and not isinstance(view, HexView) and row == view.row_of(app.pos):
            text.pad_right(max(0, width - text.cell_len))
            text.stylize(CURSOR)
        strip = Strip(list(text.render(app.console, end="")))
        return strip.apply_style(style).crop(0, width).adjust_cell_length(width, style)

    def on_resize(self) -> None:
        self.viewer.refresh_view()

    def update_size(self) -> None:
        self.virtual_size = Size(self.scrollable_content_region.width, self.viewer.view.row_count())

    def show_row(self, row: int, keep: bool = False) -> None:
        height = max(1, self.size.height)
        top = self.scroll_offset.y
        if keep:
            return
        if row < top:
            self.scroll_to(y=row, animate=False, immediate=True)
        elif row >= top + height:
            self.scroll_to(y=row - height + 1, animate=False, immediate=True)

    def action_move(self, delta: int) -> None:
        self.viewer.move_rows(delta)

    def action_page(self, direction: int) -> None:
        self.viewer.move_rows(direction * max(1, self.size.height - 1), page=True)

    def action_left(self) -> None:
        self.viewer.left()

    def action_right(self) -> None:
        self.viewer.right()

    def action_edge(self, end: int) -> None:
        self.viewer.edge(bool(end))


class StatusBar(Static):
    DEFAULT_CSS = "StatusBar { background: #AAAAAA; color: #000000; height: 1; }"


class KeyBar(Static):
    DEFAULT_CSS = "KeyBar { background: #AAAAAA; color: #000000; height: 1; }"

    def on_mount(self) -> None:
        t = Text(no_wrap=True, overflow="crop")
        for key, label in KEYS:
            t.append(f" F{key}", P.HOTKEY)
            t.append(f" {label} ", P.BAR)
        self.update(t)


class Hex8(App):
    TITLE = "hex8"
    CSS = "#_default { background: #0000AA; }"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("f1,question_mark", "help", show=False),
        Binding("f2,c", "cpu", show=False),
        Binding("f3,e", "encoding", show=False),
        Binding("f4", "next_mode", show=False),
        Binding("shift+f4,f16,m", "mode_menu", show=False),
        Binding("f5,g", "goto", show=False),
        Binding("f6,r", "raw", show=False),
        Binding("f7,slash", "find", show=False),
        Binding("shift+f7,f19,n", "find_next", show=False),
        Binding("f8,i", "header", show=False),
        Binding("w", "width", show=False),
        Binding("f9", "save", show=False),
        Binding("a", "edit", show=False),
        Binding("A", "undo", show=False),
        Binding("f10,q", "request_quit", show=False),
        Binding("backspace", "back", show=False),
        Binding("asterisk", "mark", show=False),
        Binding("u", "unmark", show=False),
        Binding("escape", "escape", show=False),
    ]

    def __init__(
        self,
        doc: Document,
        mode: str = "Header",
        address: int | None = None,
        offset: int | None = None,
        last_mode: str | None = None,
        path: Path | None = None,
    ):
        super().__init__()
        self.doc = doc
        self.views: dict[str, View] = {
            "Header": HeaderView(doc),
            "Text": TextView(doc),
            "Hex": HexView(doc),
            "Disasm": DisasmView(doc),
        }
        self.mode = mode
        self.last_mode = last_mode if last_mode in CYCLE else ("Hex" if mode == "Header" else mode)
        self.pos = 0
        self.header_top = 0
        self.mark: int | None = None
        self.history: list[int] = []
        self.search: bytes | None = None
        self.search_mask: list[bool] = []
        self.message = ""
        self.start_address = address
        self.start_offset = offset
        self.path = path
        self.ready = False  # set once mounted: only then is there a state worth saving

    @property
    def view(self) -> View:
        return self.views[self.mode]

    @property
    def listing(self) -> Listing:
        return self.query_one(Listing)

    def compose(self) -> ComposeResult:
        yield StatusBar(id="status")
        yield Listing()
        yield KeyBar()

    def on_mount(self) -> None:
        self.ready = True
        self.listing.focus()
        self.refresh_view()
        self.call_after_refresh(self.place_start)

    def place_start(self) -> None:
        """Initial cursor (-a or saved), once the listing has its size so centering works."""
        if self.start_address is not None:
            self.jump(self.start_address, remember=False)
        elif self.start_offset is not None:
            pos = self.start_offset - (0 if self.doc.raw else self.doc.file.offset)
            if 0 <= pos < len(self.doc.data):
                self.set_pos(pos)
                self.center()

    def snapshot(self) -> dict:
        """View state saved to ~/.hex8.json on exit."""
        doc = self.doc
        return {
            "mode": self.mode,
            "last_mode": self.last_mode,
            "cpu": doc.cpu,
            "encoding": doc.encoding,
            "raw": doc.raw,
            "hex_width": doc.hex_width,
            "offset": self.pos + (0 if doc.raw else doc.file.offset),
            "regions": [[r.start, r.end] for r in doc.regions],
        }

    # ---- state -------------------------------------------------------------

    def refresh_view(self, keep_scroll: bool = False) -> None:
        listing = self.listing
        self.view.rebuild(max(listing.size.width, 20))
        n = len(self.doc.data)
        self.pos = max(0, min(self.pos, n - 1)) if n else 0
        listing.update_size()
        if self.view.follows_cursor and self.view.row_count():
            listing.show_row(self.view.row_of(self.pos), keep_scroll)
        listing.refresh()
        self.update_status()

    def update_status(self) -> None:
        doc, f = self.doc, self.doc.file
        t = Text(no_wrap=True, overflow="ellipsis", style=P.BAR)

        t.append(" ≡ ")
        if f.format != "bin":
            t.append(f"  {f.format.upper()} {hex4(f.start)}-{hex4(f.end)} entry {hex4(f.entry)} ")
            ok = f.checksum_ok
            t.append("✓" if ok else "✗" if ok is False else "–", P.BAR_OK if ok else P.BAR_BAD)
        data = doc.data
        if data and self.view.follows_cursor:
            t.append(f"   {doc.addr_text(self.pos)}: {hex2(data[self.pos])}")
            t.append(f"  off {hex4(self.pos + (0 if doc.raw else f.offset))}")
        if self.mark is not None:
            t.append(f"  mark {doc.addr_text(self.mark)}", P.BAR_BAD)
        if self.message:
            t.append("  ")
            t.append(f" {self.message} ", P.ERROR)
        self.query_one("#status", StatusBar).update(t)
        listing = self.listing
        listing.border_title = rf"\[ {escape(f.name)} ]"
        listing.border_subtitle = self.frame_status()

    def frame_status(self) -> str:
        """Bottom-right of the window frame: [ hex ]═[ z80 ]═[ RK ]═[ Parsed ]."""
        doc = self.doc
        if doc.file.format == "bin":
            layout = "Binary"  # nothing to parse: the file is the payload
        elif doc.raw:
            layout = f"[bold {P.LIGHT_RED}]Raw[/]"
        else:
            layout = "Parsed"
        state = f"[bold {P.YELLOW}]Modified[/]" if doc.modified else "Saved"
        items = [self.mode.lower(), doc.cpu.lower(), doc.encoding, layout, state]
        return "═".join(rf"\[ {item} ]" for item in items)

    def say(self, message: str) -> None:
        self.message = message
        self.update_status()

    def set_pos(self, pos: int) -> None:
        self.message = ""
        n = len(self.doc.data)
        self.pos = max(0, min(pos, n - 1)) if n else 0
        self.refresh_view()

    def jump(self, address: int, remember: bool = True, is_offset: bool = False) -> None:
        pos = address if is_offset else self.doc.pos_of_address(address)
        if pos is None or not 0 <= pos < len(self.doc.data):
            self.say(f"{hex4(address)} is outside the file")
            return
        if remember:
            self.history.append(self.pos)
        if self.mode == "Header":
            self.mode = self.last_mode
        self.align(pos)
        self.set_pos(pos)
        self.center()

    def center(self) -> None:
        """Scroll so the cursor row is in the middle of the screen (after goto, follow, find, return).

        Done again after the next refresh: when the view has just changed (e.g. from Header),
        the new virtual size is not applied yet and the scroll would be clamped to the old one.
        """
        self._center()
        self.call_after_refresh(self._center)

    def _center(self) -> None:
        view = self.view
        if view.follows_cursor and view.row_count():
            listing = self.listing
            top = max(0, view.row_of(self.pos) - listing.size.height // 2)
            listing.scroll_to(y=top, animate=False, immediate=True)

    def align(self, pos: int) -> None:
        """Make an instruction start at pos in the disassembly: only for explicit jumps (goto, follow,
        return) into the middle of an instruction. Elsewhere the cursor just sits on the instruction
        that contains pos, so view switches, restored positions and finds never split code."""
        disasm = self.views["Disasm"]
        assert isinstance(disasm, DisasmView)
        self.doc.boundary = 0  # a new jump replaces the previous forced start
        disasm.rebuild(0)
        if not disasm.is_row_start(pos):
            self.doc.boundary = pos
            disasm.rebuild(0)

    # ---- movement ------------------------------------------------------------

    def move_rows(self, delta: int, page: bool = False) -> None:
        view = self.view
        if not view.follows_cursor:
            listing = self.listing
            listing.scroll_to(y=listing.scroll_offset.y + delta, animate=False)
            return
        if not view.row_count():
            return
        if isinstance(view, HexView):
            self.set_pos(self.pos + delta * self.doc.hex_width)
            if page:
                self.listing.scroll_to(y=self.listing.scroll_offset.y + delta, animate=False, immediate=True)
            return
        row = max(0, min(view.row_of(self.pos) + delta, view.row_count() - 1))
        if page:
            self.listing.scroll_to(y=self.listing.scroll_offset.y + delta, animate=False, immediate=True)
        self.set_pos(view.pos_of(row))

    def edge(self, end: bool) -> None:
        view = self.view
        if not view.follows_cursor:
            self.listing.scroll_to(y=view.row_count() if end else 0, animate=False)
            return
        if not view.row_count():
            return
        self.set_pos(
            view.pos_of(view.row_count() - 1)
            if end and not isinstance(view, HexView)
            else (len(self.doc.data) - 1 if end else 0)
        )

    def left(self) -> None:
        if isinstance(self.view, HexView):
            self.set_pos(self.pos - 1)
        else:
            self.action_back()

    def action_enter(self) -> None:
        """Disasm: go to the 16-bit operand of the cursor row (Backspace returns). Other views: cycle."""
        view = self.view
        if not isinstance(view, DisasmView):
            self.action_cycle()
            return
        if not view.row_count():
            return
        target = view.target16(view.row_of(self.pos))
        if target is None:
            self.say("no 16-bit operand on this line (Tab cycles the views)")
        else:
            self.jump(target)

    def right(self) -> None:
        view = self.view
        if isinstance(view, HexView):
            self.set_pos(self.pos + 1)
        elif isinstance(view, DisasmView) and view.row_count():
            target = view.target(view.row_of(self.pos))
            if target is None:
                self.say("no target on this line")
            else:
                self.jump(target)
        elif isinstance(view, TextView):
            self.action_back()

    # ---- actions -------------------------------------------------------------

    def modal_open(self) -> bool:
        return isinstance(self.screen, ModalScreen)

    def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        if self.mode == "Header":
            self.header_top = self.listing.scroll_offset.y
        else:
            self.last_mode = self.mode
        self.mode = mode
        self.message = ""
        self.refresh_view()
        if mode == "Header":
            top = self.header_top
            self.listing.scroll_to(y=top, animate=False, immediate=True)
            self.call_after_refresh(lambda: self.listing.scroll_to(y=top, animate=False, immediate=True))
        else:
            self.center()

    def action_next_mode(self) -> None:
        if not self.modal_open():
            self.set_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])

    def action_cycle(self) -> None:
        if self.modal_open():
            return
        current = self.mode if self.mode in CYCLE else self.last_mode
        self.set_mode(CYCLE[(CYCLE.index(current) + (0 if self.mode == "Header" else 1)) % len(CYCLE)])

    def action_header(self) -> None:
        if not self.modal_open():
            self.set_mode(self.last_mode if self.mode == "Header" else "Header")

    def action_mode_menu(self) -> None:
        if self.modal_open():
            return

        def chosen(mode: str | None) -> None:
            if mode:
                self.set_mode(mode)

        self.push_screen(ModeMenu(MODES, self.mode), chosen)

    def action_cpu(self) -> None:
        if self.modal_open():
            return
        self.doc.cpu = CPUS[(CPUS.index(self.doc.cpu) + 1) % len(CPUS)]
        self.doc.boundary = 0
        self.views["Header"].rebuild(0)
        self.refresh_view()

    def action_encoding(self) -> None:
        if self.modal_open():
            return
        self.doc.encoding = ENCODINGS[(ENCODINGS.index(self.doc.encoding) + 1) % len(ENCODINGS)]
        self.refresh_view()

    def action_raw(self) -> None:
        if self.modal_open():
            return
        doc = self.doc
        if doc.file.format == "bin":
            self.say("raw binary: no header to show")
            return
        shift = doc.file.offset if not doc.raw else -doc.file.offset
        doc.raw = not doc.raw
        doc.boundary = 0
        self.mark = None
        self.history.clear()
        self.pos = max(0, self.pos + shift)
        if doc.raw and self.pos == doc.file.offset and self.mode != "Header":
            self.pos = 0  # show the header bytes when starting from the top
        self.refresh_view()

    def action_width(self) -> None:
        if self.modal_open():
            return
        self.doc.hex_width = HEX_WIDTHS[(HEX_WIDTHS.index(self.doc.hex_width) + 1) % len(HEX_WIDTHS)]
        self.refresh_view()

    def action_help(self) -> None:
        if not self.modal_open():
            self.push_screen(Help(help_text()))

    def action_goto(self) -> None:
        if self.modal_open():
            return
        hint = "hex file offset (raw mode)" if self.doc.raw else "hex load address, or entry / start / end"

        def chosen(value: str | None) -> None:
            if not value or not value.strip():
                return
            v = value.strip().lower()
            f = self.doc.file
            named = {"entry": f.entry, "start": f.start, "end": f.start + max(f.size, 1) - 1}
            if v in named and not self.doc.raw:
                self.jump(named[v])
                return
            try:
                address = int(v.removeprefix("0x").removesuffix("h"), 16)
            except ValueError:
                self.say(f"bad address: {value}")
                return
            self.jump(address, is_offset=self.doc.raw)

        self.push_screen(Prompt("Go to", "Address", self.doc.addr_text(self.pos), hint), chosen)

    def action_back(self) -> None:
        if self.modal_open():
            return
        if not self.history:
            self.say("no return address")
            return
        pos = self.history.pop()
        self.align(pos)
        self.set_pos(pos)
        self.center()

    def action_find(self) -> None:
        if self.modal_open():
            return

        def chosen(value: str | None) -> None:
            if not value:
                return
            pattern = parse_search(value, self.doc.encoding)
            if pattern is None:
                self.say(f"bad pattern: {value}")
                return
            self.search, self.search_mask = pattern
            self.action_find_next()

        self.push_screen(Prompt("Find", "Bytes", "", 'hex like CD 18 F8 (?? = any byte) or "text"'), chosen)

    def action_find_next(self) -> None:
        if self.modal_open():
            return
        if not self.search:
            self.action_find()
            return
        found = find(self.doc.data, self.search, self.search_mask, self.pos + 1)
        if found is None:
            self.say("not found")
            return
        if self.mode == "Header":
            self.mode = self.last_mode
        self.history.append(self.pos)
        self.set_pos(found)
        self.center()
        if found <= self.history[-1]:
            self.say("wrapped to the top")

    def action_mark(self) -> None:
        if self.modal_open() or self.mode != "Disasm":
            if self.mode != "Disasm":
                self.say("data regions are set in Disasm view")
            return
        if self.mark is None:
            self.mark = self.pos
            self.refresh_view()
            return
        doc = self.doc
        view = self.view
        assert isinstance(view, DisasmView)
        lo, hi = sorted((self.mark, self.pos))
        hi_row = view.rows[view.row_of(hi)]
        hi = hi_row.pos + hi_row.length - 1
        shift = doc.file.offset if doc.raw else 0
        lo, hi = lo - shift, hi - shift
        if any(r.start <= hi and r.end >= lo for r in doc.regions):
            self.mark = None
            self.say("that range overlaps an existing data region")
            return
        doc.regions = sorted([*doc.regions, Region(lo, hi)], key=lambda r: r.start)
        self.mark = None
        self.refresh_view()

    def action_unmark(self) -> None:
        if self.modal_open():
            return
        doc = self.doc
        pos = self.pos - (doc.file.offset if doc.raw else 0)
        kept = [r for r in doc.regions if not r.start <= pos <= r.end]
        if len(kept) == len(doc.regions):
            self.say("no data region here")
            return
        doc.regions = kept
        self.refresh_view()

    # ---- editing -------------------------------------------------------------

    def action_edit(self) -> None:
        if self.modal_open():
            return
        view = self.view
        if not isinstance(view, (HexView, DisasmView)):
            self.say("edit bytes in the Hex or Disasm view")
            return
        data = self.doc.data
        if not data:
            return
        if isinstance(view, DisasmView):
            row = view.rows[view.row_of(self.pos)]
            self.pos = row.pos  # edit the whole instruction under the cursor
            current = data[row.pos : row.pos + row.length]
        else:
            current = data[self.pos : self.pos + 1]
        pos = self.pos
        where = self.doc.addr_text(pos)

        def chosen(value: str | None) -> None:
            if value is None:
                return
            values = parse_bytes(value, self.doc.encoding)
            if isinstance(values, str):
                self.say(values)
                return
            written = self.doc.patch(pos, values)
            if written < len(values):
                self.say(f"only {written} of {len(values)} bytes fit before the end")
            if isinstance(self.view, HexView):
                self.set_pos(pos + written)
            else:
                self.set_pos(pos)

        self.push_screen(
            Prompt(
                f"Edit {where}", "Bytes", " ".join(hex2(b) for b in current), 'up to 16 hex bytes (CD 18 F8) or "text"'
            ),
            chosen,
        )

    def action_undo(self) -> None:
        if self.modal_open():
            return
        if not self.doc.undo:
            self.say("nothing to undo")
            return
        at, old = self.doc.undo[-1]
        n = len(old)

        def answered(yes: bool | None) -> None:
            if not yes:
                return
            self.doc.undo_last()
            pos = at - (0 if self.doc.raw else self.doc.file.offset)
            self.set_pos(pos)
            self.say(f"undone: {n} byte(s) at file offset {hex4(at)}")

        message = (
            f"Undo the last edit: {n} byte(s) at file offset {hex4(at)}?\nRestore {' '.join(hex2(b) for b in old)}"
        )
        self.push_screen(Confirm("Undo", message), answered)

    def action_save(self) -> None:
        if self.modal_open():
            return
        doc, f = self.doc, self.doc.file
        if self.path is None:
            self.say("no file to save to")
            return
        if f.source == "hex text":
            self.say("saving #!rk86 hex text files is not supported")
            return
        if not doc.modified:
            self.say("no changes to save")
            return
        changed = sum(a != b for a, b in zip(f.image, doc.saved, strict=False)) + abs(len(f.image) - len(doc.saved))
        lines = [f"Save {self.path.name}?", f"{changed} byte(s) edited."]
        footer = f.footer
        has_checksum = footer is not None and footer.stored is not None
        if has_checksum:
            state = "matches" if footer.stored == f.checksum else "does not match"
            lines.append(f"Stored checksum {hex4(footer.stored)} {state} the payload ({hex4(f.checksum)}).")

        def answered(update_checksum: bool | None) -> None:
            if update_checksum is None:
                return
            image = doc.image_to_save(update_checksum)
            try:
                self.path.write_bytes(image)
            except OSError as e:
                self.say(f"cannot save: {e}")
                return
            doc.mark_saved(image)
            self.refresh_view()
            self.say(f"saved {self.path.name}" + (" with an updated checksum" if update_checksum else ""))

        # Parsed view: keep the tape image valid. Raw view: the bytes are written exactly as edited.
        self.push_screen(SaveDialog("\n".join(lines), (not doc.raw) if has_checksum else None), answered)

    def action_request_quit(self) -> None:
        if self.modal_open():
            return
        if not self.doc.modified:
            self.exit()
            return

        def answered(yes: bool | None) -> None:
            if yes:
                self.exit()

        message = "There are unsaved changes.\nQuit and discard them? (F9 saves)"
        self.push_screen(Confirm("Quit", message, default_yes=False), answered)

    def action_escape(self) -> None:
        if self.modal_open():
            return
        if self.mark is not None:
            self.mark = None
            self.refresh_view()
        else:
            self.action_request_quit()


def parse_bytes(value: str, encoding: str) -> bytes | str:
    """Bytes typed in the edit dialog: hex (CD 18 F8 or CD18F8) or "text". Returns an error message on bad input."""
    v = value.strip()
    if not v:
        return "nothing to write"
    if v[0] in "\"'":
        text = v[1:-1] if len(v) >= 2 and v[-1] == v[0] else v[1:]
        data = encode_text(text, encoding)
    else:
        tokens = v.split()
        if len(tokens) == 1 and len(v) > 2:
            if len(v) % 2:
                return f"odd number of hex digits: {v}"
            tokens = [v[i : i + 2] for i in range(0, len(v), 2)]
        data = bytearray()
        for tok in tokens:
            if len(tok) > 2 or any(c not in "0123456789abcdefABCDEF" for c in tok):
                return f"not a hex byte: {tok}"
            data.append(int(tok, 16))
    if not data:
        return "nothing to write"
    if len(data) > 16:
        return f"at most 16 bytes at a time ({len(data)} given)"
    return bytes(data)


def parse_search(value: str, encoding: str) -> tuple[bytes, list[bool]] | None:
    v = value.strip()
    if len(v) >= 1 and v[0] in "\"'":
        text = v[1:-1] if len(v) >= 2 and v[-1] == v[0] else v[1:]
        data = encode_text(text, encoding)
        return (data, [True] * len(data)) if data else None
    out, mask = bytearray(), []
    tokens = v.split()
    if len(tokens) == 1 and len(v) > 2 and len(v) % 2 == 0:
        tokens = [v[i : i + 2] for i in range(0, len(v), 2)]
    for tok in tokens:
        if tok in ("??", "?"):
            out.append(0)
            mask.append(False)
            continue
        try:
            b = int(tok, 16)
        except ValueError:
            data = encode_text(v, encoding)  # not hex: search the text as typed
            return data, [True] * len(data)
        if b > 0xFF:
            return None
        out.append(b)
        mask.append(True)
    return (bytes(out), mask) if out else None


def find(data: bytes, pattern: bytes, mask: list[bool], start: int) -> int | None:
    n, m = len(data), len(pattern)
    if not m or m > n:
        return None
    for base in (range(start, n - m + 1), range(min(start, n - m + 1))):
        for i in base:
            if all(not mask[j] or data[i + j] == pattern[j] for j in range(m)):
                return i
    return None
