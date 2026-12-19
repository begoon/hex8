# Changelog

All notable changes to hex8. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.1] - 2026-12-19

### Added

- Hex view shows data regions (bytes and characters in the data colour), also in raw mode.

### Changed

- README: how to install uv/uvx, and the MIT license.
- README screenshots are current PNGs with absolute URLs, so they also show on PyPI.

## [0.2.0] - 2026-12-19

### Added

- Editing in Hex and Disasm: `a` overwrites up to 16 bytes (hex or `"text"`) at the cursor in a
  dialog with OK / Cancel; Disasm decodes again; raw-mode header edits move the load address.
  `A` undoes edits one by one, F9 saves (both confirmed), the frame shows `Saved` / `Modified`,
  the save dialog has an "Update checksum" check box (on in Parsed, off in Raw), and quitting with unsaved changes asks first.
- Enter in Disasm goes to the 16-bit operand address of the cursor row (jump/call target or data
  address); Backspace walks back through the jump history. Tab cycles the views.
- Disasm shows the direction of jumps and calls with 16-bit targets: `JMP 4123 ↓`, `JNZ 400B ↑`, `↺` to itself.
- Disasm comments for 8-bit immediates: `MVI A, 30  ; 30 (48) 0` (hex, decimal, character in the
  current encoding; ports and 6502 zero-page addresses are left alone).
- Per-file view state (view, CPU, encoding, raw mode, hex width, position, data regions) saved in
  `~/.hex8.json` on exit and restored on open; `-n/--no-state` to skip it.

### Changed

- F9 is Save; the hex width switch is `w` only.
- View, CPU, encoding and Raw/Parsed moved from the top bar to the bottom-right of the window frame:
  `[ disasm ]═[ 8080 ]═[ RK ]═[ Parsed ]` (`Binary` for files without an RK header).
- Data hints in Disasm comments separate the dump from the characters with `|` instead of `-`.
- Only explicit jumps (goto, follow, return) force an instruction to start mid-code; switching
  to Disasm, changing CPU or raw mode, restoring the saved position and find no longer split
  instructions (e.g. `CD 18 F8` shown as `DB CD`, `NOP?`, `RM`), and a new jump clears the old forced start.
- Switching views keeps the cursor row centered; goto from the Header view centers it too.
- F4 cycles through all views (Header → Text → Hex → Disasm); Shift+F4 (or `m`) opens the view menu.
- Borland Turbo Vision look: CGA palette, framed editor window, grey menu bar and status line
  with red hotkeys, grey dialogs with drop shadows, green shadowed buttons (OK / Cancel), a popup
  view menu and a cyan help window.
- Tab cycles the views as documented (it was taken by focus switching).
- `uvx --from .` and `uv run` rebuild when the sources change (uv `cache-keys`).
- Esc quits from the main view (it still cancels a pending data-region mark first).
- Goto (F5), follow, return, find and the restored position put the cursor row in the middle of the screen.

## [0.1.0] - 2026-12-19

### Added

- Hiew-like TUI viewer (`uvx hex8 FILE`) with Header, Text, Hex and Disasm views.
- RK file formats: `.rk`/`.rkr`, `.gam`/`.pki`/`.rki` (E6 prefix), `.rks` (Specialist), `.bin`,
  `#!rk86` hex text; header and footer analysis with the monitor F82A checksum.
- Disassembly for 8080, Z80, 6502 and 6800 ported from rk86-js, with monitor call comments,
  branch and data previews, follow/return navigation and data regions.
- RK and ASCII encodings, raw file mode, goto, hex/text search with `??` wildcards.
- `--dump` to print any view to stdout.

[Unreleased]: https://github.com/begoon/hex8/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/begoon/hex8/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/begoon/hex8/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/begoon/hex8/releases/tag/v0.1.0
