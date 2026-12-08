# Grid Ableton

Intech Studio Grid modules as a control surface for Ableton Live 12:

- **EN16** (16 encoders): a mixer of 4 tracks (send, send, pan, volume per column) in **Tracks** mode, or the parameters of the selected device, 16 at a time, in **Plugins** mode. Works with any Live device or plugin; LEDs follow the values Live sends back.
- **VSN1** (screen, 8 keys, 4 buttons, jog wheel): transport, track and device navigation, a jog that scrubs the timeline, and a 320×240 screen that mirrors the EN16.

![The VSN1 screen in Plugins mode](docs/images/vsn1-plugins.png)

It is an Ableton **Remote Script** (Python, runs inside Live) plus generated **Grid Editor profiles** (Lua, runs on the modules). **New here? Start with the [tutorial](docs/TUTORIAL.md).** A reference of every control: [`remote_script/Grid_Ableton/README.md`](remote_script/Grid_Ableton/README.md).

## Requirements

- Ableton Live 12. Developed and tested on 12.2.5. On Live 12.4.3 or later the Grid should open a plugin's window directly (not tested yet); older versions fall back to a keyboard shortcut.
- An Intech Studio **EN16** and a **VSN1** (VSN1L or VSN1R), and [Grid Editor](https://intech.studio/) to store the profiles on them.
- Python 3 to generate the profiles. On macOS, `deploy.sh` also uses bash and rsync, which come with the system.

## Install

Two things get installed: the Remote Script, into the `Remote Scripts` folder of Live's User Library, and three profiles, into the folder where Grid Editor keeps its profiles. The default locations:

| | macOS | Windows |
|---|---|---|
| Live's User Library | `~/Music/Ableton/User Library/` | `%USERPROFILE%\Documents\Ableton\User Library\` |
| Remote Script | `…/User Library/Remote Scripts/Grid_Ableton/` | `…\User Library\Remote Scripts\Grid_Ableton\` |
| Grid Editor profiles | `~/Documents/grid-userdata/configs/` | usually `%USERPROFILE%\Documents\grid-userdata\configs\` (check Grid Editor's settings) |
| Live log | `~/Library/Preferences/Ableton/Live x.x.x/Log.txt` | `%AppData%\Ableton\Live x.x.x\Preferences\Log.txt` |

If you moved Live's User Library, Live shows where it is in **Settings › Library**. On Windows, if OneDrive backs up your Documents folder, they are under `%USERPROFILE%\OneDrive\Documents\` instead.

### macOS

Run `./deploy.sh` in this folder (`./deploy.sh --dry-run` shows what it would change). It copies the Remote Script into Live's User Library and generates the Grid Editor profiles. If either folder is not at its default location, give the real paths:

```bash
LIVE_DIR="/path/to/User Library/Remote Scripts/Grid_Ableton" GRID_DIR="/path/to/grid-userdata/configs" ./deploy.sh
```

### Windows

Not tested yet: reports are welcome. `deploy.sh` does not run on Windows for now (Git for Windows' bash has no rsync, and under WSL the profiles would get the macOS shortcut for key 7), so install by hand:

1. Copy the `remote_script\Grid_Ableton` folder of this project into the `Remote Scripts` folder of Live's User Library (create `Remote Scripts` if it is not there). You should end up with `…\Remote Scripts\Grid_Ableton\__init__.py`.
2. In a Command Prompt in this project's folder, generate the profiles into Grid Editor's profiles folder:

   ```bat
   py grid\make_profiles.py "%USERPROFILE%\Documents\grid-userdata\configs"
   ```

   Use `python` instead of `py` if that is how Python is installed. Run on Windows, it makes key 7 type Ctrl+Alt+P; `--os windows` or `--os mac` forces the shortcut when you generate the profiles on another computer.

### Then, on both

1. Restart Live (it only looks for Remote Scripts when it starts). In **Settings › Link, Tempo & MIDI**, pick **Grid_Ableton** as a Control Surface with Input and Output = your Grid's port (its name may differ between macOS and Windows). Output is required for the screen and the LEDs. In the MIDI Ports list, on the Grid's input port, turn **Track** and **Remote** off.
2. In Grid Editor, load **Grid Ableton EN16** on the EN16 and **Grid Ableton VSN1L** or **VSN1R** (the side your screen is on) on the VSN1, and press **Store**.

Grid_Ableton not in the list, or the profiles not in Grid Editor? See [Troubleshooting](#troubleshooting).

## Updating

1. Get the new version (`git pull`, or download it again).
2. Install it the same way: on macOS run `./deploy.sh`; on Windows copy the `Grid_Ableton` folder over the installed one (replacing its files) and run the `make_profiles.py` command again.
3. Restart Live.
4. In Grid Editor, load the profiles on the modules again and press **Store**. They keep their identity, so Grid Editor replaces the old ones instead of adding copies.

## Uninstalling

1. In Live's **Settings › Link, Tempo & MIDI**, set the Grid_Ableton Control Surface to **None**.
2. Delete the `Grid_Ableton` folder from `Remote Scripts` in Live's User Library (see the table above). Its `dumps/` folder holds the parameter lists the script saved for each plugin; keep a copy only if you want to write curated banks.
3. Delete **Grid Ableton EN16**, **VSN1L** and **VSN1R** from Grid Editor's profiles folder.
4. The modules keep the stored profiles until you load other ones in Grid Editor and press **Store**.

## Troubleshooting

- **Grid_Ableton is not in Live's Control Surface list.** Live only loads Remote Scripts at startup, and only from the User Library it uses. Check that:
  - Live was restarted after installing.
  - The folder is where Live looks: in the User Library shown in Live's **Settings › Library** (on Windows, possibly under OneDrive), there is `Remote Scripts/Grid_Ableton/__init__.py`. Exactly one `Grid_Ableton` level: not `Grid_Ableton/Grid_Ableton/`, which is easy to get when copying from a download.
  - On macOS, `deploy.sh` creates its target folder when it is missing, so a deploy into the wrong place still ends with "Done". Run it again with `LIVE_DIR` set to the right path.
  - Live's log (see [Install](#install)) has `Grid Ableton: loaded` each time the script starts. If that line is missing and there is a Python error near `Grid_Ableton`, please report it.
- **The profiles are not in Grid Editor.** They went into another folder than the one Grid Editor reads. Check its folder in Grid Editor's settings, generate them again into that folder (`GRID_DIR` on macOS, the `make_profiles.py` command on Windows) and reopen Grid Editor.
- **The VSN1 screen stays on its startup defaults** (gray track bar, project name). Live is not sending to the Grid: check that **Output** is set to the Grid on the Grid_Ableton Control Surface (Input alone is not enough). On Windows, a MIDI port can often be open in only one program at a time: close other programs that might hold the Grid's port (another DAW, a MIDI monitor), then pick it again in Live.
- **The screen looks stuck or half drawn.** Unplug the VSN1 and plug it back in: at startup it asks Live to send everything again.
- **The EN16 layout is turned after plugging it in.** Give it a couple of seconds: it reports its rotation to Live, and Live remaps.
- **A plugin shows "No parameters".** It exposes none until you configure it in Live: see [the tutorial](docs/TUTORIAL.md#8-when-a-plugin-shows-nothing).
- **Key 7 does not open the plugin's window** (Live before 12.4.3, where it types Show/Hide Plug-In Windows). Live must be the active app. On macOS, the first time, a window may ask you to identify the Grid as a keyboard: close it. If you generated the profiles on another computer than the one running Live, generate them again with `--os mac` or `--os windows`.
- **Anything else:** Live's `Log.txt` (path in [Install](#install)) has lines starting with `Grid Ableton:` for the Live version and what it supports, every bank it maps and every problem it hits. Include them when you report a bug (see [Reporting bugs](CONTRIBUTING.md#reporting-bugs)).

## Layout

| Path | What it is | Installed to |
|---|---|---|
| `remote_script/Grid_Ableton/` | Ableton Remote Script (Python): reads Live, maps the EN16, sends the VSN1 screen data | `Remote Scripts/Grid_Ableton/` in Live's User Library |
| `grid/make_profiles.py` | Generator of the Grid Editor profiles: the Lua that runs on the modules (LEDs, keys, screen drawing) | `Grid Ableton EN16 / VSN1L / VSN1R.json` in Grid Editor's profiles folder |
| `dumps/` | Parameter list of each plugin, saved by the Remote Script when you select it; used to write curated banks (`banks.py`) | brought back from Live's copy by `deploy.sh` |
| `deploy.sh` | Installs everything (macOS) | — |
| `tools/check.py` | Checks that run without Live or the hardware, tests included (also on GitHub for every push) | — |
| `tests/` | Tests: the Remote Script with fake Live objects, the Python–Lua contract, the screenshots | — |
| `tools/screenshots/` | Renders the VSN1 screenshots in `docs/images/` with the firmware's own drawing code | — |
| `docs/TUTORIAL.md` | How to use it, with screenshots | — |
| `docs/IDEAS.md` | Where the project could go next | — |

This folder is the **source**: the installed copies are overwritten on every deploy, so edit files here only. After a deploy:

- **Remote Script changed** (`remote_script/`): in Live's settings set the control surface to None and back to Grid_Ableton (changes to `__init__.py` need a Live restart).
- **Profiles changed** (`grid/make_profiles.py`): load them again in Grid Editor and press **Store**. Live does not need a restart.

The deploy first copies any new parameter dumps from Live's copy into `dumps/`, then installs the Remote Script (removing files that no longer exist here) and regenerates the profiles, keeping their ids so Grid Editor sees them as the same profiles.

## Tested on

macOS 26.6 with Ableton Live 12.2.5, Grid Editor 1.7.5, one EN16 and one VSN1. Not tested yet: Windows, and Live 12.4.3 or later (where key 7 opens the plugin's window directly instead of typing a shortcut). Reports are welcome.

## Limits worth knowing

- Grid Editor rejects any event script longer than 909 characters; `make_profiles.py` stops with an error before writing a profile that breaks it.
- Live before 12.4.3 cannot open a single plugin's window from a script (`is_editor_open`): there, Plug-in Edit types the keyboard shortcut instead, so Live must be the active app.
- Many plugins expose no parameters until you use **Configure** in Live (see [the tutorial](docs/TUTORIAL.md#8-when-a-plugin-shows-nothing)).

## Contributing

Contributions are welcome: bug reports (with your OS, Live and Grid Editor versions), Windows testing, curated banks for plugins, and new features. This is a spare-time project, so replies may take a while: please **open an issue to discuss a change before sending a pull request**, so you don't spend time on something that may not be merged. You can also always fork it and take it your own way. Start with [`CONTRIBUTING.md`](CONTRIBUTING.md); [`AGENTS.md`](AGENTS.md) explains the architecture, the MIDI/SysEx protocol, the platform limits and how to test without the hardware. Ideas for where to go next are in [`docs/IDEAS.md`](docs/IDEAS.md).

## License

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; see [`LICENSE`](LICENSE) for details.

Ableton and Live are trademarks of Ableton AG; Grid is a product of Intech Studio. This project is not affiliated with either.
