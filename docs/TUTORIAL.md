# Tutorial: playing Live from the Grid

This tutorial walks through a session with Grid Ableton: what the VSN1 screen shows, how the two modes work, and what every key does. It assumes everything is installed as described in the [README](../README.md#install), which covers macOS and Windows.

The VSN1 screenshots are exact: they are rendered from the profile's own Lua with the Grid firmware's drawing code and font, as the 18-bit panel shows them (`tools/screenshots/make_screenshots.py`). The EN16 pictures are illustrations of its LEDs, not photos.

## 1. Before Live connects

When the modules start, the VSN1 asks Live for everything it needs. Until Live answers, the screen shows its own defaults: an empty gray track bar and the project name in the band below.

![VSN1 screen before Live connects](images/vsn1-startup.png)

If the screen stays like this with Live open, Live is not sending to the Grid: in **Settings › Link, Tempo & MIDI**, check that **Grid_Ableton** is selected as a control surface with **Output** set to your Grid (Input alone is not enough).

## 2. The screen at a glance

The top of the screen is the same in both modes:

![Top of the VSN1 screen](images/vsn1-header.png)

- **Track bar**: the selected track's name on its color. On the right, Play, Record and Loop, lit when active.
- **Track strip** (the thin colored line under it): every track of the set, then the return tracks and the main track, each in its color. The selected one has a white frame.
- **Band**: the selected device's name in Plugins mode, or the mixer's sends in Tracks mode. The page number ("2/2") appears on the right when there is more than one page.
- **Device strip** (the thin line under the band): every device on the selected track, light blue when on and gray when off. The selected device has a white frame.
- **Red edge**: shows the active mode. On the track bar for Tracks mode, on the band for Plugins mode.

At the bottom, the **footer** always shows the last control you touched and its value, written as Live writes it.

## 3. The controls

The VSN1 has 8 keys in two rows, 4 small buttons under the screen, and a jog wheel. The first row of keys is always the same; the second row and the buttons change with the mode.

| Control | Tracks mode | Plugins mode |
|---|---|---|
| Key 1 | Play / Stop (green) | Same |
| Key 2 | Arrangement record (red) | Same |
| Key 3 | Loop (orange) | Same |
| Key 4 | Switch Session ↔ Arrangement (white while Session is shown) | Same |
| Key 5 | Track Activator (orange, lit = track on) | Device Activator |
| Key 6 | Solo (blue) | Device View: fold or unfold the device |
| Key 7 | Arm (red) | Open or close the plugin's window |
| Key 8 | Switch to Plugins mode | Switch to Tracks mode |
| Buttons 1 / 2 | Previous / next track | Previous / next device on the track |
| Buttons 3 / 4 | Previous / next pair of sends | Previous / next page of parameters |
| Jog | Move through the song (see section 7) | Same |

Key lights always show Live's real state, so a track you mute with the mouse turns key 5 off too. Buttons 1 and 2 wrap around (next on the last track goes back to the first) and are lit when there is somewhere to go. Buttons 3 and 4 stop at the first and last page and are only lit when there is a page in their direction.

## 4. Tracks mode: the mixer

Grid Ableton starts in Tracks mode. The EN16 becomes a mixer for 4 tracks, one track per column:

![VSN1 in Tracks mode](images/vsn1-tracks.png)

![EN16 in Tracks mode](images/en16-tracks.png)

- **Columns**: the block of 4 tracks that holds the selected one (tracks 1–4, then 5–8…, then the returns and the main track). Select a track with buttons 1 and 2 and the window follows.
- **Rows, top to bottom**: send A, send B, pan, volume. Buttons 3 and 4 switch the two send rows to C–D, E–F… when the set has more return tracks.
- **EN16 lights**: each column takes its track's color, brighter as the value goes up. A deactivated track lights white.
- **Screen**: each column is a channel strip with the track name on its color, both sends, the pan, a volume fader with its dB value (the white line marks 0 dB), and badges for **S**olo (blue) and arm (red dot). The selected track has a white frame. A deactivated track (Keys, above) has gray bars.
- **Touching a control** highlights it in white on the screen. The footer shows a square in the track's color, the control's name and its value.
- **Pressing an encoder** resets that control to its default value (0 dB, center pan).

Keys 5, 6 and 7 act on the selected track: switch it on or off, solo it, arm it for recording.

## 5. Plugins mode: the selected device

Press **key 8** to switch to Plugins mode, and again to go back. Live opens its device view, and the EN16 now controls the selected device's parameters, 16 at a time:

![VSN1 in Plugins mode](images/vsn1-plugins.png)

![EN16 in Plugins mode](images/en16-plugins.png)

- **Layout**: the parameters go down the columns, in the same order as Live's device view: 1–4 in the left column, 5–8 in the next one, and so on. The screen grid matches the EN16 as you look at it, even if the EN16 is mounted rotated.
- **Colors**: the columns are blue, green, yellow and red, on the screen bars and on the EN16 lights. The brighter the light, the higher the value.
- **Pages**: devices with more than 16 parameters have several pages ("2/2" in the band). Use buttons 3 and 4 to move between them. Each device remembers its page.
- **Switches** (on/off parameters such as Freeze On) show **ON** in white or **OFF** in gray instead of a bar. On the EN16 they are dim when off and bright when on. **Press** the encoder to switch them.
- **Pressing** any other encoder resets the parameter to its default value.
- **Touching a parameter** puts its name on a white card, and the footer shows its full name and its value as Live writes it ("3.46 s").
- **Empty encoders**, on the last page or in a short device, stay completely dark and do nothing.

Buttons 1 and 2 move between the devices on the track. Keys 5–7 act on the selected device:

- **Key 5** switches the device on or off.
- **Key 6** folds or unfolds it in the device chain.
- **Key 7** opens or closes the plugin's own window. On Live versions before 12.4.3 (such as 12.2.5, where this was developed), the Grid types Live's *Show/Hide Plug-In Windows* shortcut (Cmd+Option+P on macOS, Ctrl+Alt+P on Windows), so Live must be the active app. The first time, macOS may ask you to identify the Grid as a keyboard: just close that window. From Live 12.4.3 on, Live should open the window directly (not tested yet).

## 6. Transport

![Play, record and loop on the screen](images/vsn1-transport.png)

Keys 1–3 are Play/Stop, Arrangement Record and Loop. Their key lights and the icons at the top right of the screen follow Live, whichever way you start or stop. Key 4 switches Live between Session and Arrangement view.

## 7. The jog wheel

- **Turn** to move the playhead, playing or stopped, by half a bar per click. **Hold the jog down while turning** to move by 16th notes instead. The playhead always lands on the grid.
- **Tap** (press and release without turning) to set a **play mark** at the playhead: a locator named `PLAY` appears in Live. From then on, every stop brings the playhead back to the mark, and Play on the Grid starts from it, even if you clicked somewhere else in Live. Tap again somewhere else to move the mark, or delete the `PLAY` locator in Live to remove it.
- **Hold the jog still for 2 seconds** to delete every locator in the set, the play mark included. Playback stops first.

## 8. When a plugin shows nothing

Live can only control the parameters a plugin exposes, and some plugins expose none until you configure them. The band then says **No parameters** and the EN16 stays dark:

![A plugin without exposed parameters](images/vsn1-no-parameters.png)

Click **Configure** in the plugin's title bar in Live, move the controls you want on the Grid, and click Configure again. To keep that selection for the next time, save it as the default preset (right-click the title bar › **Save as Default Preset**). The Grid picks up the new parameters right away.

## 9. Tips

- **Mount the EN16 any way round.** It reports its rotation to Live, so the layout and colors always match what you see. Give it a couple of seconds after plugging it in.
- **Something does not work?** The README's [Troubleshooting](../README.md#troubleshooting) covers the usual problems (a stuck screen, a missing control surface, a silent key 7) and where to find Live's log.
- **Want a different layout for a plugin?** Curated banks can group the parameters you use most on the first page: see "Curated banks" in [`CONTRIBUTING.md`](../CONTRIBUTING.md#curated-banks).
