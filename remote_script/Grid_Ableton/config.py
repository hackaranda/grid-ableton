# Grid Ableton - configuration
# SPDX-License-Identifier: GPL-3.0-or-later
# grid/make_profiles.py reads the CCs from this file: after changing one, regenerate the Grid
# profiles (deploy.sh) and Store them in Grid Editor so both sides agree.

# MIDI channel (0 = channel 1).
CHANNEL = 0

# Parameters are laid out on the EN16 by columns, like Live's device view: parameters 1-4 go
# down the first column, 5-8 the second... EN16_ORDER[i] = physical position of parameter i+1
# (0-15, row by row, as you look at the module). The VSN1 screen uses the same layout.
EN16_ORDER = [(i % 4) * 4 + i // 4 for i in range(16)]

# The EN16 can be mounted in any orientation. Its elements are numbered row by row on the
# module itself and turn with it, so the EN16 reports its rotation (0-3 = 0/90/180/270 degrees)
# on this CC and the script maps each parameter to the element that is physically in its place.
# Live sends 127 on the same CC to ask for it.
ROTATION_CC = 118

# EN16: CC of the 16 encoders, by element (element e sends CC 48+e).
ENCODER_CCS = list(range(48, 64))

# EN16: CC each encoder sends when pressed (by element). Press = reset to default value.
# CCs instead of notes so the Grid never plays notes on an instrument. Use [] to disable.
# Live also sends these CCs back (127 = encoder has a parameter, 0 = empty): the EN16 turns
# empty encoders fully off (dark LED, no MIDI).
ENCODER_PUSH_CCS = list(range(80, 96))

# Encoder mode in Grid Editor:
#   "absolute"        -> 0..127 (Grid default). Live sends the parameter value back so the
#                        encoder stays in sync and doesn't jump when switching banks.
#   "binary_offset"   -> relative: 64 = no change, 65 = +1, 63 = -1
#   "twos_complement" -> relative: 1 = +1, 127 = -1
ENCODER_MODE = "absolute"

# Relative modes only: how far a parameter moves per click (Live's default 1.0 is very slow).
ENCODER_SENSITIVITY = 5.0

# VSN1 (outside the EN16 range 48-63)
JOG_CC = 70             # jog: moves the song position (the cursor in the timeline)
JOG_MODE = "binary_offset"
JOG_PUSH_CC = 75        # jog held down while turning = fine steps
JOG_FINE_BEATS = 0.25   # step per click, jog pressed (0.25 = a 16th note)
JOG_COARSE_BEATS = None # step per click, jog not pressed (None = half a bar of the song's time signature)
# Jog pressed and released without turning = mark where play starts: every stop returns there.
JOG_MARK_SNAP_BEATS = 1.0  # while playing, the mark is rounded to this (1.0 = a beat, 0 = exact)
JOG_CLEAR_SECONDS = 2.0    # jog held this long without turning = delete every locator in the set
# Key 8 switches Tracks/Plugins.
NAV_MODE_CC = 74        # Live -> Grid: 127 = Plugins mode, 0 = Tracks mode

# VSN1: the 4 buttons under the screen; each LED is lit when there is something that way.
PREV_ITEM_CC = 76       # button 1: previous track (Tracks mode) or plugin (Plugins mode)
NEXT_ITEM_CC = 77       # button 2: next track or plugin
PREV_BANK_CC = 71       # button 3: previous page of 16 parameters ("n/total" on the screen)
NEXT_BANK_CC = 72       # button 4: next page

# VSN1: the 8 large keys (their LEDs follow the state Live sends back).
# Row 1 is fixed:
PLAY_CC = 100           # Play/Stop: stops when playing (green LED while playing)
RECORD_CC = 101         # Arrangement record (red LED)
LOOP_CC = 102           # (orange LED)
VIEW_CC = 103           # Session <-> Arrangement view (white LED while Session is shown)
# Row 2 depends on the mode:
#   Tracks mode : Track Activator, Solo, Arm, switch to Plugins
#   Plugins mode: Device Activator, Device View (fold/unfold), Plug-in Edit, switch to Tracks
# Plug-in Edit opens/closes the selected plugin's window (lit while open). On a Live version
# that can't do that, the Grid types Cmd+Option+P (Show/Hide Plug-In Windows) instead.
ROW2_CCS = [104, 105, 106, 107]

# The VSN1 screen sends this CC at startup to ask for a full resend.
REFRESH_CC = 119

# EN16 LED colors (track colors in Tracks mode). The LEDs show RGB as is, which makes soft colors
# look washed out and green too strong. Each channel is raised to LED_GAMMA, multiplied by
# LED_BALANCE (red, green, blue) and the result scaled so its strongest channel is at full.
# LED_GAMMA = 1.0 and LED_BALANCE = (1.0, 1.0, 1.0) send the colors unchanged.
LED_GAMMA = 1.0
LED_BALANCE = (1.0, 1.0, 1.0)
# Tried 2.2 and (1.0, 0.69, 0.94) (FastLED's WS2812 correction): it looked worse on the EN16.

# Send Live information to the VSN1 screen (SysEx).
DISPLAY = True

# When nothing changed, resend one screen field every this many ticks (10 ticks = 1 s), in
# case the Grid dropped a message. 1 = every tick; higher = less MIDI traffic, but a lost
# message takes longer to show up again.
KEEPALIVE_TICKS = 3

# After the curated banks, add pages with the parameters that are not in any bank.
APPEND_REMAINING = True

# Save each plugin's parameter list to dumps/ so banks can be curated.
DUMP_PARAMETERS = True

# Extra lines in Live's Log.txt to diagnose problems.
DEBUG = False
