# RG35XX host controls and soft keyboard

This checkout contains both the host-keyboard RG35XX input simulator and a raw
SDL2 physical-device backend. The feature is off by default. The physical
backend requires the verified numerical mapping for the particular handheld;
no device button numbers are compiled into the emulator.

## Enable it

Build SDL2TRS normally, then prefix the normal launch command with
`SDLTRS_RG35XX_INPUT=keyboard`. For example, for a Model I ROM:

```sh
SDLTRS_RG35XX_INPUT=keyboard ./sdl2trs -m1 -romfile1 /path/to/level2.rom
```

`SDLTRS_RG35XX_INPUT=off` and an unset variable preserve the original input
path. `SDLTRS_RG35XX_INPUT=sdl` selects the physical backend described below.
Any other nonempty value prints an error and leaves RG35XX input disabled. Do
not set `SDL_VIDEODRIVER=mali` on a development host.

## Saving emulator settings

With RG35XX input enabled (`sdl` or `keyboard`), settings are saved automatically
when returning from the emulator menu to the game and on a normal emulator exit.
For example, changing **Display Settings → Emulator Foreground Color** and
closing the menu preserves the color for the next launch. There is no separate
save step. A save failure is reported in a dialog when closing the menu.

The active configuration file is used: by default `$HOME/.sdltrs.t8c`, or
`./sdltrs.t8c` when `HOME` is unset. Passing a `.t8c` filename on the command line
selects a different profile. The configuration/state-files menu shows its path.
The profile directory must be writable and persistent on the handheld.
Command-line options still override saved values at startup. Custom game key
mappings received on port 41 belong to the current game and are not saved in
this profile. With RG35XX input disabled, use **Write Configuration (Alt-W)**
to save settings manually.

## Physical SDL2 controls

The physical backend consumes the `SDL_JOY*` events already delivered to
`trs_get_event()`; it does not poll SDL or open a competing event loop. Supply
the numerical mapping that was observed on the device:

```sh
SDLTRS_RG35XX_INPUT=sdl \
SDLTRS_RG35XX_DEVICE=0 \
SDLTRS_RG35XX_MAP="$RG35XX_MAP" \
./sdl2trs -m1 -romfile1 /path/to/level2.rom
```

`RG35XX_MAP` above must contain a comma-separated `logical=source` list. Source
numbers are decimal SDL raw-joystick indices:

| Logical names | Source syntax |
| --- | --- |
| `a,b,x,y,start,select,menu,l1,r1,l2,r2,ls,rs` | `bN` for SDL button N |
| `up,down,left,right` | `bN`, or `hNu`, `hNd`, `hNl`, `hNr` for hat N |
| `lx,ly,rx,ry` | `aN` for SDL axis N; `-aN` reverses it |

For example, the shape of a complete mapping is
`a=bA_INDEX,b=bB_INDEX,...,up=hHAT_INDEXu,...,lx=aLX_INDEX,ly=aLY_INDEX`.
The capitalized portions are placeholders for the values measured on the
handheld, not literal values. At minimum, define A, B, and either all four
D-pad directions or both left-stick axes. Duplicate physical sources and
malformed or incomplete required mappings are rejected with a diagnostic. On
connection, every mapped index is also checked against the button, hat, and
axis counts reported by that SDL joystick.

`SDLTRS_RG35XX_DEVICE` defaults to raw joystick index 0. Optionally set
`SDLTRS_RG35XX_GUID` to the exact 32-hex-digit GUID printed by the connection
diagnostic; when present, the GUID takes precedence over the index. After the
first successful index-based connection, the backend
remembers that GUID for reconnects. Events are filtered using the SDL joystick
instance ID; removal releases held controls, and reconnect suppresses controls
already held until they return to neutral.

Physical SELECT, Menu, and controls with default TRS-80 key bindings are reserved
while the overlay is hidden. Menu opens the same main menu as F7; include
`menu=bN` in the device mapping to enable it. Other physical events continue
into SDLTRS's existing joystick handling. While the overlay is visible, mapped
controls are consumed by it, including matching releases after it closes.
Opening the keyboard releases default guest keys; controls already held must
return to neutral before acting in the keyboard or after it closes. Unreserved
controls already passed to the legacy handler retain their matching releases.
The backend handles raw joystick events only and does not also interpret SDL
controller events.

## Simulator controls

These are SDL scancode bindings, so they follow physical key positions rather
than translated text:

| Logical control | Host key |
| --- | --- |
| A | F6 |
| B | Space |
| X | Tab |
| Y | Backspace |
| D-pad | Arrow keys |
| Left stick | W/A/S/D (up/left/down/right) |
| Right stick | I/J/K/L (up/left/down/right) |
| L1 / R1 | Q / E |
| L2 / R2 | 1 / 3 |
| Left / right stick click | C / V |
| Start / Select | Return / Escape |
| Menu | F5 |

Simulator keys are reserved while this mode is enabled. While the overlay is
hidden, tap logical SELECT (Escape) to open or close the keyboard. A (F6)
sends ENTER, B (Space) sends BREAK, and Menu (F5) opens the F7 menu. START
(Return) soft resets the emulation, like F10.
The default guest bindings below apply in both simulator and physical mode.

While the overlay is open:

| Control | Action |
| --- | --- |
| A down/up | Press/release TRS-80 ENTER |
| D-pad or left stick | Move between keycaps |
| B down/up | Press/release the selected TRS-80 key |
| X | Toggle one-shot Shift |
| Y down/up | Press/release the TRS-80 left-arrow editing key |
| Start | Soft reset the emulation (F10) |
| Select | Tap to close without typing |

Navigation moves immediately, repeats after 300 ms, then repeats every 90 ms.
Shift applies to the next nonmodifier activation and clears when that key is
released. Selection persists across an ordinary close and reopen. Controls
already held when the keyboard opens must be released before they act.

## Centering on the StockOS display

SDLTRS keeps the stock `mali` driver's window at the physical display size.
With aspect ratio enabled (the default), SDL fits and centers the emulator
image in that surface, with balanced letterboxing when needed. Menus and the
soft keyboard share the same centered rendering. Guest video-mode changes and
window-size shortcuts do not shrink the physical surface's SDL dimensions.
Other SDL video drivers retain their usual window sizing and positioning.

The RG35XXPRO's SDL 2.0.12 Mali driver was inspected on-device: its native
window is display-sized, but moving and resizing callbacks are no-ops.
SDLTRS previously resized SDL's window metadata anyway, reducing the renderer
viewport while the native surface remained full-sized and anchoring output at
the bottom left. Avoiding those resize/fullscreen calls keeps SDL's viewport
aligned with the native surface.

The host build/tests and on-device software-renderer geometry check passed.
A direct Mali graphics probe could not initialize EGL from the SSH session;
visual confirmation on the physical display remains pending.

## StockOS power button and deep sleep (RG35XXPRO)

Press and release Power to suspend the console to RAM while SDLTRS is running.
Press Power again to wake it and continue emulation. This also works in menus,
text fields, clipboard paste, and the joystick-binding dialog.

On the inspected RG35XXPRO, the stock menu handles power itself, and systemd's
`HandlePowerKey=ignore` leaves standalone apps responsible for it. SDLTRS reads
`KEY_POWER` from the `axp2202-pek` input device (`/dev/input/event0` on this
console), without grabbing input. It uses the same `mem` write to
`/sys/power/state` as `/mnt/vendor/ctrl/pwr_new.sh`. This requests deep sleep;
it does not invoke the modified firmware's configurable shutdown action.

Before sleeping, SDLTRS releases guest controls, pauses playing audio, and
flushes file buffers and filesystem writes. After waking, it restores audio,
requests a redraw, and discards stale input. Sleep requires a complete fresh
press and release, ignores autorepeat, and includes a 300 ms wake debounce to
avoid immediately sleeping again. SDL power/sleep keys are a fallback when
no readable power input device is found.

Handling is enabled only on Linux with the StockOS board marker and writable
sleep control advertising `mem`. It works independently of
`SDLTRS_RG35XX_INPUT`. Set `SDLTRS_RG35XX_POWER=off` when a separate firmware
daemon already handles Power. Desktop hosts retain their own power handling.

Validation on 2026-11-10: the emulator and both regression suites built and
passed on the host and console. A native probe detected the real power input
and checked simulated evdev press/repeat/release events, duplicate SDL reports,
the `mem` request, and wake-input cleanup. The probe intercepted the final
kernel write. The user then confirmed that pressing Power turns the display
off and pressing it again resumes emulation where it left off. Sleep power
consumption was not measured.

## StockOS system volume (RG35XXPRO)

The hardware volume buttons adjust the shared StockOS volume, including while
SDLTRS menus, text entry, clipboard paste, and joystick-binding dialogs are
active. This works independently of `SDLTRS_RG35XX_INPUT`.

On the verified RG35XXPRO firmware (version `20260522`), StockOS keeps its
logical volume (0 through 10) in
`/sys/class/power_supply/axp2202-battery/openbor_volume`. SDLTRS reads that value
at launch and applies the same ALSA mapping as the device's native
`/mnt/mod/ctrl/volumeCtrl.dge` helper:

| StockOS level | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALSA lineout value | 0 | 5 | 10 | 16 | 19 | 21 | 23 | 25 | 27 | 29 | 31 |

Each press changes the logical volume by one and updates both the shared value
and card 0's `lineout volume` mixer. Holding a button repeats after 350 ms and
then every 100 ms. Both values remain in place on exit so other StockOS
applications can inherit the new volume. Every adjustment rereads the shared
value to respect changes made outside SDLTRS. If saving the shared value fails,
the mixer change is rolled back and an error is reported. No emulator-private
volume setting or guessed binary configuration file is used.

On Linux, detection checks `/mnt/vendor/oem/board.ini` and validates that the
mixer is a readable/writable integer control. SDLTRS observes standard volume
keys on an evdev device advertising both buttons, without grabbing it or
consuming gamepad events from SDL. On the verified device this is
`/dev/input/event1` (`ANBERNIC-keys`). SDL volume keys are the fallback when no
readable evdev volume device is found. Duplicate SDL reports are consumed
without changing the volume twice. No extra mixer library or external command
is required. StockOS variants without the shared sysfs value use mixer-only
adjustments within the range reported by their driver.

The process needs read access to the volume input device, read/write access to
`/dev/snd/controlC0`, and read/write access to the shared sysfs value when
present. Detection and write failures are reported on stderr.
`SDLTRS_RG35XX_VOLUME=off` disables this handling if a separate firmware daemon
already handles the buttons. Other firmware and desktop hosts do not enable
it automatically. This integration concerns the running system's shared
volume; persistence across a reboot has not been tested.

On-device validation on 2026-10-23 used a temporary native build and injected
standard evdev volume-button events. The probe read StockOS level 4 at launch
and set ALSA to 19, Volume Down changed both values to 3/16, and Volume Up
changed them to 4/19. Both values remained after the process exited; a second
process inherited 4/19. Original device settings were restored after testing.
The complete emulator and regression suite also built and passed natively
against SDL 2.0.12. A headless Model III emulator run with the existing ROM
verified volume changes during execution and after injected Menu/keyboard
button events, and retained the changed volume on process termination.
Original settings and the test-created default configuration were restored or
removed afterward. The installed emulator was not replaced; the tested native
build is staged at `/tmp/sdltrs-volume-build/src/sdl2trs` on the device. Host
tests also cover repeat timing, duplicate presses, limits, external changes,
and exit behavior.

## Default TRS-80 controls

While the soft keyboard is closed and no menu/dialog is active:

| RG35XX control | TRS-80 key |
| --- | --- |
| D-pad / left joystick | Corresponding arrow keys (including diagonals) |
| Right joystick click | Space |
| L1, L2, R1, R2 | No default TRS-80 key |
| A | ENTER |
| B | BREAK |
| X | CLEAR |
| Select | Tap to open/close the soft keyboard |
| Start | Soft reset the emulation (F10) |

Keys stay down while their controls are held and release on button-up or stick
neutral. Shared keys remain down until every contributing control releases,
including a host keyboard key held at the same time. The left joystick uses
hysteresis to avoid chatter near center. Opening the keyboard/menu, losing
focus, disconnecting, or shutting down releases owned guest keys. Menu and
text-entry controls take precedence over these defaults. The right joystick's
axes keep their existing behavior; its click is the Space binding.

## Runtime custom game mappings (port 41)

With `SDLTRS_RG35XX_INPUT=sdl` (and the physical device map configured as
above), or with the `keyboard` simulator, a guest program can augment the
default gameplay bindings. Send the ASCII mapping one byte per Z80 `OUT`
to decimal port **41** (`29h`), then send zero. For example,
`L1:1,L2:2,Y:D` followed by `00` maps L1 to physical 1, L2 to physical 2,
and Y to physical D. A still sends ENTER, B still sends BREAK, X still sends
CLEAR, SELECT toggles the soft keyboard, and the D-pad/left stick still send arrow keys.
START soft resets the emulation and restores the default key mappings.
A matching custom START binding overrides reset
while the soft keyboard is hidden. A custom assignment overrides the same control's default:
`A:SPACE` sends SPACE instead of ENTER. Shoulder buttons L1, L2, R1, and R2
send TRS-80 keys only when assigned by a custom map.
Their emulator-menu and dialog actions remain available. Commas separate bindings,
colons separate controls from keys, and `+` joins simultaneous controls or keys, e.g.
`B:SPACE,D_L:LEFT,SELECT+START:SHIFT+BREAK`. There is no version prefix.
The port is claimed only while an RG35XX input backend is enabled.

The receiver buffers up to 4095 bytes and commits only on zero. Invalid or
oversized frames report a diagnostic and retain the previous mapping; an
oversized frame is discarded through its terminating zero. Sending only zero
clears the mapping and restores the defaults. Replacing or clearing a mapping
releases its keys and gates currently held controls until they are released.

All documented physical button, D-pad, and left/right stick direction tokens
are supported. Stick directions use the same 0.55 engage / 0.35 release
hysteresis as the default controls. Outputs identify physical TRS-80 matrix
keys, so `A` does not synthesize SHIFT, `SHIFT+BREAK` holds both keys, and
`LEFT+RIGHT` holds both arrows. Multi-key actions have no fixed key-count cap:
any combination of the 49 supported physical keys can share one binding, within
the 4095-byte mapping limit. For example, Missile Defense's `R2:LEFT+RIGHT`
asserts both arrows together while R2 is held; `R2:A+Z+0+9+LEFT+RIGHT+SHIFT+SPACE`
mixes letters, digits, and control keys. The full chord is applied as one matrix
state. Active outputs are combined with the host keyboard matrix; releasing one source cannot release a key held by another.
Matching larger control chords replace their strict subsets, while independent
bindings remain active. A matching custom chord also suppresses the defaults
of its constituent controls. For example, `SELECT+A:SHIFT+BREAK` sends
SHIFT+BREAK while both controls are held, suppressing ENTER and the keyboard
toggle. SELECT toggles on release; using it in a custom binding consumes that
tap, so no keyboard appears afterward. When a chord stops matching, key
bindings for still-held constituents resume their defaults.

The hard-disk builder in this repository reads only the manually edited
`rg35xx/action-map.csv`. Empty and lowercase `x` cells are ignored;
other cells assign a console control to the physical key/chord named by the
column header. Uppercase `X` is the X button. The builder never rewrites the
CSV. Rows without assignments transmit only zero and restore the defaults.
Duplicate console chords are rejected; use one key-chord column to hold
multiple TRS-80 keys with a control. Compact strings contain only physical key
bindings and reject semantic operations and alternatives.

The receiver accepts only the compact format. Old `RG1;...` strings, alternative
actions, prompt bindings, and keyboard-overlay sequences are rejected without
replacing the active mapping. Custom mappings do not perform prompt detection
or game-phase selection.

Controls without a matching custom binding retain their default actions,
including SELECT's keyboard toggle. A custom SELECT binding or a matching
chord containing SELECT overrides that toggle. Recognized controls are consumed
before the legacy joystick handling while a custom map is active. Menu keeps its reserved F7
behavior and menu navigation takes precedence over mappings. Focus loss,
disconnect, state-load cleanup, and exit release mapped keys. An emulator reset
also clears the custom mapping and any unfinished mapping frame, restoring
default controls. The launcher can install a new mapping when a game is selected.
The active mapping survives other lifecycle cleanup until replaced or cleared;
mappings are session state and are not included in saved emulator states.

## Emulator menu controls

Menu opens the original F7 main menu, including from the soft keyboard.
Inside menus, file selectors, and dialogs:

| Control | Action |
| --- | --- |
| D-pad or left stick | Navigate / change values |
| A or Start | Select / confirm (Enter) |
| B, Select, or Menu | Back / cancel (Escape) |
| X | Tab |
| Y | Backspace |
| L1 / R1 | Page up / page down |

Held directions repeat after 300 ms, then every 90 ms. Buttons do not repeat.
The keyboard simulator uses the same logical controls and reserves their text
characters in dialogs. Other host keyboard and mouse input remains available.
The physical backend uses the configured device mapping in menus and filters
out other joystick instances. Unmapped joystick input retains the original
menu handling. With RG35XX input disabled, the original F7 controls remain.

## Text entry in F7 dialogs

With RG35XX input enabled, every text-entry dialog opens the soft keyboard
automatically. The field appears above the keyboard. D-pad/left stick moves the
key selection; B types once per press; X toggles one-shot Shift; Y erases the
previous character. Start accepts the field; Select or Menu cancels it. A
hides/reopens the keyboard. L1/R1 moves the text cursor; L2 clears the field.
R2 opens the directory browser in filename dialogs; the keyboard returns when
the browser closes. In text fields, the keyboard's CLEAR key also clears the
field, ENTER accepts, and BREAK cancels. Shifted punctuation follows the
printed key labels. These inputs edit the dialog and do not type into the
emulated TRS-80.

All F7 text-entry options are covered through the shared `gui_input` dialog:

| F7 submenu | Options requiring typed input |
| --- | --- |
| Floppy Disk Management | Create Blank Floppy Disk > Create Disk Image filename; Save Disk Set filename |
| Hard Disk Management | Cylinder Count; Head Count; Sector Count; Create Hard Disk Image filename; Save Disk Set filename |
| Cassette/Tape Management | Position of Tape (bytes); Default Sample Rate; Create Blank Cassette Image filename |
| Stringy Wafer Management | Create Blank Floppy Wafer filename; Save Disk Set filename |
| Emulator Settings | Model and Memory Size (Model I/III memory in KB); CPU Clock Speed (MHz) |
| Display Settings | Emulator Background Color; Emulator Foreground Color; GUI Background Color; GUI Foreground Color (all hexadecimal RGB); Border Width; scanline brightness (when enabled, without `OLD_SCANLINES`) |
| Miscellaneous/Printer | Fake year; Keystretch Value; Serial Port Name; Serial Switches (hex); Turbo Speed |
| Configuration/State Files | Save Emulator State filename; Write Configuration filename |

Default Directories and ROM File Selection use file/directory browsers rather
than typed fields. Load/attach operations also use browsers. Save Screenshot,
accessed separately from F7, uses the same text dialog and gets the keyboard too.

To check on the handheld, open Display Settings > Emulator Foreground Color,
press L2 to clear the value, type `12ABEF` using B and X for the letters, then
press Start. Reopen the field to verify the value. Repeat with a decimal field
and a filename, including the R2 directory browser and Select cancellation.

## Architecture and integration

- `src/rg35xx/RG35XXControls.*` defines the physical control/event vocabulary.
- `KeyboardRG35XXControls.*` translates the centralized host scancode map and
  never polls SDL itself.
- `SDLRG35XXControls.*` owns the selected raw SDL joystick, validates the
  explicit mapping, translates buttons/axes/hats, filters instance IDs, and
  handles disconnect/reconnect.
- `RG35XXInputRouter.*` owns mode routing, gating, navigation, repeat timing,
  Shift state, and lifecycle cleanup.
- `TrsKeyboardAdapter.*` validates symbols and reference-counts guest keys by
  input owner so a soft-key release cannot prematurely release the same host
  keyboard key.
- `SoftKeyboard.*` uses the existing 4x13 TRS-80 key definitions and computes
  nearest-center navigation for variable-width keycaps.
- `SoftKeyboardRenderer.*` composites a translucent panel after the guest
  texture and restores the SDL draw color/blend state.
- `rg35xx_bridge.*` is the exception-safe C ABI boundary used by the C frontend.
- `trs_sdl_keymap.*` is the shared source of truth for the old modal keyboard
  and the overlay.

`trs_get_event()` remains the sole nonmodal SDL queue owner. Reserved input is
routed before legacy keyboard/joystick handling and logical transitions are
drained after each raw event. `trs_screen_update()` draws the overlay after the
guest texture and before `SDL_RenderPresent()`. Overlay dirty state can request
a presentation without reapplying in-place scanline processing to a static
guest frame.

Modal GUI entry, clipboard paste, reset, state load, focus loss, and shutdown
release owned keys and reset latches/repeat state. Modal code retains its own
event loop and routes mapped controls to menu actions while guest typing is
suspended.

## Build and test

A C++11 compiler is now required in addition to the existing C compiler. C
files remain C, C++ files are built separately, and the final executable is
linked with the C++ driver/runtime.

For the RG35XXPRO on-device build flow (SSH into device, clone, configure, and
compile), see
[`docs/rg35xx-buildchain.md`](./rg35xx-buildchain.md).

Direct Make route (also the console-oriented route):

```sh
make -C src -B sdl2
make -C src test-rg35xx
```

Autotools route:

```sh
autoreconf -fi
./configure
make -B -j2
make check
```

CMake remains supported in `CMakeLists.txt`, including the `rg35xx_tests`
CTest target, but it was not run on the audited host because CMake was absent.

For an AddressSanitizer/UndefinedBehaviorSanitizer logic run on Clang, the
project test was compiled with `-fsanitize=address,undefined` and
`-DRG35XX_TEST_NO_RENDERER -DRG35XX_TEST_NO_BRIDGE` plus
`-DRG35XX_TEST_TRANSLATOR_ONLY`; SDL rendering, the C bridge, and SDL-dependent
device ownership code remain compiled in the normal test target, while live
device ownership requires the handheld. The exact sanitizer commands were:

```sh
mkdir -p /tmp/sdltrs-rg35xx-sanitize
cc -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
  $(sdl2-config --cflags) -c src/trs_sdl_keymap.c \
  -o /tmp/sdltrs-rg35xx-sanitize/trs_sdl_keymap.o
c++ -std=c++11 -DSDL_MAIN_HANDLED -DRG35XX_TEST_NO_RENDERER \
  -DRG35XX_TEST_NO_BRIDGE -DRG35XX_TEST_TRANSLATOR_ONLY \
  -g -O1 -Wall -Wextra \
  -fsanitize=address,undefined -fno-omit-frame-pointer \
  $(sdl2-config --cflags) tests/rg35xx_tests.cpp \
  src/rg35xx/RG35XXControls.cpp \
  src/rg35xx/KeyboardRG35XXControls.cpp \
  src/rg35xx/RG35XXInputRouter.cpp src/rg35xx/SoftKeyboard.cpp \
  src/rg35xx/SDLRG35XXControls.cpp \
  src/rg35xx/TrsKeyboardAdapter.cpp \
  /tmp/sdltrs-rg35xx-sanitize/trs_sdl_keymap.o \
  -o /tmp/sdltrs-rg35xx-sanitize/rg35xx_logic_tests
ASAN_OPTIONS=detect_leaks=0 \
  /tmp/sdltrs-rg35xx-sanitize/rg35xx_logic_tests
```

Leak detection was disabled because this macOS sanitizer runtime reports it as
unsupported.

## Validation record (2026-10-22)

Original audited revision: branch `sdl2`, commit
`446e9bc867f7bf366ceffbd00a74419beafc3dc2`. The physical-backend work was
performed on branch `rg355xx`, based on host-overlay commit `8393192c`.

Host tools: Apple Clang 21.0.0 C/C++, GNU Make 3.81, Autoconf 2.73,
Automake 1.19, SDL 2.32.74. CMake was not installed.

Initial repository state had no tracked edits. The supplied task/handoff files,
Autotools output, build products, `var/`, and dependency directories were
untracked and were preserved.

Results:

- Baseline `make -C src -B sdl2`: passed.
- Baseline configured `make -B -j2`: passed.
- Updated `make -C src -B sdl2`: passed.
- Updated `make -C src test-rg35xx`: passed.
- Updated `autoreconf -fi && ./configure && make -B -j2 && make check`:
  passed; 1 test program, 1 pass.
- Address/undefined sanitizer logic suite, including the physical SDL mapping
  and event translator: passed with no findings.
- SDL software-renderer test at 640x480 and 1024x768/logical 800x600: passed,
  including alpha composition, an unchanged source surface, clean redraw after
  close, safe bounds, and draw color/blend restoration.
- The integrated Autotools binary started and continued running with the
  user-owned Model I ROM under SDL's dummy driver in simulator mode. It was
  stopped after startup; this does not verify visible composition or typing.
- The integrated direct-Make binary also started with the same ROM under the
  dummy driver in physical SDL mode, reported that it was waiting for a
  joystick, and continued running. Missing hardware is therefore nonfatal.
- The unbundled native macOS SDL window was not exposed to the available UI
  automation inventory, so the visual/guest-typing walkthrough was not marked
  complete.
- No physical RG35XX, SDL 2.0.12, or Mali test was performed.

The test suite also covers physical mapping validation, instance filtering,
button/hat/axis translation, axis inversion, disconnect-style release/rearm,
default guest bindings, shared-key ownership, and passthrough of unreserved
controls without requiring hardware.

The direct and Autotools builds share object paths. When switching routes with
different feature flags, use `-B` (as above) or the appropriate clean target so
objects compiled with one route are not reused by the other.

## Repeatable BASIC smoke test

Use a user-owned Model I ROM and its normal startup options:

1. Launch with `SDLTRS_RG35XX_INPUT=keyboard` as shown above.
2. Tap Escape (logical SELECT) and confirm the translucent keyboard appears
   while the guest keeps running.
3. Use both arrows and WASD to move. Use Space to select keys and enter
   `PRINT "HELLO"`, then press F6 (logical A) for ENTER.
4. Check one-shot Shift with Tab and shifted punctuation. Check Backspace as
   the TRS-80 left-arrow editing key, plus the CLEAR and BREAK keycaps.
5. Hold Space on a normal key, close or change focus, then confirm no guest key
   remains stuck.
6. Enter and leave the existing F7 menu and exercise the ordinary quit path.
7. Relaunch with the environment variable unset or set to `off` and confirm the
   original keyboard and joystick behavior.

For the physical backend, repeat the same typing test with
`SDLTRS_RG35XX_INPUT=sdl` and the verified `SDLTRS_RG35XX_MAP`. Confirm the
startup diagnostic names the intended device and GUID. With the overlay
hidden, verify the default TRS-80 bindings above and that unreserved controls
such as R1 still reach the legacy joystick path. Verify that tapping SELECT
opens the overlay and Menu opens the main menu. With it open, verify the printed A/B,
D-pad, and left stick follow the documented overlay actions. Finally,
disconnect and reconnect the controls and confirm that held buttons neither
stick nor activate until released.

Keep ROMs, disk images, firmware, generated binaries, and local launch settings
outside version control.

## Remaining hardware validation

The physical `SDLRG35XXControls` adapter is implemented, but the device's
verified identity and numerical button/axis/hat mapping are deliberately not
embedded because they were not supplied in this checkout. A handheld run must
provide those values and verify the overlay, guest typing, legacy joystick
passthrough, hotplug behavior, SDL 2.0.12, and Mali presentation. Deployment
must also confirm an available C++ compiler or a compatible
cross-toolchain/runtime and use the existing stock APPS launcher.
