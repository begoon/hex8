# hex8

A [Hiew](https://hiew.io)-like console viewer for [Radio-86RK](https://rk86.ru) files,
a terminal companion to the [rk86-js](https://github.com/begoon/rk86-js) `/hex` online viewer.

```sh
uvx hex8 TENNIS.RK
```

`uvx` comes with [uv](https://docs.astral.sh/uv/), which fetches hex8 and its Python on first use.
Install uv once if you don't have it:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh      # macOS, Linux
brew install uv                                      # or with Homebrew
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows
```

Or install hex8 as a regular command: `uv tool install hex8` (upgrade with `uv tool upgrade hex8`),
or `pipx install hex8`.

![Disasm view](https://raw.githubusercontent.com/begoon/hex8/main/docs/disasm.png)

## Views

- **Header**: the RK file layout: optional E6 prefix, start/end addresses, payload,
  footer (zero padding, E6 sync byte, stored vs computed checksum, trailing bytes),
  warnings and the first instructions at the entry point.
- **Text**: the payload as text in the RK encoding (60–7F are Cyrillic) or ASCII.
- **Hex**: address, 8/16/32 bytes per row, characters.
- **Disasm**: Intel 8080, Z80, MOS 6502 and Motorola 6800, with Radio-86RK monitor
  call comments (F803, F809, F818 …), branch target previews and data previews
  for 16-bit operands. Ranges can be turned into `DB` data regions.

![Header view](https://raw.githubusercontent.com/begoon/hex8/main/docs/header.png)

The look is Borland Turbo Vision: CGA colours, a framed editor window, grey menu bar and
status line with red hotkeys, grey dialogs with drop shadows and green shadowed buttons.

![Go to dialog](https://raw.githubusercontent.com/begoon/hex8/main/docs/goto.png)

## File formats

| extension | layout |
|---|---|
| `.rk` `.rkr` | `start end` (big-endian), payload, `[00 [00]] E6 sum_hi sum_lo` |
| `.gam` `.pki` `.rki` | the same with a leading `E6` |
| `.rks` | Specialist: `start end` little-endian, payload, checksum little-endian |
| `.bin`, no extension | raw bytes at 0000 (`mon*` files are loaded at the top of memory) |
| `#!rk86` text | rk86-js hex dump with `!start=` / `!entry=` tags |

Other extensions are treated as RK when the header is plausible, raw otherwise; `--format` overrides.
The checksum is the monitor's F82A algorithm.

## Keys

| key | action |
|---|---|
| Tab | cycle Text → Hex → Disasm |
| Enter | Disasm: go to the 16-bit operand address (`CALL 40E0`, `LXI H, 45EE`); elsewhere like Tab |
| F4 | next view: Header → Text → Hex → Disasm |
| Shift+F4, m | view menu |
| F8, i | header view (again: back) |
| F2, c | CPU: 8080 → Z80 → 6502 → 6800 |
| F3, e | encoding: RK ↔ ASCII |
| F6, r | raw file (header/footer bytes highlighted, file offsets) ↔ payload (load addresses) |
| w | hex bytes per row |
| F5, g | go to address (hex, or `entry`/`start`/`end`) |
| → | follow the jump/call/operand target (Disasm); move by byte (Hex) |
| ←, Backspace | return, step by step through the jump history |
| F7, / | find hex bytes (`CD 18 F8`, `??` = any byte) or `"text"` |
| Shift+F7, n | find next |
| `*` … `*` | mark a data region (Disasm); `u` removes it, Esc cancels |
| a | edit (Hex, Disasm): overwrite up to 16 bytes at the cursor, hex or `"text"` |
| A | undo the last edit, after confirmation |
| F9 | save, after confirmation, with an "Update checksum" box (on in Parsed, off in Raw) |
| F1, ? | help |
| F10, q, Esc | quit (Esc cancels a pending mark first) |

## Editing

`a` in Hex or Disasm opens an edit dialog prefilled with the bytes under the cursor (the byte in Hex,
the whole instruction in Disasm). Up to 16 bytes, typed as hex (`CD 18 F8`, `CD18F8`) or `"text"` in
the current encoding, overwrite the file at the cursor; Disasm decodes again at once. In raw mode the
header and footer can be edited too, and a new start/end takes effect immediately.

The frame shows `[ Saved ]` or `[ Modified ]`. `A` undoes edits one at a time. F9 asks before writing the file.
The dialog shows whether the stored checksum still matches the payload and has an "Update checksum"
check box (`u` toggles it): on by default in the Parsed view, so the tape image stays loadable, and off
in the Raw view, where the bytes are written exactly as edited. Quitting with unsaved changes asks first. `#!rk86` hex text files are read-only.

## Saved state

On exit hex8 remembers, per file, the view, CPU, encoding, raw mode, hex width,
cursor position and data regions in `~/.hex8.json` (`$HEX8_STATE` overrides the path),
and restores them the next time the file is opened. Command line options win over
the saved values; the position and regions are dropped if the file size changed.
`-n/--no-state` neither restores nor saves.

## Command line

```
hex8 FILE [-m header|text|hex|disasm] [-c 8080|z80|6502|6800] [-e rk|ascii]
          [-f auto|rk|rks|bin] [-r] [-a ADDR] [-n] [-d] [-w WIDTH]
```

`-d/--dump` prints the chosen view to stdout instead of starting the TUI:

```sh
uvx hex8 -d -m disasm -c z80 GAME.RKR | less
```

## Development

```sh
just test      # pytest (golden disassembly from rk86-js decode.ts)
just run FILE  # run from the checkout (or: uvx --from . hex8 FILE)
```

The opcode tables in `src/hex8/tables` are copied from rk86-js `src/lib/hexview`.

See [RELEASING.md](RELEASING.md) for releases and [CHANGELOG.md](CHANGELOG.md) for changes.

## License

[MIT](LICENSE) © 2026 Alexander Demin
