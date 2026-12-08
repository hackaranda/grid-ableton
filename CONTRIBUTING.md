# Contributing

Thanks for your interest! Bug reports, testing on other setups (Windows, other Live versions, other Grid modules), curated banks for plugins, documentation and new features are all welcome. If you are looking for something to work on, [`docs/IDEAS.md`](docs/IDEAS.md) lists directions the project could take.

## Talk first, then code

This is a personal project maintained in spare time, so reviews and replies may be slow, and not every change will fit where the project is going. **Before writing code, open an issue** describing what you want to change and why, and wait for a reply. That way nobody spends time on a pull request that may not be merged. Typo and documentation fixes can go straight to a pull request.

And if your idea doesn't fit here, or you'd rather not wait, you can always fork the project and take it your own way: the license allows it, as long as your version stays under the GPL too.

The platform also has hard limits (see below) that shape what is possible, so agreeing on the approach early saves work.

## How the project fits together

Read [`AGENTS.md`](AGENTS.md) before changing code. In short:

- `remote_script/Grid_Ableton/` is an Ableton **Remote Script** (Python, runs inside Live). It reads the Live set, maps the EN16 encoders through Live's MIDI map and sends LED states (CC) and screen data (SysEx text fields).
- `grid/make_profiles.py` **generates** the Grid Editor profiles: the Lua that runs on the modules. The VSN1 draws the whole screen itself from those text fields; Python never sends pixels.
- `remote_script/Grid_Ableton/config.py` holds every CC number. The generator reads it, so both sides always agree.

## Setting up

1. Fork and clone the repository.
2. On macOS, run `./deploy.sh`. It installs the Remote Script into Live's User Library and writes the profiles into Grid Editor's configs folder; set `LIVE_DIR` and `GRID_DIR` if yours are not at the default paths. On Windows `deploy.sh` does not run yet: install by hand as in the [README](README.md#windows), and repeat it after each change.
3. In Live, pick **Grid_Ableton** as a control surface (Input and Output = Grid). In Grid Editor, load the profiles and press **Store**.

Always edit the files in the repository, never the installed copies: every deploy overwrites them.

After changing the **Remote Script**, deploy and set the control surface to None and back to Grid_Ableton (Live reloads the modules; changes to `__init__.py` need a restart). After changing the **profiles**, deploy and Store them again in Grid Editor.

## Before opening a pull request

1. Run the checks that need no hardware:

   ```bash
   python3 tools/check.py
   ```

   They compile the Python, generate the profiles for macOS and Windows (which enforces the 909-character limit per Lua event), parse every Lua script with `luac`, and run the tests in `tests/`: the Remote Script against fake Live objects, the contract between the Python and Lua sides, and the VSN1 screenshots pixel for pixel. Tests that need Lua or a C compiler are skipped without them, so install Lua 5.4 or later (`brew install lua` on macOS) to run them all. The same checks run on GitHub for every push and pull request, on macOS and Windows.

   Add or update a test with every behaviour change (`AGENTS.md`, section 8, explains the fakes).
2. If you changed the screen layout, the screenshot test fails until you run `python3 tools/screenshots/make_screenshots.py` (needs Lua, a C compiler and git) and check the images in `docs/images/`: they are rendered with the firmware's own drawing code, so they show exactly what the VSN1 will. Commit the updated images with your change.
3. Test on real hardware if you can. Check Live's `Log.txt` (lines starting with `Grid Ableton:`) for errors.
4. In the pull request, say what you tested and how: on hardware (OS, Live version, Grid Editor version, modules) or only in simulation. Both are fine, as long as it is clear which.

Keep pull requests small and focused: one behaviour change per pull request is much easier to review and to test on the hardware.

## Things to know before you write code

- **909 characters per Lua event.** Grid Editor refuses longer scripts. Screen code is spread across several elements' setup events as globals. `AGENTS.md` (section 6) lists where the room is.
- **Short Lua API names** (`gms`, `glc`, `ldt`…): Grid Editor shortens names on save. The full API is in Grid Editor's `lua-annotations/grid-api.lua`.
- **Live listeners cannot change Live's state.** Schedule the change (`_schedule_refresh`, `schedule_message`) instead.
- **`update_display` runs 10 times per second.** Keep it cheap: no listing of every parameter of big devices, no string formatting for debug logs unless `DEBUG` is on (`self._debug(text, *args)`).
- **No third-party Python packages**: the Remote Script runs on Live's embedded Python with only the standard library and Live's own framework.
- **New CCs** go in `config.py`; regenerate the profiles and Store them.
- **New Remote Script modules** must be added to the reload list in `__init__.py`.

## Style

- Code, comments and docs are in English.
- Match the surrounding code: its naming, comment density and idioms. Comments explain *why*, especially when the reason is a platform quirk.
- Follow the design conventions in `AGENTS.md` (section 9): screen text in white or black, names from Live (no hard-coded plugin labels), the established colors.
- Update the docs in the same pull request when behaviour changes: for users the Remote Script README (the reference) and `docs/TUTORIAL.md` (the guided tour, which has its own controls table), for contributors `AGENTS.md`. If the screen changed, regenerate the screenshots too.

## Curated banks

By default every plugin gets pages of 16 parameters in Live's order. To contribute a curated layout:

1. Select the plugin in Live with the script running: it writes `dumps/<plugin>.json` with the real parameter names (`deploy.sh` copies it into the repository).
2. Add the banks to `remote_script/Grid_Ableton/banks.py` using those names (format at the top of the file). Slots go down the columns, like Live's device view.
3. Include the dump in the pull request.

## Reporting bugs

Use the bug report template and include your OS, Live version, Grid Editor version and firmware, which modules you use, what you expected and what happened, plus the `Grid Ableton:` lines from Live's `Log.txt` around the problem.

## License

The project is licensed under the [GNU General Public License v3.0 or later](LICENSE). By contributing, you agree that your contributions are licensed under the same terms.
