"""Borland / Turbo Vision look on the 16-colour CGA palette."""

BLACK = "#000000"
BLUE = "#0000AA"
GREEN = "#00AA00"
CYAN = "#00AAAA"
RED = "#AA0000"
MAGENTA = "#AA00AA"
BROWN = "#AA5500"
LIGHT_GRAY = "#AAAAAA"
DARK_GRAY = "#555555"
LIGHT_BLUE = "#5555FF"
LIGHT_GREEN = "#55FF55"
LIGHT_CYAN = "#55FFFF"
LIGHT_RED = "#FF5555"
LIGHT_MAGENTA = "#FF55FF"
YELLOW = "#FFFF55"
WHITE = "#FFFFFF"

# Editor window: yellow text on blue, like the Turbo Pascal / Turbo C IDE.
ADDR = LIGHT_CYAN
BYTES = YELLOW
CHARS = WHITE
TEXT = YELLOW
OPCODE = LIGHT_GRAY  # instruction bytes in Disasm
DIM = LIGHT_BLUE  # non-printable characters
MNEMONIC = f"bold {WHITE}"
OPERAND = YELLOW
TARGET = f"bold {LIGHT_GREEN}"
ARROW = f"bold {WHITE}"  # jump direction ↑ ↓
UNDOC = f"bold {LIGHT_RED}"
SYSTEM = LIGHT_GREEN
COMMENT = LIGHT_GRAY
DATA = LIGHT_MAGENTA
HEADER = f"bold {WHITE} on {RED}"  # RK header bytes in raw mode
FOOTER = f"bold {WHITE} on {MAGENTA}"  # RK footer bytes in raw mode
CURSOR = f"bold {WHITE} on {CYAN}"
MARK = f"on {GREEN}"
LABEL = LIGHT_CYAN
VALUE = YELLOW
TITLE = f"bold {WHITE}"
NOTE = LIGHT_GRAY
OK = f"bold {LIGHT_GREEN}"
BAD = f"bold {LIGHT_RED}"

# Menu bar and status line: black on light grey, hotkeys red.
BAR = f"{BLACK} on {LIGHT_GRAY}"
HOTKEY = f"{RED} on {LIGHT_GRAY}"
BAR_OK = f"bold {GREEN} on {LIGHT_GRAY}"
BAR_BAD = f"bold {RED} on {LIGHT_GRAY}"
ERROR = f"bold {WHITE} on {RED}"
