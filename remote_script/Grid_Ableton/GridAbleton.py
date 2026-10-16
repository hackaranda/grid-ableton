# Grid Ableton - Ableton Live Remote Script for Intech Grid (EN16 + VSN1)
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Two modes, switched with VSN1 key 8:
#   Tracks  = EN16 is a mixer of 4 tracks (send, send, pan, volume per column).
#   Plugins = EN16 controls the selected device (curated banks or pages of 16 parameters).
# VSN1  : jog = song position (half bars, 16ths while held; tap = play mark); buttons under the
#         screen = previous/next track (or device in Plugins mode) and previous/next page;
#         keys row 1 = play/stop, record, loop, Session/Arrangement; row 2 depends on the mode:
#         Tracks = track activator, solo, arm, go to Plugins;
#         Plugins = device activator, device view, plug-in edit, go to Tracks.
# VSN1 screen: the script sends it, via SysEx, the track name and color, the device, the bank,
#         the 16 names with their values, the last touched parameter and the transport state.
# Encoders are mapped through Live's native MIDI map: low latency and value feedback
# for the LED rings.

from __future__ import absolute_import, print_function, unicode_literals

import json
import math
import os
import re
import time
import unicodedata

import Live
from _Framework.ButtonElement import ButtonElement
from _Framework.ControlSurface import ControlSurface
from _Framework.EncoderElement import EncoderElement
from _Framework.InputControlElement import MIDI_CC_TYPE

from . import config
from .banks import BANKS

MAP_MODES = {
    "binary_offset": Live.MidiMap.MapMode.relative_binary_offset,
    "twos_complement": Live.MidiMap.MapMode.relative_two_compliment,  # this is how Live's API spells it
    "absolute": Live.MidiMap.MapMode.absolute,
}

NUM_ENCODERS = 16
PLAY_CUE_NAME = "PLAY"              # locator that shows the jog's play start mark in Live
HERE = os.path.dirname(os.path.abspath(__file__))

MODE_DEVICE = "device"
MODE_TRACK = "track"

# The two modes (self._nav). The last key of row 2 switches between them.
NAV_TRACKS = "tracks"
NAV_PLUGINS = "plugins"

# VSN1 key row 2 (config.ROW2_CCS) per mode. "editor" = Plug-in Edit: opens/closes the
# selected plugin's window (when Live can't, the Grid types Cmd+Option+P instead, see
# _nav_mode_value).
ROW2_ACTIONS = {
    NAV_TRACKS: ("activator", "solo", "arm", "nav"),
    NAV_PLUGINS: ("device_on", "fold", "editor", "nav"),
}

# Screen: F0 7D 47 <field> <ASCII text> F7   (7D = non-commercial ID, 47 = "G")
SYSEX_HEAD = (0xF0, 0x7D, 0x47)
F_TRACK, F_COLOR, F_SUBTITLE, F_MODE, F_TRANSPORT, F_TOUCHED, F_PAGE = 1, 2, 3, 4, 5, 6, 7
F_TOUCHED_CELL = 8                  # grid cell (1-16, row by row) of the last touched parameter
F_TRACKS = 9                        # track strip: "k:" (selected track) + 3 hex digits per track
MAX_STRIP_TRACKS = 80               # 240 characters: one SysEx message stays under 256 bytes
F_DEVICES = 30                      # device strip: "k:" (selected device) + "1"/"0" (on/off) each
F_TOUCHED_VALUE = 31                # value text of the last touched parameter, as Live shows it
F_TOUCHED_COLOR = 32                # Tracks mode: RRGGBB of the touched control's track, else ""
MAX_STRIP_DEVICES = 200
F_NAMES, F_VALUES = 10, 20          # 10..13 and 20..23: one row of 4 encoders per message
F_MIXER = 40                        # 40..43: Tracks mode channel strips, one per EN16 column
F_EN16_COLORS = 0x50                # EN16 column colors: r g b x 4, halved to 7 bits (not text)
COLUMN_COLORS = [(0, 0, 255), (0, 255, 0), (255, 255, 0), (255, 0, 0)]  # as in make_profiles.py
MUTED_LED = (255, 255, 255)  # EN16 column of a disabled track (gray looks lilac on the LEDs)
# Characters the VSN1 screen draws per field (must match LCD_DRAW in grid/make_profiles.py).
LEN_TRACK, LEN_SUBTITLE, LEN_NAME, LEN_TOUCHED, LEN_TOUCHED_VALUE = 24, 30, 9, 32, 10
LEN_STRIP_NAME, LEN_STRIP_DB = 8, 5
MAX_SYSEX_PER_TICK = 3              # the Grid SysEx buffer is 256 bytes: keep bursts small
STRIP_COLOR_TICKS = 10              # track colors for the strip are re-read once per second


def relative_delta(value, mode):
    """Turns the raw value of a relative encoder into +n / -n."""
    if mode == "twos_complement":
        return value if value < 64 else value - 128
    if mode == "binary_offset":
        return value - 64
    return 0


def find_parameter(params, wanted):
    """Finds a parameter by name: exact, case-insensitive, then as a unique substring."""
    for p in params:
        if p.name == wanted:
            return p
    low = wanted.lower()
    for p in params:
        if p.name.lower() == low:
            return p
    partial = [p for p in params if low in p.name.lower()]
    return partial[0] if len(partial) == 1 else None


def live_id(obj):
    """Stable id of a Live object (Python wrappers can change)."""
    if obj is None:
        return None
    return getattr(obj, "_live_ptr", id(obj))


def index_of(items, obj):
    target = live_id(obj)
    for i, item in enumerate(items):
        if live_id(item) == target:
            return i
    return -1


def pad(slots):
    slots = list(slots)[:NUM_ENCODERS]
    return slots + [None] * (NUM_ENCODERS - len(slots))


_ASCII_CACHE = {}


def ascii_text(text, limit):
    """Text the screen can draw: no accents, printable ASCII only, no '|', no spaces at either
    end (Live's texts can have them, dropping a non-ASCII character or cutting at the limit can
    leave one; they would shift right-aligned values). Spaces inside are kept. Memoized: the
    same names go through here 10 times per second."""
    key = (text, limit)
    result = _ASCII_CACHE.get(key)
    if result is None:
        if len(_ASCII_CACHE) > 1000:
            _ASCII_CACHE.clear()
        clean = unicodedata.normalize("NFKD", "%s" % (text or ""))
        result = "".join(c for c in clean if 32 <= ord(c) < 127 and c != "|").strip()[:limit].rstrip()
        _ASCII_CACHE[key] = result
    return result


def device_label(device):
    if device is None:
        return ""
    try:
        return device.class_display_name or device.name
    except Exception:
        return device.name


def bank_spec_for(device):
    """Returns the curated banks for the plugin, if a key matches its name."""
    names = [device_label(device).lower(), device.name.lower()]
    for key, spec in BANKS.items():
        if any(key.lower() in n for n in names):
            return key, spec
    return None, None


def build_banks(device):
    """Banks for a device: [(name, [16 parameters or None], labels or None)]."""
    if device is None:
        return [("No device", pad([]), None)]

    params = list(device.parameters)
    if params and params[0].name == "Device On":
        params = params[1:]

    banks = []
    used = set()
    _key, spec = bank_spec_for(device)
    if spec:
        for bank_name, names in spec:
            slots = [find_parameter(params, n) if n else None for n in names]
            used.update(id(p) for p in slots if p is not None)
            banks.append((bank_name, pad(slots), None))

    remaining = [p for p in params if id(p) not in used]
    if remaining and (not banks or config.APPEND_REMAINING):
        for i in range(0, len(remaining), NUM_ENCODERS):
            # Automatic pages have no name: the screen only shows their number ("2/3").
            banks.append(("", pad(remaining[i:i + NUM_ENCODERS]), None))

    return banks or [("No parameters", pad([]), None)]


class Label(str):
    """A grid cell label that also carries a longer text for the footer (label.long)."""

    def __new__(cls, text, long=None):
        label = str.__new__(cls, text)
        label.long = long or text
        return label


MIXER_ROWS = 4  # per track (EN16 column), top to bottom: send, send, pan, volume


def mixer_window(tracks, selected):
    """The 4 tracks the mixer shows: the block of 4 (1-4, 5-8...) holding the selected one."""
    start = (max(0, selected) // 4) * 4
    return tracks[start:start + 4]


def build_mixer_banks(tracks, selected, returns):
    """Tracks mode: one EN16 column per track of the window, rows Send, Send, Pan, Volume
    (slots go down the columns, like EN16_ORDER). One bank per pair of sends: A-B, C-D..."""
    window = mixer_window(tracks, selected)
    banks = []
    for page in range(max(1, (len(returns) + 1) // 2)):
        slots, labels = [], []
        for track in window:
            mixer = track.mixer_device
            sends = list(mixer.sends)
            for si in (page * 2, page * 2 + 1):
                if si < len(sends):
                    letter = chr(65 + si)
                    slots.append(sends[si])
                    labels.append(Label(returns[si].name if si < len(returns) else letter,
                                        "Send %s" % letter))
                else:
                    slots.append(None)
                    labels.append(None)
            slots.append(mixer.panning)
            labels.append(Label("Pan", "Pan"))
            slots.append(mixer.volume)
            labels.append(Label(track.name, "Volume"))  # bottom row names the column
        letters = [chr(65 + si) for si in (page * 2, page * 2 + 1) if si < len(returns)]
        name = ("Sends %s" % "-".join(letters)) if letters else "No sends"
        banks.append((name, pad(slots), pad(labels)))
    return banks


def normalized(param):
    """The parameter value from 0.0 (min) to 1.0 (max)."""
    span = param.max - param.min
    return 0.0 if span == 0 else (param.value - param.min) / span


def value_percent(param):
    return int(round(100.0 * normalized(param)))


def element_at(position, rotation):
    """EN16 element at a physical position (0-15, row by row as you look at the module) when
    the module is rotated rotation * 90 degrees (Grid's module_rotation(): 0-3)."""
    row, col = divmod(position, 4)
    for _ in range(rotation % 4):
        row, col = 3 - col, row  # undo one 90 degree step
    return row * 4 + col


TOGGLE_SAMPLES = (0.0, 0.25, 0.5, 0.75, 1.0)


def is_toggle(param):
    """True for on/off parameters. Native devices mark them as quantized with 2 items. Plugins
    expose every parameter as continuous, so their own value text decides: an on/off pair at
    the two ends (e.g. "On" ... "Off", whatever they show in between, as in Pigments), or
    exactly two different texts along the range (e.g. "Free"/"Sync")."""
    try:
        if param.is_quantized:
            return len(list(param.value_items)) == 2
        span = param.max - param.min
        if span <= 0:
            return False
        texts = [param.str_for_value(param.min + span * f) for f in TOGGLE_SAMPLES]
        low, high = texts[0].strip().lower(), texts[-1].strip().lower()
        if (low in ON_TEXTS and high in OFF_TEXTS) or (low in OFF_TEXTS and high in ON_TEXTS):
            return True
        return len(set(texts)) == 2
    except Exception:
        return False


OFF_TEXTS = {"off", "disabled", "disable", "inactive", "bypass", "bypassed", "no", "false"}
ON_TEXTS = {"on", "enabled", "enable", "active", "yes", "true"}


def toggle_inverted(param):
    """True when a toggle is off at its maximum, judging by the plugin's own text (some
    plugins show "Off" at the high value)."""
    try:
        low = param.str_for_value(param.min).strip().lower()
        high = param.str_for_value(param.max).strip().lower()
    except Exception:
        return False
    return high in OFF_TEXTS or low in ON_TEXTS


def value_text_at(param, value):
    try:
        return param.str_for_value(value)
    except Exception:
        return ""


def color3(track):
    """A track's color as 3 hex digits (4 bits per channel) for the track strip."""
    try:
        rgb = track.color & 0xFFFFFF
    except Exception:
        return "888"
    return "%X%X%X" % (rgb >> 20, (rgb >> 12) & 0xF, (rgb >> 4) & 0xF)


def led_color(rgb):
    """A screen color as the EN16 LEDs should get it to look alike (config.LED_GAMMA and
    LED_BALANCE): gamma and white balance per channel, then the strongest channel at full."""
    gamma = getattr(config, "LED_GAMMA", 1.0)
    balance = getattr(config, "LED_BALANCE", (1.0, 1.0, 1.0))
    if gamma == 1.0 and tuple(balance) == (1.0, 1.0, 1.0):
        return tuple(rgb)  # no correction: exactly the screen color
    linear = [b * (c / 255.0) ** gamma for c, b in zip(rgb, balance)]
    top = max(linear)
    if top <= 0:
        return (0, 0, 0)
    return tuple(int(round(255 * v / top)) for v in linear)


def track_hex(track):
    """A track's color as RRGGBB."""
    try:
        return "%06X" % (track.color & 0xFFFFFF)
    except Exception:
        return "808080"


def device_on_param(device):
    """A device's own on/off switch: its first parameter, "Device On", or None. Reads only that
    one parameter (listing a big device's parameters 10 times per second is not free)."""
    try:
        params = device.parameters
        if len(params) > 0 and params[0].name == "Device On":
            return params[0]
    except Exception:
        pass
    return None


def device_is_on(device):
    """For the device strip: its "Device On" switch, or Live's own active state."""
    param = device_on_param(device)
    if param is not None:
        return param.value > param.min
    try:
        return device.is_active
    except Exception:
        return True


def at_max(param):
    return param.value > (param.min + param.max) / 2.0


def value_midi(param):
    """The parameter value as Live's absolute CC mapping sees it (0-127)."""
    return int(round(127.0 * normalized(param)))


class GridAbleton(ControlSurface):

    def __init__(self, c_instance):
        ControlSurface.__init__(self, c_instance)
        self._track = None
        self._device = None
        self._mode = MODE_TRACK       # follows self._nav: Tracks = mixer, Plugins = device
        self._nav = NAV_TRACKS
        self._banks = []
        self._bank = 0                # current bank in Device mode
        self._mixer_bank = 0          # current page of sends in Track mode
        self._mixer_tracks = []       # the 4 tracks of the mixer window (Track mode)
        self._bank_memory = {}        # last bank per device
        self._sent = {}               # last text sent per screen field
        self._led_sent = {}           # last value sent per LED CC
        self._last_values = [None] * NUM_ENCODERS
        self._touched = ""
        self._touched_slot = None     # slot of the last touched parameter
        self._display_error_logged = False
        self._refresh_scheduled = False
        self._pending_attach = False
        self._assignment = None       # what the encoders are mapped to right now
        self._keepalive = 0           # round-robin index for resending screen fields
        self._idle_ticks = 0          # ticks with nothing new to send (keepalive pacing)
        self._tick = 0                # update_display calls
        self._strip_colors = None     # track strip colors, re-read every STRIP_COLOR_TICKS
        self._toggles = {}            # live_id(param) -> is_toggle(param)
        self._dumped = set()          # (plugin, number of parameters) already in dumps/
        self._rotation = 0            # EN16 rotation (0-3), reported by the module
        self._rotation_known = False  # the EN16 is asked every 1 s until it answers, then every 2 s
        self._rotation_requests = 0
        self._slot_elements = self._elements_for(self._rotation)

        with self.component_guard():
            mode = MAP_MODES[config.ENCODER_MODE]
            self._encoders = [
                EncoderElement(MIDI_CC_TYPE, config.CHANNEL, cc, mode)
                for cc in config.ENCODER_CCS
            ]
            # Live moves relative mappings very little per click by default.
            relative = config.ENCODER_MODE != "absolute"
            sensitivity = getattr(config, "ENCODER_SENSITIVITY", 1.0) if relative else 1.0
            for encoder in self._encoders:
                try:
                    encoder.mapping_sensitivity = sensitivity
                except Exception as e:
                    self.log_message("Grid Ableton: could not set sensitivity: %s" % e)

            # Pressing an encoder resets its parameter to the default value (by element).
            self._pushes = []
            for element, cc in enumerate(getattr(config, "ENCODER_PUSH_CCS", [])[:NUM_ENCODERS]):
                self._pushes.append(self._button(cc, self._make_push_action(element)))

            # The EN16 reports its rotation (any value, 0 included, so no _button here).
            self._rotation_input = None
            if getattr(config, "ROTATION_CC", None) is not None:
                self._rotation_input = ButtonElement(True, MIDI_CC_TYPE, config.CHANNEL, config.ROTATION_CC)
                self._rotation_input.add_value_listener(self._on_rotation)

            self._jog = EncoderElement(
                MIDI_CC_TYPE, config.CHANNEL, config.JOG_CC, MAP_MODES[config.JOG_MODE])
            self._jog.add_value_listener(self._on_jog)

            # Jog held down while turning = fine steps (any value: press and release matter).
            self._jog_held = False
            self._jog_turned = 0          # clicks turned while held (more than 1 = a scrub, not a tap)
            self._jog_press_time = 0.0    # song position when the jog was pressed
            self._jog_pressed_at = 0.0    # wall clock time of that press
            self._jog_cleared = True      # the long press already deleted the locators
            self._play_mark = None        # where play starts again after a stop (jog tap)
            self._jog_push = None
            if getattr(config, "JOG_PUSH_CC", None) is not None:
                self._jog_push = ButtonElement(True, MIDI_CC_TYPE, config.CHANNEL, config.JOG_PUSH_CC)
                self._jog_push.add_value_listener(self._on_jog_push)

            # Each entry only exists if its CC is set in config.py.
            actions = [
                ("PREV_ITEM_CC", lambda: self._step_item(-1)),
                ("NEXT_ITEM_CC", lambda: self._step_item(1)),
                ("PREV_BANK_CC", lambda: self._step_bank(-1)),
                ("NEXT_BANK_CC", lambda: self._step_bank(1)),
                ("DEVICE_ON_CC", self._toggle_device_on),
                ("PLAY_CC", self._play_stop),
                ("RECORD_CC", self._record),
                ("LOOP_CC", self._loop),
                ("VIEW_CC", self._toggle_view),
                ("REFRESH_CC", self._refresh_request),
            ]
            self._buttons = [
                self._button(getattr(config, name), action)
                for name, action in actions if getattr(config, name, None) is not None
            ]
            self._row2_handlers = {
                "activator": lambda: self._toggle_track("mute"),  # Track Activator = not muted
                "solo": lambda: self._toggle_track("solo"),
                "arm": lambda: self._toggle_track("arm"),
                "device_on": self._toggle_device_on,
                "fold": self._toggle_fold,
                "editor": self._toggle_editor,
            }
            # Row 2: what each key does depends on the mode (see _make_row2_listener).
            for i, cc in enumerate(getattr(config, "ROW2_CCS", [])):
                button = ButtonElement(True, MIDI_CC_TYPE, config.CHANNEL, cc)
                button.add_value_listener(self._make_row2_listener(i))
                self._buttons.append(button)

        self.song().view.add_selected_track_listener(self._on_selection_changed)
        self.song().add_visible_tracks_listener(self._on_device_changed)
        self.song().add_return_tracks_listener(self._on_device_changed)
        self.song().add_is_playing_listener(self._on_playing_changed)
        self._attach_track()
        self._refresh()
        self._request_rotation()
        self.show_message("Grid Ableton ready")
        self.log_message("Grid Ableton: loaded")

    def _debug(self, text, *args):
        # Formatting only happens with DEBUG on: pass the values as arguments, not "..." % x.
        if getattr(config, "DEBUG", False):
            self.log_message("Grid Ableton [debug]: " + (text % args if args else text))

    def receive_midi(self, midi_bytes):
        # Encoder turns mapped to a parameter are handled by Live and never reach this method:
        # one logged here means Live's mapping for that CC is missing.
        if len(midi_bytes) == 3 and midi_bytes[1] in config.ENCODER_CCS:
            self._debug("unmapped encoder CC %d = %d reached the script", *midi_bytes[1:])
        ControlSurface.receive_midi(self, midi_bytes)

    def _button(self, cc, action):
        button = ButtonElement(True, MIDI_CC_TYPE, config.CHANNEL, cc)

        def handler(value):
            self._debug("CC %d = %d", cc, value)
            if value > 0:
                action()

        button.add_value_listener(handler)
        return button

    # ---------------- selection ----------------

    def _on_selection_changed(self):
        # Live listeners cannot change state directly, so it is scheduled. Live often fires
        # several listeners for one click: they are merged into a single refresh.
        self._pending_attach = True
        self._schedule_refresh()

    def _on_device_changed(self):
        self._schedule_refresh()

    def _schedule_refresh(self):
        self._debug("schedule refresh (already pending: %s)", self._refresh_scheduled)
        if not self._refresh_scheduled:
            self._refresh_scheduled = True
            self.schedule_message(1, self._run_scheduled_refresh)

    def _run_scheduled_refresh(self):
        self._refresh_scheduled = False
        self._debug("refresh: selected track is now %s", self.song().view.selected_track.name)
        if self._pending_attach:
            self._pending_attach = False
            self._attach_track()
        self._refresh()

    def _attach_track(self):
        self._detach_track()
        track = self.song().view.selected_track
        self._track = track
        if track is None:
            return
        track.view.add_selected_device_listener(self._on_device_changed)
        if hasattr(track, "add_devices_listener"):
            track.add_devices_listener(self._on_device_changed)

    def _detach_track(self):
        track, self._track = self._track, None
        if track is None:
            return
        try:
            if track.view.selected_device_has_listener(self._on_device_changed):
                track.view.remove_selected_device_listener(self._on_device_changed)
            if hasattr(track, "devices_has_listener") and track.devices_has_listener(self._on_device_changed):
                track.remove_devices_listener(self._on_device_changed)
        except Exception:
            pass  # the track no longer exists

    def _set_device(self, device):
        old = self._device
        if old is not None:
            try:
                if old.parameters_has_listener(self._on_device_changed):
                    old.remove_parameters_listener(self._on_device_changed)
            except Exception:
                pass
        self._device = device
        self._toggles = {}  # only the selected device's parameters are ever asked
        if device is not None:
            # Fires when you change the exposed parameters with "Configure".
            device.add_parameters_listener(self._on_device_changed)
            self._log_editor_support(device)

    def _log_editor_support(self, device):
        """Once per session, on the first plugin: can this Live open a plugin's window?"""
        if getattr(self, "_editor_support_logged", False) or "Plugin" not in (device.class_name or ""):
            return
        self._editor_support_logged = True
        app = self.application()
        try:
            version = "%d.%d.%d" % (app.get_major_version(), app.get_minor_version(), app.get_bugfix_version())
        except Exception:
            version = "?"
        self.log_message("Grid Ableton: Live %s, %s: plugin window control (is_editor_open) %s" % (
            version, device.class_name, "available" if self._editor_open() is not None else "NOT available"))

    def _refresh(self):
        device = self._track.view.selected_device if self._track is not None else None
        if device is None and self._track is not None and len(self._track.devices) > 0:
            # A track can have devices and none selected (e.g. a return track from the default
            # set, until you click one): select the first one, in Live too, so both agree.
            device = self._track.devices[0]
            try:
                self.song().view.select_device(device)
            except Exception as e:
                self._debug("select first device failed: %s", e)
        if live_id(device) != live_id(self._device):
            if self._device is not None:
                self._bank_memory[live_id(self._device)] = self._bank
            self._set_device(device)
            self._bank = self._bank_memory.get(live_id(device), 0)
            if device is not None and config.DUMP_PARAMETERS:
                # Once per plugin and session, slow on big plugins. A different number of
                # parameters (after Configure) dumps it again.
                key = (device_label(device), len(device.parameters))
                if key not in self._dumped:
                    self._dumped.add(key)
                    self._dump_parameters(device)

        if self._mode == MODE_TRACK:
            song = self.song()
            tracks = self._navigable_tracks()
            selected = index_of(tracks, song.view.selected_track)
            self._mixer_tracks = mixer_window(tracks, selected)
            self._banks = build_mixer_banks(tracks, selected, list(song.return_tracks))
            self._mixer_bank = max(0, min(self._mixer_bank, len(self._banks) - 1))
        else:
            self._banks = build_banks(device)
            self._bank = max(0, min(self._bank, len(self._banks) - 1))
        self._apply_bank()

    def _bank_index(self):
        return self._bank if self._mode == MODE_DEVICE else self._mixer_bank

    # ---------------- encoders ----------------

    def _elements_for(self, rotation):
        """EN16 element of each parameter slot, for the module's rotation."""
        order = getattr(config, "EN16_ORDER", list(range(NUM_ENCODERS)))
        return [element_at(position, rotation) for position in order]

    def _on_rotation(self, value):
        # The EN16 reports its rotation: 0-3, or rotation + 4 (4-7) in its first answer after
        # starting up (it was just plugged in, maybe in another orientation, and lost its
        # values and LED states). 127 is our own request, ignored.
        if value > 7:
            return
        rotation, restarted = value % 4, value >= 4
        if restarted and self._rotation_known:
            # Right after booting the EN16 can report 0 before it knows its real rotation (seen:
            # 0, then 180 two seconds later). Keep the known one: if the module really was
            # remounted, the next poll (2 s) reports it and remaps.
            rotation = self._rotation
        if not self._rotation_known:
            self.log_message("Grid Ableton: EN16 rotation received: %d degrees" % (rotation * 90))
        self._rotation_known = True
        if rotation == self._rotation and not restarted:
            return
        if rotation != self._rotation:
            self.log_message("Grid Ableton: EN16 rotation %d degrees, remapping" % (rotation * 90))
            self._rotation = rotation
            self._slot_elements = self._elements_for(rotation)
        else:
            self.log_message("Grid Ableton: EN16 restarted, resending values and LEDs")
        self._force_refresh()  # remap the encoders, resend values and LED states

    def _request_rotation(self):
        cc = getattr(config, "ROTATION_CC", None)
        if cc is not None:
            self._rotation_requests += 1
            self._debug("asking the EN16 for its rotation (%d)", self._rotation_requests)
            self._send_midi((0xB0 | config.CHANNEL, cc, 127))

    def _poll_rotation(self):
        """Called ~10 times per second. Asks the EN16 for its rotation every second until it
        answers, then every 2 seconds, so remounting the EN16 in another orientation is picked
        up without restarting Live (its own report at startup can get lost)."""
        self._rotation_tick = getattr(self, "_rotation_tick", 0) + 1
        if self._rotation_tick % (20 if self._rotation_known else 10) == 0:
            self._request_rotation()
            if self._rotation_requests == 30 and not self._rotation_known:
                self.log_message("Grid Ableton: the EN16 does not report its rotation yet, assuming 0")

    def _refresh_request(self):
        """The VSN1 asks for everything at startup: the Grid may have been remounted too."""
        self._request_rotation()
        self._force_refresh()

    def _slot_encoders(self):
        """The encoder of each parameter slot, in slot order."""
        return [self._encoders[e] for e in self._slot_elements]

    def _apply_bank(self):
        name, slots, labels = self._banks[self._bank_index()]
        # Remapping makes Live resend every encoder value to the Grid: skip it when nothing changed.
        assignment = (self._mode, name, tuple(live_id(p) for p in slots), tuple(labels or ()),
                      self._rotation)
        if assignment == self._assignment:
            return
        self._assignment = assignment
        encoders = self._slot_encoders()
        for encoder, param in zip(encoders, slots):
            if param is not None:
                encoder.connect_to(param)
            else:
                encoder.release_parameter()
                encoder.send_value(0, True)
        self.request_rebuild_midi_map()
        if getattr(config, "DEBUG", False):
            self._debug("mapped: %s", ", ".join("CC %d=%s" % (e.message_identifier(), p.name)
                                                for e, p in zip(encoders, slots) if p is not None))

        # Live only sends a parameter's value when it changes. Send the current one now so the
        # EN16 starts from it: otherwise the first turn of a parameter never touched before
        # starts from 0 and makes it jump.
        for encoder, param in zip(encoders, slots):
            if param is not None:
                encoder.send_value(value_midi(param), True)

        # The encoder assignment changed: do not mistake that for a "touched parameter".
        self._last_values = [None] * NUM_ENCODERS
        self._touched = ""
        self._touched_slot = None

        self.show_message("%s - %s" % (self._subtitle(), self._mode_label()))
        self.log_message("Grid Ableton: %s -> %s" % (
            self._subtitle(), ", ".join(p.name if p is not None else "-" for p in slots)))

    def _slot_label(self, index):
        _name, slots, labels = self._banks[self._bank_index()]
        if labels is not None and labels[index]:
            return labels[index]
        param = slots[index]
        return param.name if param is not None else ""

    def _toggle_kind(self, param):
        """None for a normal parameter, "max" for a toggle that is on at its maximum, "min"
        for one that is on at its minimum. Cached per parameter (sampling a plugin's value
        texts is not free)."""
        key = live_id(param)
        if key not in self._toggles:
            kind = None
            if is_toggle(param):
                kind = "min" if toggle_inverted(param) else "max"
            self._toggles[key] = kind
        return self._toggles[key]

    def _is_toggle(self, param):
        return self._toggle_kind(param) is not None

    def _toggle_on(self, param):
        return at_max(param) != (self._toggle_kind(param) == "min")

    def _make_push_action(self, element):
        # Press = switch a toggle on/off, or reset any other parameter to its default value.
        def action():
            if not self._banks or element not in self._slot_elements:
                return
            param = self._banks[self._bank_index()][1][self._slot_elements.index(element)]
            if param is None or not param.is_enabled:
                return
            try:
                if self._is_toggle(param):
                    param.value = param.min if at_max(param) else param.max
                else:
                    param.value = param.default_value
            except Exception as e:
                self.log_message("Grid Ableton: could not change %s: %s" % (param.name, e))
        return action

    def _on_jog(self, value):
        # Turn = move the song position: half bars, or fine steps while the jog is held down.
        steps = relative_delta(value, config.JOG_MODE)
        if steps:
            self._jog_turned += abs(steps)
            self._move_cursor(steps, self._jog_step())

    def _on_jog_push(self, value):
        # Press and release without turning = mark where play starts. Held while turning =
        # fine steps (see _jog_step). Held still for JOG_CLEAR_SECONDS = delete every locator
        # (_check_jog_hold).
        song = self.song()
        if value > 0:
            self._jog_held, self._jog_turned = True, 0
            self._jog_press_time = song.current_song_time
            self._jog_pressed_at = time.time()
            self._jog_cleared = False
            return
        self._jog_held = False
        if self._jog_cleared:
            return  # the long press already did its job (or there was no press)
        if self._jog_turned <= 1:  # pressing the jog can turn it by one click: undo it
            if self._jog_turned and not song.is_playing:
                song.current_song_time = self._jog_press_time
            self._mark_play_start()

    def _check_jog_hold(self):
        """Called every tick: the jog held still long enough deletes all locators, without
        waiting for the release."""
        if (not self._jog_held or self._jog_cleared or self._jog_turned > 1
                or time.time() - self._jog_pressed_at < getattr(config, "JOG_CLEAR_SECONDS", 2.0)):
            return
        self._jog_cleared = True
        self._clear_locators()

    def _clear_locators(self):
        """Deletes every locator in the set (the PLAY one too) and the play mark. Live can only
        delete a locator at the play position, so playback stops first; the cursor ends where
        it was when the jog was pressed."""
        song = self.song()
        self._play_mark = None
        if song.is_playing:
            song.stop_playing()
        count = 0
        try:
            for cue in list(song.cue_points):
                song.current_song_time = cue.time
                song.set_or_delete_cue()
                count += 1
        except Exception as e:
            self.log_message("Grid Ableton: could not delete the locators: %s" % e)
        song.current_song_time = self._jog_press_time
        self.show_message("Grid Ableton: %d locators deleted" % count)
        self.log_message("Grid Ableton: jog long press, %d locators deleted" % count)

    def _mark_play_start(self):
        """Jog tap: the play start mark goes to the current position (while playing, rounded to
        JOG_MARK_SNAP_BEATS). Every stop then brings the cursor back to it, so the next Play
        starts there."""
        song = self.song()
        position = song.current_song_time
        snap = getattr(config, "JOG_MARK_SNAP_BEATS", 1.0)
        if song.is_playing and snap:
            position = round(position / snap) * snap
        self._play_mark = max(0.0, position)
        if song.is_playing:
            # Live only adds a locator at the play position: one where it is now, moved to the
            # rounded mark (and the old one removed) at the next stop.
            if not self._cue_at(song.current_song_time):
                song.set_or_delete_cue()
                self._name_cue_later(song.current_song_time)
        else:
            song.current_song_time = self._play_mark
            self._sync_play_cue()
        bar = song.signature_numerator * 4.0 / song.signature_denominator
        text = "play starts at %d.%d" % (int(self._play_mark // bar) + 1, int(self._play_mark % bar) + 1)
        self.show_message("Grid Ableton: " + text)
        self.log_message("Grid Ableton: jog tap, %s (beat %.2f)" % (text, self._play_mark))

    def _on_playing_changed(self):
        # Listeners can't change Live's state: return to the mark on the next tick.
        if not self.song().is_playing and self._play_mark is not None:
            self.schedule_message(1, self._return_to_mark)

    def _return_to_mark(self):
        song = self.song()
        if not song.is_playing and self._mark_still_set():
            song.current_song_time = self._play_mark
            self._sync_play_cue()
            self.log_message("Grid Ableton: stopped, back to the play mark (beat %.2f)" % self._play_mark)

    # The mark is shown in Live as a locator named PLAY_CUE_NAME. Live can only add or delete a
    # locator at the play position, so this runs while stopped (it moves the cursor) and leaves
    # the cursor on the mark.

    def _cue_at(self, beat):
        for cue in self.song().cue_points:
            if abs(cue.time - beat) < 1e-6:
                return cue
        return None

    def _name_cue_later(self, beat):
        def name():
            cue = self._cue_at(beat)
            if cue is not None:
                cue.name = PLAY_CUE_NAME
        self.schedule_message(1, name)

    def _sync_play_cue(self):
        song = self.song()
        try:
            for cue in list(song.cue_points):
                if cue.name == PLAY_CUE_NAME and abs(cue.time - self._play_mark) >= 1e-6:
                    song.current_song_time = cue.time
                    song.set_or_delete_cue()  # deletes the old PLAY locator
            song.current_song_time = self._play_mark
            cue = self._cue_at(self._play_mark)
            if cue is None:
                song.set_or_delete_cue()
                self._name_cue_later(self._play_mark)
            elif cue.name != PLAY_CUE_NAME and not cue.name:
                cue.name = PLAY_CUE_NAME  # an unnamed locator already there becomes the mark
        except Exception as e:
            self.log_message("Grid Ableton: could not place the PLAY locator: %s" % e)

    def _jog_step(self):
        """Beats per jog click: JOG_COARSE_BEATS (default half a bar), or JOG_FINE_BEATS held."""
        if self._jog_held:
            return getattr(config, "JOG_FINE_BEATS", 0.25)
        coarse = getattr(config, "JOG_COARSE_BEATS", None)
        if coarse:
            return coarse
        song = self.song()
        return song.signature_numerator * 2.0 / song.signature_denominator  # half a bar

    def _move_cursor(self, steps, size):
        """Move the song position by steps * size beats, landing on multiples of size (a 16th,
        a bar...) so the cursor stays on the grid even if it started between two."""
        song = self.song()
        position = song.current_song_time / size
        base = math.floor(position + 1e-6) if steps > 0 else math.ceil(position - 1e-6)
        song.current_song_time = max(0.0, (base + steps) * size)

    def _step_item(self, delta):
        """Buttons 1-2: previous/next track, or previous/next plugin in Plugins mode."""
        if self._nav == NAV_PLUGINS:
            self._move_device(delta)
        else:
            self._move_track(delta)

    def _has_item(self, tracks):
        """Can buttons 1-2 go anywhere? Navigation wraps around (both directions alike), so
        whenever there is more than one track (Tracks mode) or plugin (Plugins mode)."""
        if self._nav == NAV_PLUGINS:
            return self._track is not None and len(self._track.devices) > 1
        return len(tracks) > 1

    def _navigable_tracks(self):
        song = self.song()
        return list(song.visible_tracks) + list(song.return_tracks) + [song.master_track]

    def _set_nav(self, nav):
        if nav == self._nav:
            return
        self._nav = nav
        # The EN16 follows: mixer in Tracks mode, the selected device's parameters in Plugins.
        self._mode = MODE_DEVICE if nav == NAV_PLUGINS else MODE_TRACK
        if nav == NAV_PLUGINS:
            self._show_device_view()
        self.show_message("Grid Ableton: %s mode" % nav)
        self._schedule_refresh()

    def _show_device_view(self):
        view = self.application().view
        view.show_view("Detail")
        view.show_view("Detail/DeviceChain")

    def _make_row2_listener(self, index):
        # Every key acts on press, with the meaning of the current mode. "nav" toggles between
        # Tracks and Plugins.
        def listener(value):
            name = ROW2_ACTIONS[self._nav][index]
            if value <= 0:
                return
            if name == "nav":
                self._set_nav(NAV_TRACKS if self._nav == NAV_PLUGINS else NAV_PLUGINS)
            else:
                handler = self._row2_handlers.get(name)
                if handler is not None:
                    handler()
        return listener

    def _step_bank(self, delta):
        """Previous/next page: of the plugin's parameters (Plugins mode) or of sends (Tracks
        mode). Stops at the first and last page."""
        new = self._bank_index() + delta
        if 0 <= new < len(self._banks):
            if self._mode == MODE_DEVICE:
                self._bank = new
            else:
                self._mixer_bank = new
            self._apply_bank()

    def _has_bank(self, delta):
        return 0 <= self._bank_index() + delta < len(self._banks)

    # ---------------- navigation ----------------

    # Track and plugin navigation wrap around: next on the last one goes to the first, previous
    # on the first one goes to the last.

    def _move_track(self, delta):
        song = self.song()
        tracks = self._navigable_tracks()
        found = index_of(tracks, song.view.selected_track)
        index = max(0, found)
        new = (index + delta) % len(tracks)
        self._debug("move track %+d: %d tracks, current index %d (%s) -> %d (%s)",
                    delta, len(tracks), found, song.view.selected_track.name, new, tracks[new].name)
        if new != index:
            song.view.selected_track = tracks[new]

    def _move_device(self, delta):
        if self._track is None:
            return
        devices = list(self._track.devices)
        if not devices:
            return
        index = max(0, index_of(devices, self._device))
        new = (index + delta) % len(devices)
        if new != index:
            self.song().view.select_device(devices[new])

    # ---------------- transport and mixer ----------------

    def _play_stop(self):
        song = self.song()
        if song.is_playing:
            song.stop_playing()
        else:
            # With a play mark (jog tap), Play always starts there, even after clicking a clip
            # or elsewhere in Live moved its own start position.
            if self._mark_still_set():
                song.current_song_time = self._play_mark
            song.start_playing()

    def _mark_still_set(self):
        """Deleting the PLAY locator in Live removes the mark."""
        if self._play_mark is None:
            return False
        if not any(cue.name == PLAY_CUE_NAME for cue in self.song().cue_points):
            self._play_mark = None
            self.log_message("Grid Ableton: PLAY locator deleted, play mark removed")
            return False
        return True

    def _record(self):
        song = self.song()
        song.record_mode = not song.record_mode

    def _loop(self):
        song = self.song()
        song.loop = not song.loop

    def _session_visible(self):
        try:
            return self.application().view.is_view_visible("Session")
        except Exception:
            return False

    def _toggle_view(self):
        """Switch Live's main view between Session and Arrangement."""
        view = self.application().view
        name = "Arranger" if self._session_visible() else "Session"
        view.show_view(name)
        view.focus_view(name)

    def _device_on_parameter(self):
        return None if self._device is None else device_on_param(self._device)

    def _toggle_device_on(self):
        param = self._device_on_parameter()
        if param is not None and param.is_enabled:
            param.value = param.min if param.value > param.min else param.max

    def _toggle_fold(self):
        device = self._device
        if device is not None:
            device.view.is_collapsed = not device.view.is_collapsed

    def _device_unfolded(self):
        try:
            return self._device is not None and not self._device.view.is_collapsed
        except Exception:
            return False

    def _editor_open(self):
        """Whether the selected plugin's window is open, or None when Live can't tell: not a
        plugin, or a Live version without PluginDevice.is_editor_open."""
        try:
            return bool(self._device.is_editor_open)
        except Exception:
            return None

    def _toggle_editor(self):
        state = self._editor_open()
        if state is not None:
            self._device.is_editor_open = not state

    def _nav_mode_value(self):
        """NAV_MODE_CC for the Grid: 0 = Tracks mode, 127 = Plugins mode, 100 = Plugins mode on
        a plugin whose window Live can't open (the Plug-in Edit key then types Cmd+Option+P)."""
        if self._nav != NAV_PLUGINS:
            return 0
        is_plugin = self._device is not None and "Plugin" in (self._device.class_name or "")
        return 100 if is_plugin and self._editor_open() is None else 127

    def _toggle_track(self, attr):
        track = self._track
        if track is None or live_id(track) == live_id(self.song().master_track):
            return
        if attr == "arm" and not getattr(track, "can_be_armed", False):
            return
        try:
            setattr(track, attr, not getattr(track, attr))
        except Exception as e:
            self.log_message("Grid Ableton: could not change %s: %s" % (attr, e))

    # ---------------- screen and LEDs ----------------

    def _mode_label(self):
        return "TRACK" if self._mode == MODE_TRACK else "DEVICE"

    def _subtitle(self):
        if self._mode == MODE_TRACK:
            return "MIXER   %s" % self._banks[self._bank_index()][0].upper() if self._banks else "MIXER"
        name = self._banks[self._bank_index()][0] if self._banks else ""
        label = device_label(self._device) or "No device"
        return "%s - %s" % (label, name) if name else label  # only curated banks have a name

    def _page(self):
        """Page of parameters as "n/total", empty when there is only one."""
        if len(self._banks) < 2:
            return ""
        return "%d/%d" % (self._bank_index() + 1, len(self._banks))

    def _force_refresh(self):
        """The VSN1 requests this at startup: resend the whole screen, all LEDs and, by
        remapping, every encoder value."""
        self._sent = {}
        self._led_sent = {}
        self._strip_colors = None
        self._assignment = None
        self._schedule_refresh()

    def update_display(self):
        # Live calls this method about 10 times per second.
        ControlSurface.update_display(self)
        try:
            self._tick += 1
            self._check_jog_hold()
            self._poll_rotation()
            tracks = self._navigable_tracks()  # once per tick, for the LEDs and the track strip
            self._update_leds(tracks)
            if getattr(config, "DISPLAY", True):
                self._update_screen(tracks)
        except Exception as e:
            if not self._display_error_logged:
                self._display_error_logged = True
                self.log_message("Grid Ableton: screen error: %s" % e)

    def _send_cc(self, cc, value):
        if cc is None or self._led_sent.get(cc) == value:
            return
        self._led_sent[cc] = value
        self._send_midi((0xB0 | config.CHANNEL, cc, value))

    def _update_leds(self, tracks):
        song = self.song()
        track = self._track
        is_master = track is None or live_id(track) == live_id(song.master_track)
        device_on = self._device_on_state()
        has_item = self._has_item(tracks)
        states = [
            ("PLAY_CC", song.is_playing),
            ("RECORD_CC", song.record_mode),
            ("LOOP_CC", song.loop),
            ("VIEW_CC", self._session_visible()),
            ("DEVICE_ON_CC", device_on),
            ("PREV_ITEM_CC", has_item),                  # lit when there is a track/plugin that way
            ("NEXT_ITEM_CC", has_item),
            ("PREV_BANK_CC", self._has_bank(-1)),        # lit when there is a page that way
            ("NEXT_BANK_CC", self._has_bank(1)),
        ]
        for name, on in states:
            self._send_cc(getattr(config, name, None), 127 if on else 0)
        self._send_cc(getattr(config, "NAV_MODE_CC", None), self._nav_mode_value())

        # Key row 2: each LED shows the state of what that key does in the current mode.
        row2 = {
            "activator": not is_master and not track.mute,
            "solo": not is_master and track.solo,
            "arm": not is_master and getattr(track, "can_be_armed", False) and track.arm,
            "nav": self._nav == NAV_PLUGINS,
            "device_on": device_on,
            "fold": self._device_unfolded(),
            "editor": bool(self._editor_open()),
        }
        for cc, name in zip(getattr(config, "ROW2_CCS", []), ROW2_ACTIONS[self._nav]):
            self._send_cc(cc, 127 if row2.get(name) else 0)

        # EN16: only encoders with a usable parameter stay lit (sent on the press CCs).
        if self._banks:
            slots = self._banks[self._bank_index()][1]
            push_ccs = getattr(config, "ENCODER_PUSH_CCS", [])
            for element, param in zip(self._slot_elements, slots):
                if element < len(push_ccs):
                    # 127 = in use, 64 = a toggle (on at max), 32 = a toggle on at min,
                    # 0 = empty (LED off)
                    kind = None if param is None else self._toggle_kind(param)
                    state = 0 if param is None or not param.is_enabled else (
                        127 if kind is None else (32 if kind == "min" else 64))
                    self._send_cc(push_ccs[element], state)

    def _device_on_state(self):
        param = self._device_on_parameter()
        return param is not None and param.value > param.min

    def _screen_fields(self, tracks):
        song = self.song()
        track = self._track
        fields = []
        if track is not None:
            fields.append((F_TRACK, ascii_text(track.name, LEN_TRACK)))
            try:
                fields.append((F_COLOR, "%06X" % (track.color & 0xFFFFFF)))
            except Exception:
                fields.append((F_COLOR, "808080"))
        fields.append((F_SUBTITLE, ascii_text(self._subtitle(), LEN_SUBTITLE)))
        fields.append((F_PAGE, self._page()))
        strip = tracks[:MAX_STRIP_TRACKS]
        selected = index_of(strip, song.view.selected_track)
        # Reading up to 80 track colors 10 times per second is wasteful: once per second, or
        # right away when the number of tracks changes.
        colors = self._strip_colors
        if colors is None or len(colors) != 3 * len(strip) or self._tick % STRIP_COLOR_TICKS == 0:
            colors = self._strip_colors = "".join(color3(t) for t in strip)
        fields.append((F_TRACKS, "%s:%s" % (selected if selected >= 0 else "", colors)))
        devices = list(track.devices)[:MAX_STRIP_DEVICES] if track is not None else []
        selected = index_of(devices, self._device)
        fields.append((F_DEVICES, "%s:%s" % (selected if selected >= 0 else "",
                                             "".join("1" if device_is_on(d) else "0" for d in devices))))
        fields.append((F_MODE, "PLUGIN" if self._nav == NAV_PLUGINS else "TRACKS"))
        fields.append((F_TRANSPORT, "%d%d%d" % (song.is_playing, song.record_mode, song.loop)))

        _name, slots, _labels = self._banks[self._bank_index()]
        names, values = [], []
        for i, param in enumerate(slots):
            if param is None:
                names.append("")
                values.append("")
                continue
            names.append(ascii_text(self._slot_label(i), LEN_NAME))
            value = param.value
            if self._last_values[i] is not None and value != self._last_values[i]:
                label = self._slot_label(i)
                self._touched = getattr(label, "long", label)
                self._debug("touched %s -> %s", self._touched, value)
                self._touched_slot = i
            self._last_values[i] = value
            if self._is_toggle(param):
                values.append("ON" if self._toggle_on(param) else "OFF")
            else:
                values.append("%d" % value_percent(param))

        # The screen grid mirrors the EN16 as you look at it: cell p (row by row) shows the
        # parameter at physical position p (config.EN16_ORDER), whatever the module's rotation.
        order = getattr(config, "EN16_ORDER", list(range(NUM_ENCODERS)))
        slot_at = dict((position, slot) for slot, position in enumerate(order))
        names = [names[slot_at[p]] for p in range(NUM_ENCODERS)]
        values = [values[slot_at[p]] for p in range(NUM_ENCODERS)]

        fields.append((F_TOUCHED, ascii_text(self._touched, LEN_TOUCHED)))
        slot = self._touched_slot
        # Footer value: Live's own text ("-6.0 dB", "440 Hz"...), kept up to date while it moves.
        param = slots[slot] if slot is not None and slot < len(slots) else None
        value = "" if param is None else value_text_at(param, param.value).strip()
        fields.append((F_TOUCHED_VALUE, ascii_text(value, LEN_TOUCHED_VALUE)))
        fields.append((F_TOUCHED_CELL, "" if slot is None else "%d" % (order[slot] + 1)))
        # Tracks mode footer: a square in the track's color stands for the track name.
        touched_track = None
        if self._mode == MODE_TRACK and slot is not None and slot // MIXER_ROWS < len(self._mixer_tracks):
            touched_track = self._mixer_tracks[slot // MIXER_ROWS]
        fields.append((F_TOUCHED_COLOR, "" if touched_track is None else track_hex(touched_track)))
        fields.append((F_EN16_COLORS, "".join(chr(c >> 1) for rgb in self._column_colors()
                                              for c in led_color(rgb))))
        # Each mode sends only what its screen draws; the VSN1 keeps the other mode's fields.
        if self._mode == MODE_TRACK:
            fields.extend(self._mixer_fields(slots))
        else:
            for row in range(4):
                fields.append((F_NAMES + row, "|".join(names[row * 4:row * 4 + 4])))
                fields.append((F_VALUES + row, "|".join(values[row * 4:row * 4 + 4])))
        return fields

    def _column_colors(self):
        """EN16 LED color per physical column: each mixer track's color in Tracks mode (white
        when the track is disabled; its bars on the screen are gray), the fixed column colors
        in Plugins mode."""
        if self._mode != MODE_TRACK:
            return COLUMN_COLORS
        colors = []
        for k in range(4):
            track = self._mixer_tracks[k] if k < len(self._mixer_tracks) else None
            try:
                muted = track is not None and track.mute
            except Exception:
                muted = False  # the master
            if track is None or muted:
                colors.append(MUTED_LED)
                continue
            try:
                rgb = track.color & 0xFFFFFF
            except Exception:
                rgb = 0x808080
            colors.append((rgb >> 16, (rgb >> 8) & 0xFF, rgb & 0xFF))
        return colors

    def _mixer_fields(self, slots):
        """Fields 40-43, one channel strip per EN16 column: "flags|RRGGBB|name|send|send|pan|
        vol|dB" (see LCD_MIXER_* in grid/make_profiles.py). Slots go down the columns: 4 per
        track, Send, Send, Pan, Volume."""
        selected = live_id(self.song().view.selected_track)
        fields = []
        for k in range(4):
            track = self._mixer_tracks[k] if k < len(self._mixer_tracks) else None
            if track is None:
                fields.append((F_MIXER + k, ""))
                continue
            send_a, send_b, pan, vol = slots[k * MIXER_ROWS:(k + 1) * MIXER_ROWS]
            flags = "@" if live_id(track) == selected else ""
            for flag, attr in (("M", "mute"), ("S", "solo"), ("R", "arm")):
                try:
                    if getattr(track, attr) and (attr != "arm" or track.can_be_armed):
                        flags += flag
                except Exception:
                    pass  # the master has no mute, solo or arm
            sends = []
            for r, param in enumerate((send_a, send_b)):
                letter = chr(65 + self._mixer_bank * 2 + r)
                sends.append("" if param is None else "%s%d" % (letter, value_percent(param)))
            color = track_hex(track)
            db = value_text_at(vol, vol.value).replace("dB", "").strip()
            fields.append((F_MIXER + k, "|".join([
                flags, color, ascii_text(track.name, LEN_STRIP_NAME), sends[0], sends[1],
                "%d" % int(round(normalized(pan) * 100 - 50)), "%d" % value_percent(vol),
                ascii_text(db, LEN_STRIP_DB)])))
        return fields

    def _send_field(self, field, text):
        self._sent[field] = text
        self._send_midi(SYSEX_HEAD + (field,) + tuple(ord(c) for c in text) + (0xF7,))

    def _update_screen(self, tracks):
        fields = self._screen_fields(tracks)
        budget = MAX_SYSEX_PER_TICK
        for field, text in fields:
            if self._sent.get(field) == text:
                continue
            if budget == 0:
                return  # the rest goes out on the next tick
            budget -= 1
            self._send_field(field, text)

        # Nothing pending: every KEEPALIVE_TICKS ticks resend one field, so a message the Grid
        # dropped shows up again. Every other time it is the header (track name, color,
        # device), the rest of the time the other fields in turn.
        if budget == MAX_SYSEX_PER_TICK and fields:
            self._idle_ticks += 1
            if self._idle_ticks % max(1, getattr(config, "KEEPALIVE_TICKS", 1)):
                return
            self._keepalive += 1
            header = [f for f in fields if f[0] in (F_TRACK, F_COLOR, F_SUBTITLE, F_PAGE)]
            others = [f for f in fields if f[0] not in (F_TRACK, F_COLOR, F_SUBTITLE, F_PAGE)]
            pool = header if (self._keepalive % 2 or not others) else others
            if pool:
                self._send_field(*pool[(self._keepalive // 2) % len(pool)])

    # ---------------- parameter dump ----------------

    def _dump_parameters(self, device):
        """Saves the parameters Live exposes for this plugin to dumps/<plugin>.json."""
        try:
            label = device_label(device)
            folder = os.path.join(HERE, "dumps")
            if not os.path.isdir(folder):
                os.makedirs(folder)
            filename = re.sub(r"[^A-Za-z0-9_.-]+", "_", label) or "device"
            data = {
                "class_display_name": label,
                "class_name": device.class_name,
                "name": device.name,
                "parameters": [
                    {
                        "index": i,
                        "name": p.name,
                        "min": p.min,
                        "max": p.max,
                        "is_quantized": p.is_quantized,
                        "value_items": list(p.value_items) if p.is_quantized else [],
                        "toggle": self._is_toggle(p),
                        "toggle_on_at": self._toggle_kind(p),  # "max", "min" or None
                        "texts_min_max": [value_text_at(p, p.min), value_text_at(p, p.max)],
                        # the plugin's text at 0, 25, 50, 75 and 100% (what toggle detection sees)
                        "texts_sampled": [value_text_at(p, p.min + (p.max - p.min) * f)
                                          for f in TOGGLE_SAMPLES],
                    }
                    for i, p in enumerate(device.parameters)
                ],
            }
            with open(os.path.join(folder, filename + ".json"), "w") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.log_message("Grid Ableton: could not save parameters: %s" % e)

    # ---------------- shutdown ----------------

    def disconnect(self):
        try:
            self.song().view.remove_selected_track_listener(self._on_selection_changed)
            self.song().remove_visible_tracks_listener(self._on_device_changed)
            self.song().remove_return_tracks_listener(self._on_device_changed)
            self.song().remove_is_playing_listener(self._on_playing_changed)
        except Exception:
            pass
        self._detach_track()
        self._set_device(None)
        ControlSurface.disconnect(self)
