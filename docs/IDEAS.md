# Ideas: where the project could go

A list of directions, not a promise: this is a spare-time project. Each idea says what it would add and, where useful, which part of the code it touches. If you want to pick one up, open an issue first to discuss it (see `CONTRIBUTING.md`), and check [`AGENTS.md`](../AGENTS.md) for the platform limits (above all the 909 characters per Lua event).

Effort is a rough guess: **S** = an evening, **M** = a few days, **L** = needs design work first.

## 1. Polish what is already there

- **Level meters on the mixer screen** (M). Live exposes `Track.output_meter_left/right`. A thin bar next to each channel strip's fader would make Tracks mode feel like a real mixer. Watch the SysEx budget: meters change every tick, so they need their own compact field (one character per track) and probably a lower refresh rate.
- **Live's value text in the grid cells** (S–M). Plugins mode shows 0–100 bars; the footer already shows Live's text ("440 Hz", "-6.0 dB"). Showing the text in the touched cell, or in all cells for short values, would make the screen more informative. Needs room in `PG` / `VB` on the Lua side.
- **Song position and tempo on the screen** (S). Bars.beats while scrubbing with the jog, and the tempo, for example in the plugin band in Tracks mode.
- **Scale and key display** (S). Live 12's `Song.root_note` and `Song.scale_name`, shown on the screen when scale mode is on.
- **Fine adjustment** (M). Hold an encoder and turn it for fine steps. Needs relative encoder mode on the Grid with value feedback; `config.ENCODER_MODE` already supports relative modes.
- **Long press on an encoder** (S). Today a press resets to default or switches a toggle. A long press could select that track in Tracks mode, or arm the parameter for automation.

## 2. More of Live on the controller

- **Rack macros and variations** (M). Live's Racks have up to 16 macros, exactly one EN16. When the selected device is a Rack, offer a "Macros" bank first, with the macro names. VSN1 keys could store or recall variations (`RackDevice.store_variation`, `recall_selected_variation`).
- **Navigate into Racks** (M). Step into a Rack's chains and their devices with the buttons under the screen, and back out. The device strip on the screen could show the nesting level.
- **Session view: clips and scenes** (L). A third mode where the VSN1 keys launch clips or scenes of the selected track, with clip colors on the key LEDs and the clip or scene name on the screen.
- **Shift layer** (M). Hold a key to give the others second functions: undo/redo, metronome, tap tempo, capture MIDI, re-enable automation, quantize.
- **Automation feedback** (M). Mark automated parameters on the screen (a dot in the cell), and a key to re-enable automation.
- **Plugin window control** (S, after 12.4.3 spreads). Once most users run Live 12.4.3 or later, the keyboard-shortcut fallback can be dropped and Plug-in Edit can always open exactly one plugin's window.

## 3. Banks and devices

- **Banks for Live's native devices** (M). Live's own bundled Remote Scripts define "best of" parameter banks for native devices. Using them, or curated ones, would give Wavetable, Drift, Operator, EQ Eight… a sensible first page instead of Live's raw parameter order.
- **Community banks** (S each). Curated banks for popular plugins, contributed from `dumps/` (see `CONTRIBUTING.md`). A simple format check in `tools/check.py` could catch names that no longer match the dumps.
- **Banks outside the code** (M). Load banks from JSON files next to the dumps instead of `banks.py`, so users can add their own without touching Python.

## 4. More hardware

- **Other Grid modules** (M–L). A PBF4 (faders) is a natural fit for mixer volumes, a BU16 for clip launching, a second EN16 for 32 parameters. This needs module detection (the modules report their type) and a way to describe layouts per module in `make_profiles.py`.
- **EN16 or VSN1 on its own** (M). Make each module optional, so someone with only an EN16 gets parameter control and someone with only a VSN1 gets transport and the screen.
- **EN16 LED color correction** (S). `LED_GAMMA` and `LED_BALANCE` exist in `config.py` but are off; the right values may depend on the firmware or LED batch. Testing on more modules would tell.

## 5. Other platforms

- **Windows support, tested** (S–M). The code should already work; it needs someone with Windows to test it and report back. See the [README](../README.md#windows).
- **Cross-platform installer** (S). Replace `deploy.sh` (bash + rsync) with a Python script that finds Live's User Library and Grid Editor's folder on macOS and Windows. Today Windows users install by hand: Git for Windows' bash has no rsync, and under WSL `make_profiles.py` sees Linux and picks the macOS shortcut.
- **Other Live versions** (S). Test on Live 11 and newer Live 12 releases; note what works in the README.

## 6. Developer experience

- **Screenshot tests** (S). `tools/screenshots/` already renders the VSN1 screen exactly as the firmware does. Comparing those renders against the committed images in CI would catch unintended layout changes.
- **Python tests with fake Live objects** (M). The pure functions (`build_banks`, `build_mixer_banks`, `element_at`, `is_toggle`, `ascii_text`…) are easy to unit test against small fakes.
- **Continuous integration** (S). A GitHub Actions workflow running `tools/check.py` (with Lua installed) on every pull request.
- **Releases** (S). A tagged release with the generated profiles attached, so users who only want to install don't need Python, plus publishing the profiles on Intech's Profile Cloud.

## 7. Bigger ideas

- **Configurable layouts** (L). Describe what each key, button and encoder does in a single file (YAML or JSON) that both the Remote Script and the profile generator read, instead of code. This would make the project a general Grid-for-Live toolkit rather than one fixed layout.
- **Themes** (M). Colors and sizes of the screen in one place, for example a high-contrast theme for dark stages.
- **Performance mode** (L). A screen and EN16 layout for playing live rather than producing: big tempo and position, scene names, a few chosen parameters across tracks.
