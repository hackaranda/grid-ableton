# Grid Ableton

Ableton Live Remote Script for Intech Grid: **EN16** for the mixer and the parameters of any device, **VSN1** for navigation, transport and the screen. A guided tour with screenshots is in the project's `docs/TUTORIAL.md`; this file is the reference.

## Controls

Two modes, switched with VSN1 key 8: **Tracks** (mixer) and **Plugins** (the selected device). On the screen a red edge on the left of the track bar (Tracks) or of the plugin band (Plugins) shows which one is active. Entering Plugins also opens Live's device view.

**EN16**

| Control | Tracks mode | Plugins mode |
|---|---|---|
| 16 encoders (CC 48–63) | Mixer of 4 tracks, one per column; rows top to bottom: send, send, pan, volume | 16 parameters of the selected device |
| Encoder press (CC 80–95) | Reset to default | Reset to default (toggles: switch on/off) |

In **Plugins** mode the parameters go down the columns, like Live's device view: parameters 1–4 in the left column, 5–8 in the next one. The LED columns are blue, green, yellow and red, left to right. In **Tracks** mode the EN16 shows the block of 4 tracks holding the selected one (tracks 1–4, 5–8…, then returns and master), each column lit in its track's color (white when the track is off).

**Toggles** (on/off parameters, such as a plugin's Bypass) are detected automatically, also in plugins that expose them as continuous: the script samples the plugin's own value text. Pressing the encoder switches them, the VSN1 screen shows ON/OFF instead of a bar, and the encoder ring is dim when off and full when on.

The EN16 can be mounted in any orientation: it reports its rotation to Live (CC 118), so the layout, the column colors and the VSN1 screen always match the module as you look at it.

Encoders without a parameter are fully off: dark LED and no MIDI. Live tells the EN16 which ones are in use by sending CC 80–95 back.

**VSN1**

| Control | CC | Tracks mode | Plugins mode |
|---|---|---|---|
| Key 1 | 100 | Play/Stop (green) | Same |
| Key 2 | 101 | Arrangement record (red) | Same |
| Key 3 | 102 | Loop (orange) | Same |
| Key 4 | 103 | Session ↔ Arrangement view (white while Session is shown) | Same |
| Key 5 | 104 | Track Activator (orange, lit = track on) | Device Activator |
| Key 6 | 105 | Solo (blue) | Device View (fold/unfold the device in the chain) |
| Key 7 | 106 | Arm (red) | Plug-in Edit: open/close the plugin's window (lit while open) |
| Key 8 | 107 | Switch to Plugins | Switch to Tracks |
| Buttons 1 / 2 under the screen | 76 / 77 | Previous / next track | Previous / next device on the track |
| Buttons 3 / 4 under the screen | 71 / 72 | Previous / next pair of sends (A–B, C–D…) | Previous / next page of parameters |
| Jog turn | 70 | Move the song position | Same |
| Jog press | 75 | Tap: set the play mark. Hold 2 s: delete all locators | Same |

Devices with more than 16 parameters have several pages ("n/total" next to the plugin name on the screen). Buttons 3 and 4 stop at the first/last page and are lit when there is a page in their direction. Buttons 1 and 2 wrap around (next on the last track or device goes to the first) and are lit whenever there is more than one.

**Jog.** Turning it moves the cursor in the timeline, playing or stopped, landing on the grid: half a bar per click, or a 16th note per click while you hold it down (`JOG_COARSE_BEATS` / `JOG_FINE_BEATS` in `config.py`). A tap (press and release without turning) sets a play mark at the cursor, shown in Live as a locator named `PLAY`: every stop brings the cursor back there, and the Grid's Play key starts from it. Delete the `PLAY` locator in Live to remove the mark. Holding the jog still for 2 seconds deletes every locator in the set.

Key LEDs follow Live's actual state for what each key does in the current mode. In Plugins mode key 7 opens or closes the selected plugin's own window, like the wrench in its title bar. If your Live version can't do that from a script (before 12.4.3, such as 12.2.5 where this was developed; the direct way on 12.4.3 and later is not tested yet), the key types Show/Hide Plug-In Windows instead (Cmd+Option+P on macOS, Ctrl+Alt+P on Windows), so Live must be the active app; the first time, macOS may ask you to identify the Grid as a keyboard.

**VSN1 screen.** At the top, the track name and color with Play, Rec and Loop on the right, and under it a strip with every track (the ones buttons 1–2 go through) as a block in its color, the selected one with a white border. Then the plugin band with the device name and its page ("n/total"), and a strip with the devices of the track (light blue when on, gray when off). Below:

- **Plugins mode:** the 16 parameter names with a value bar (or ON/OFF for toggles), in the same layout as the EN16; the last touched one is highlighted.
- **Tracks mode:** 4 channel strips, one per EN16 column: track name on its color, the two sends, pan and a volume fader with its dB value, plus Solo and Arm badges. The selected track has a white frame.

At the bottom, the last touched control and its value as Live writes it.

## Source and installation

The source is the project folder this Remote Script lives in (see the README at its root, which covers installing, updating and uninstalling on macOS and Windows; tested on macOS only). On macOS its `deploy.sh` copies this Remote Script to `Remote Scripts/Grid_Ableton` in Live's User Library and generates the Grid Editor profiles; on Windows both are done by hand. Edit the project, never the installed copies: the next deploy overwrites them.

## 1. Live

1. Install as described in the project README (`deploy.sh` on macOS, by hand on Windows), then restart Live.
2. **Settings → Link, Tempo & MIDI**: pick **Grid_Ableton** in a Control Surface slot, with Input and Output = your Grid's port (its name may differ between macOS and Windows). Output is required for the screen and LEDs.
3. On the Grid input port, turn **Track** and **Remote** off.

## 2. Grid Editor

`deploy.sh` writes **Grid Ableton EN16** and **Grid Ableton VSN1L / VSN1R** (depending on which side your screen is on). Load each one on its module and press **Store**. They are generated by `grid/make_profiles.py` in the project.

Everything uses **MIDI channel 1**. No control sends notes.

## 3. Plugins that expose no parameters

Live can only control the parameters a plugin exposes. Some plugins (for example Arturia's Pigments and MiniFreak V) expose none until you configure them:

1. Click **Configure** in the plugin title bar and move the controls you want to use.
2. Save the plugin that way (right-click → **Save as Default Preset**).

Every time you select a plugin, the script saves its parameters to `dumps/<plugin>.json` inside Live's copy; `deploy.sh` brings them into the project's `dumps/`. Curated banks go in `banks.py`, using those names.

## Troubleshooting

See **Troubleshooting** in the project's [README](../../README.md#troubleshooting): missing control surface or profiles, a screen that doesn't update, key 7, and where Live's log is on macOS and Windows.
