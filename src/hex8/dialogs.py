"""Turbo Vision style dialogs: grey boxes with double frames, drop shadows and green shadowed buttons."""

from __future__ import annotations

from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Container, Horizontal, Vertical
from textual.message import Message
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Input, Label, OptionList, Static
from textual.widgets.option_list import Option

from . import palette as P


class TVButton(Widget, can_focus=True):
    """`  OK  ▄` over ` ▀▀▀▀▀▀`: green face, black half-block shadow, hotkey letter in yellow."""

    DEFAULT_CSS = "TVButton { width: auto; height: 2; background: #AAAAAA; margin: 0 1; }"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("enter,space", "press", show=False)]

    class Pressed(Message):
        def __init__(self, button: TVButton):
            super().__init__()
            self.button = button

    def __init__(
        self, label: str, hotkey: str = "", *, id: str | None = None, default: bool = False, bg: str = P.LIGHT_GRAY
    ):
        super().__init__(id=id)
        self.bg = bg
        self.label = label
        self.hotkey = hotkey.lower()
        self.default = default
        self.down = False

    def get_content_width(self, container, viewport) -> int:
        return len(self.label) + 5

    def get_content_height(self, container, viewport, width) -> int:
        return 2

    def render(self) -> Text:
        face = f" {self.label} ".center(len(self.label) + 4)
        text_style = P.WHITE if self.has_focus else (P.LIGHT_GREEN if self.default else P.BLACK)
        face_style = f"bold {text_style} on {P.GREEN}"
        t = Text(no_wrap=True)
        if self.down:  # pressed: the face moves into the shadow
            t.append(" ", f"on {self.bg}")
            self._face(t, face, face_style)
            t.append("\n" + " " * (len(face) + 1), f"on {self.bg}")
            return t
        self._face(t, face, face_style)
        t.append("▄", f"{P.BLACK} on {self.bg}")
        t.append("\n ", f"on {self.bg}")
        t.append("▀" * len(face), f"{P.BLACK} on {self.bg}")
        return t

    def _face(self, t: Text, face: str, style: str) -> None:
        index = face.lower().find(self.hotkey) if self.hotkey else -1
        for i, ch in enumerate(face):
            t.append(ch, f"bold {P.YELLOW} on {P.GREEN}" if i == index else style)

    def on_focus(self) -> None:
        self.refresh()

    def on_blur(self) -> None:
        self.refresh()

    def on_mouse_down(self) -> None:
        self.down = True
        self.refresh()

    def on_mouse_up(self) -> None:
        if self.down:
            self.down = False
            self.refresh()
            self.post_message(self.Pressed(self))

    def on_leave(self) -> None:
        if self.down:
            self.down = False
            self.refresh()

    def action_press(self) -> None:
        self.post_message(self.Pressed(self))


class Dialog(ModalScreen):
    """A box of a fixed size with a black drop shadow two columns right and one row down."""

    DEFAULT_CSS = """
    Dialog { align: center middle; background: #000000 0%; }
    Dialog #frame { layers: shadow box; width: auto; height: auto; background: transparent; }
    Dialog #shadow { layer: shadow; offset: 2 1; background: #000000 75%; }
    Dialog #box {
        layer: box; background: #AAAAAA; color: #000000; padding: 1 2 0 2;
        border: double #FFFFFF; border-title-align: center; border-title-color: #FFFFFF; border-title-style: bold;
        border-subtitle-color: #000000;
    }
    Dialog .buttons { height: 2; width: 100%; align-horizontal: center; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", show=False)]
    box_title = ""
    box_size = (40, 8)

    def compose(self) -> ComposeResult:
        width, height = self.box_size
        with Container(id="frame"):
            shadow = Static(id="shadow")
            shadow.styles.width, shadow.styles.height = width, height
            yield shadow
            with Vertical(id="box") as box:
                box.styles.width, box.styles.height = width, height
                box.border_title = f" {self.box_title} "
                yield from self.body()
        # The frame is as large as the box plus its shadow.

    def on_mount(self) -> None:
        width, height = self.box_size
        frame = self.query_one("#frame")
        frame.styles.width, frame.styles.height = width + 2, height + 1

    def body(self) -> ComposeResult:
        yield from ()

    def action_cancel(self) -> None:
        self.dismiss(None)


class Prompt(Dialog):
    """One input line with OK / Cancel, like Turbo Vision's inputBox."""

    DEFAULT_CSS = """
    Prompt .row { height: 1; }
    Prompt .row Label { width: auto; padding-right: 1; }
    Prompt Input, Prompt Input:focus { border: none; height: 1; width: 1fr; padding: 0 1; background: #0000AA; color: #FFFFFF; }
    Prompt Input > .input--cursor { background: #FFFFFF; color: #0000AA; }
    Prompt Input > .input--selection { background: #00AAAA; color: #FFFFFF; }
    Prompt .hint { color: #555555; height: 1; }
    """

    def __init__(self, title: str, label: str, value: str = "", hint: str = ""):
        super().__init__()
        self.box_title, self.label, self.value, self.hint = title, label, value, hint
        self.box_size = (60, 9)

    def body(self) -> ComposeResult:
        with Horizontal(classes="row"):
            yield Label(Text.assemble((self.label[0], P.YELLOW), self.label[1:]))
            yield Input(value=self.value, select_on_focus=True)
        yield Label(self.hint, classes="hint")
        with Horizontal(classes="buttons"):
            yield TVButton("OK", "o", id="ok", default=True)
            yield TVButton("Cancel", "c", id="cancel")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    def on_tvbutton_pressed(self, event: TVButton.Pressed) -> None:
        self.dismiss(self.query_one(Input).value if event.button.id == "ok" else None)


class ModeMenu(Dialog):
    """Popup menu: single black frame on grey, selected item on green."""

    DEFAULT_CSS = """
    ModeMenu #box { padding: 0; border: solid #000000; border-title-color: #000000; }
    ModeMenu OptionList, ModeMenu OptionList:focus {
        height: auto; padding: 0; border: none; background: #AAAAAA; color: #000000; scrollbar-size: 0 0;
    }
    ModeMenu OptionList > .option-list--option-highlighted { background: #00AA00; color: #000000; text-style: none; }
    ModeMenu OptionList:focus > .option-list--option-highlighted { background: #00AA00; color: #000000; }
    ModeMenu OptionList > .option-list--option-hover { background: #AAAAAA; }
    """

    def __init__(self, modes: tuple[str, ...], current: str):
        super().__init__()
        self.modes, self.current = modes, current
        self.box_title = "View"
        self.box_size = (24, len(modes) + 2)

    def body(self) -> ComposeResult:
        options = []
        for i, mode in enumerate(self.modes):
            prompt = Text.assemble(" ", (str(i + 1), P.RED), f"  {mode}")
            options.append(Option(prompt, id=mode))
        menu = OptionList(*options)
        menu.highlighted = self.modes.index(self.current)
        yield menu

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def on_key(self, event) -> None:
        if event.character and event.character.isdigit() and 1 <= int(event.character) <= len(self.modes):
            self.dismiss(self.modes[int(event.character) - 1])


class Help(Dialog):
    DEFAULT_CSS = """
    Help #box { background: #00AAAA; padding: 0 2; }
    Help .buttons { background: #00AAAA; margin-top: 0; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape,f1,q", "cancel", show=False)]

    def __init__(self, text: str):
        super().__init__()
        self.text = text
        self.box_title = "Help"
        self.box_size = (88, min(text.count("\n") + 6, 60))

    def body(self) -> ComposeResult:
        yield Static(self.text)
        with Horizontal(classes="buttons"):
            yield TVButton("OK", "o", id="ok", default=True, bg=P.CYAN)

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one(TVButton).focus()

    def on_tvbutton_pressed(self, event: TVButton.Pressed) -> None:
        self.dismiss(None)


class Confirm(Dialog):
    """Yes / No message box. Y and N work as hotkeys, Esc means No."""

    DEFAULT_CSS = """
    Confirm .message { height: auto; width: 100%; content-align: center middle; text-align: center; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape,n", "answer(False)", show=False),
        Binding("y", "answer(True)", show=False),
    ]

    def __init__(self, title: str, message: str, default_yes: bool = True):
        super().__init__()
        self.box_title, self.message, self.default_yes = title, message, default_yes
        width = max(44, max(len(line) for line in message.splitlines()) + 8)
        self.box_size = (width, message.count("\n") + 7)

    def body(self) -> ComposeResult:
        yield Static(self.message, classes="message")
        with Horizontal(classes="buttons"):
            yield TVButton("Yes", "y", id="yes", default=self.default_yes)
            yield TVButton("No", "n", id="no", default=not self.default_yes)

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#yes" if self.default_yes else "#no", TVButton).focus()

    def on_tvbutton_pressed(self, event: TVButton.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)

    def action_cancel(self) -> None:
        self.dismiss(False)


class TVCheckBox(Widget, can_focus=True):
    """` [X] Update checksum`: Space/Enter or a click toggles, the hotkey letter is yellow."""

    DEFAULT_CSS = "TVCheckBox { width: auto; height: 1; background: #AAAAAA; }"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("space,enter", "toggle", show=False)]

    def __init__(self, label: str, hotkey: str, value: bool, *, id: str | None = None):
        super().__init__(id=id)
        self.label, self.hotkey, self.value = label, hotkey.lower(), value

    def get_content_width(self, container, viewport) -> int:
        return len(self.label) + 5

    def get_content_height(self, container, viewport, width) -> int:
        return 1

    def render(self) -> Text:
        style = f"bold {P.WHITE}" if self.has_focus else P.BLACK
        t = Text(no_wrap=True)
        t.append(" [X] " if self.value else " [ ] ", style)
        index = self.label.lower().find(self.hotkey)
        for i, ch in enumerate(self.label):
            t.append(ch, f"bold {P.YELLOW}" if i == index else style)
        return t

    def on_focus(self) -> None:
        self.refresh()

    def on_blur(self) -> None:
        self.refresh()

    def on_click(self) -> None:
        self.action_toggle()

    def action_toggle(self) -> None:
        self.value = not self.value
        self.refresh()


class SaveDialog(Dialog):
    """Save confirmation with an "Update checksum" check box. Dismisses with None or the box state."""

    DEFAULT_CSS = """
    SaveDialog .message { height: auto; width: 100%; text-align: center; }
    SaveDialog .checks { height: 1; width: 100%; align-horizontal: center; margin-top: 1; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape,n", "cancel", show=False),
        Binding("y", "save", show=False),
        Binding("u", "toggle", show=False),
    ]

    def __init__(self, message: str, checksum: bool | None):
        """checksum: initial state of the box, or None when the file has no stored checksum."""
        super().__init__()
        self.box_title, self.message, self.checksum = "Save", message, checksum
        width = max(48, max(len(line) for line in message.splitlines()) + 8)
        self.box_size = (width, message.count("\n") + 7 + (2 if checksum is not None else 0))

    def body(self) -> ComposeResult:
        yield Static(self.message, classes="message")
        if self.checksum is not None:
            with Horizontal(classes="checks"):
                yield TVCheckBox("Update checksum", "u", self.checksum, id="checksum")
        with Horizontal(classes="buttons"):
            yield TVButton("Yes", "y", id="yes", default=True)
            yield TVButton("No", "n", id="no")

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#yes", TVButton).focus()

    def update_checksum(self) -> bool:
        boxes = self.query(TVCheckBox)
        return bool(boxes) and boxes.first().value

    def on_tvbutton_pressed(self, event: TVButton.Pressed) -> None:
        if event.button.id == "yes":
            self.action_save()
        else:
            self.dismiss(None)

    def action_save(self) -> None:
        self.dismiss(self.update_checksum())

    def action_toggle(self) -> None:
        boxes = self.query(TVCheckBox)
        if boxes:
            boxes.first().action_toggle()
