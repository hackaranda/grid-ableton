"""Stand-ins for Ableton Live, to run the Remote Script without Live.

Two levels:

- FakeLive: Live's _Framework classes with just enough behaviour for GridAbleton's own
  __init__ to run. MIDI from the Grid reaches the script's listeners, encoders mapped to a
  parameter move it like Live's MIDI map does, scheduled messages run on ticks, and every MIDI
  message the script sends is recorded.
- make_state: a GridAbleton built without __init__, with only what _screen_fields needs (the
  screenshots use it).

These model what the script expects from Live, not Live itself: if Live behaves differently
from these fakes, the tests can't tell. Real behaviour still needs testing on the hardware.
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import contextlib
import json
import os
import re
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_CURRENT = None  # the FakeLive whose surface is being created (elements register with it)


# ---------------- Live objects ----------------

class Observable(object):
    """add_<x>_listener, remove_<x>_listener and <x>_has_listener for any <x>, as in Live's
    API. fire(x) calls the listeners of x."""

    def _listeners(self, prop):
        return self.__dict__.setdefault("_listener_lists", {}).setdefault(prop, [])

    def fire(self, prop):
        for listener in list(self._listeners(prop)):
            listener()

    def __getattr__(self, name):
        match = re.match(r"^(add|remove)_(\w+)_listener$", name)
        if match:
            listeners = self._listeners(match.group(2))
            return listeners.append if match.group(1) == "add" else listeners.remove
        match = re.match(r"^(\w+)_has_listener$", name)
        if match:
            listeners = self._listeners(match.group(1))
            return lambda listener: listener in listeners
        raise AttributeError(name)


class Param(object):
    def __init__(self, name, value=0.0, low=0.0, high=1.0, texts=None, items=None, text=None,
                 default=None):
        self.name, self.min, self.max = name, low, high
        self.value = value
        self.texts = texts          # the plugin's text at 0, 25, 50, 75 and 100%
        self.items = items or []    # quantized parameters
        self.text = text            # text at the current value, when given
        self.is_quantized = bool(items)
        self.value_items = self.items
        self.default_value = low if default is None else default
        self.is_enabled = True

    def str_for_value(self, value):
        if self.text is not None and value == self.value:
            return self.text
        span = (self.max - self.min) or 1.0
        f = (value - self.min) / span
        if self.texts:
            return self.texts[int(round(f * 4))]
        if self.items:
            return self.items[int(round(value - self.min))]
        return "%d" % round(100 * f)

    def __repr__(self):
        return "Param(%r)" % self.name


def dump_params(name):
    """The parameters of a dumped device (dumps/<name>.json) as fake parameters at minimum."""
    with open(os.path.join(ROOT, "dumps", name + ".json"), encoding="utf-8") as f:
        data = json.load(f)
    params = []
    for p in data["parameters"]:
        params.append(Param(p["name"], p["min"], p["min"], p["max"], texts=p.get("texts_sampled"),
                            items=p.get("value_items") or None))
    return data, params


def set_values(params, values):
    """values: {name: fraction 0-1, or (fraction, text)}."""
    by_name = dict((p.name, p) for p in params)
    for name, value in values.items():
        text = None
        if isinstance(value, tuple):
            value, text = value
        p = by_name[name]
        p.value = p.min + value * (p.max - p.min)
        if p.is_quantized:
            p.value = round(p.value)
        p.text = text


class Device(Observable):
    def __init__(self, name, params, class_name="PluginDevice", on=True, editor=None):
        self.name = self.class_display_name = name
        self.class_name = class_name
        on_param = Param("Device On", 1.0 if on else 0.0, items=["Off", "On"])
        self.parameters = [on_param] + [p for p in params if p.name != "Device On"]
        self.view = types.SimpleNamespace(is_collapsed=False)
        if editor is not None:
            # Live 12.4.3 and later: a plugin's window can be opened from a script.
            self.is_editor_open = editor

    def __repr__(self):
        return "Device(%r)" % self.name


class TrackView(Observable):
    def __init__(self, selected_device):
        self._selected_device = selected_device

    @property
    def selected_device(self):
        return self._selected_device

    @selected_device.setter
    def selected_device(self, device):
        self._selected_device = device
        self.fire("selected_device")


class Track(Observable):
    def __init__(self, name, color, devices=(), volume=(0.85, "0.0 dB"), pan=0.0, sends=(0.0, 0.0),
                 mute=False, solo=False, arm=False, can_be_armed=True):
        self.name, self.color = name, color
        self.devices = list(devices)
        self.mute, self.solo, self.arm, self.can_be_armed = mute, solo, arm, can_be_armed
        vol = Param("Track Volume", volume[0], text=volume[1], default=0.85)
        pan_param = Param("Track Panning", pan, -1.0, 1.0, text="C", default=0.0)
        send_params = [Param("Send %s" % chr(65 + i), v, text="%.1f dB" % (-40 + 40 * v))
                       for i, v in enumerate(sends)]
        self.mixer_device = types.SimpleNamespace(volume=vol, panning=pan_param, sends=send_params)
        self.view = TrackView(self.devices[0] if self.devices else None)

    def __repr__(self):
        return "Track(%r)" % self.name


class Master(Track):
    """Live's master track has no mute, solo or arm."""

    def __init__(self, sends=()):
        Track.__init__(self, "Main", 0x8C8C8C, sends=sends, can_be_armed=False)

    def __getattribute__(self, name):
        if name in ("mute", "solo", "arm"):
            raise AttributeError(name)
        return object.__getattribute__(self, name)


class CuePoint(object):
    def __init__(self, time, name=""):
        self.time, self.name = time, name


class SongView(Observable):
    def __init__(self, song, selected_track):
        self._song, self._selected_track = song, selected_track

    @property
    def selected_track(self):
        return self._selected_track

    @selected_track.setter
    def selected_track(self, track):
        self._selected_track = track
        self.fire("selected_track")

    def select_device(self, device):
        for track in self._song.all_tracks():
            if device in track.devices:
                if track is not self._selected_track:
                    self.selected_track = track
                track.view.selected_device = device
                return
        raise ValueError("device not in the set")


class Song(Observable):
    def __init__(self, tracks, returns=(), selected=None, master=None):
        self.visible_tracks = list(tracks)
        self.return_tracks = list(returns)
        self.master_track = master or Master(sends=[0.0] * len(self.return_tracks))
        self.view = SongView(self, selected or (self.visible_tracks or [self.master_track])[0])
        self._is_playing = False
        self.record_mode = False
        self.loop = False
        self.cue_points = []
        self.current_song_time = 0.0
        self.signature_numerator, self.signature_denominator = 4, 4

    def all_tracks(self):
        return self.visible_tracks + self.return_tracks + [self.master_track]

    @property
    def is_playing(self):
        return self._is_playing

    @is_playing.setter
    def is_playing(self, value):
        if value != self._is_playing:
            self._is_playing = value
            self.fire("is_playing")

    def start_playing(self):
        self.is_playing = True

    def stop_playing(self):
        self.is_playing = False

    def set_or_delete_cue(self):
        """Live adds or deletes a locator at the play position only."""
        for cue in self.cue_points:
            if abs(cue.time - self.current_song_time) < 1e-6:
                self.cue_points.remove(cue)
                return
        self.cue_points.append(CuePoint(self.current_song_time))
        self.cue_points.sort(key=lambda c: c.time)


class AppView(object):
    def __init__(self):
        self.main = "Session"       # Session or Arranger
        self.shown = []             # every show_view call, in order

    def show_view(self, name):
        self.shown.append(name)
        if name in ("Session", "Arranger"):
            self.main = name

    def focus_view(self, name):
        pass

    def is_view_visible(self, name):
        return name == self.main


class Application(object):
    def __init__(self, version=(12, 2, 5)):
        self.view = AppView()
        self._version = version

    def get_major_version(self):
        return self._version[0]

    def get_minor_version(self):
        return self._version[1]

    def get_bugfix_version(self):
        return self._version[2]


# ---------------- Live's _Framework ----------------

class ControlSurface(object):
    def __init__(self, c_instance):
        self._live = c_instance

    def song(self):
        return self._live.song

    def application(self):
        return self._live.application

    @contextlib.contextmanager
    def component_guard(self):
        yield

    def schedule_message(self, delay, callback):
        self._live.scheduled.append([delay, callback])

    def show_message(self, text):
        self._live.messages.append(text)

    def log_message(self, text):
        self._live.log.append(text)

    def request_rebuild_midi_map(self):
        self._live.midi_map_rebuilds += 1

    def _send_midi(self, midi_bytes):
        self._live.sent.append(tuple(midi_bytes))
        return True

    def receive_midi(self, midi_bytes):
        self._live.unhandled.append(tuple(midi_bytes))

    def update_display(self):
        pass

    def disconnect(self):
        pass


class _Element(object):
    def __init__(self, channel, identifier):
        self._live = _CURRENT
        self.channel, self.identifier = channel, identifier
        self.listeners = []
        if _CURRENT is not None:
            _CURRENT.elements.append(self)

    def add_value_listener(self, listener, identify_sender=False):
        self.listeners.append(listener)

    def remove_value_listener(self, listener):
        self.listeners.remove(listener)

    def value_has_listener(self, listener):
        return listener in self.listeners

    def message_identifier(self):
        return self.identifier

    def message_channel(self):
        return self.channel

    def send_value(self, value, force=False):
        self._live.sent.append((0xB0 | self.channel, self.identifier, value))


class ButtonElement(_Element):
    def __init__(self, is_momentary, msg_type, channel, identifier, *args, **kwargs):
        _Element.__init__(self, channel, identifier)


class EncoderElement(_Element):
    def __init__(self, msg_type, channel, identifier, map_mode, *args, **kwargs):
        _Element.__init__(self, channel, identifier)
        self.map_mode = map_mode
        self.mapped = None
        self.mapping_sensitivity = 1.0

    def connect_to(self, parameter):
        self.mapped = parameter

    def release_parameter(self):
        self.mapped = None


def _install_fake_modules():
    if isinstance(sys.modules.get("_Framework"), types.ModuleType) and \
            getattr(sys.modules["_Framework"], "FAKE", False):
        return
    live = types.ModuleType("Live")
    live.MidiMap = types.SimpleNamespace(MapMode=types.SimpleNamespace(
        relative_binary_offset=0, relative_two_compliment=1, absolute=2))
    sys.modules["Live"] = live
    framework = types.ModuleType("_Framework")
    framework.FAKE = True
    sys.modules["_Framework"] = framework
    for module, names in (("ButtonElement", {"ButtonElement": ButtonElement}),
                          ("ControlSurface", {"ControlSurface": ControlSurface}),
                          ("EncoderElement", {"EncoderElement": EncoderElement}),
                          ("InputControlElement", {"MIDI_CC_TYPE": 0})):
        m = types.ModuleType("_Framework." + module)
        for name, value in names.items():
            setattr(m, name, value)
        sys.modules["_Framework." + module] = m


def load_remote_script():
    """Imports GridAbleton with the fake Live modules. Returns the GridAbleton module."""
    _install_fake_modules()
    sys.dont_write_bytecode = True  # no __pycache__ in the Remote Script folder
    path = os.path.join(ROOT, "remote_script")
    if path not in sys.path:
        sys.path.insert(0, path)
    import Grid_Ableton.GridAbleton as grid  # noqa: E402
    # Never write parameter dumps into the Remote Script folder from here.
    grid.config.DUMP_PARAMETERS = False
    return grid


class FakeLive(object):
    """Live around one GridAbleton surface. start() creates it like Live does; send() is MIDI
    from the Grid; tick() is one of Live's ~100 ms ticks (scheduled messages, then
    update_display); sent holds every MIDI message the script sent, in order."""

    def __init__(self, song, application=None):
        self.song = song
        self.application = application or Application()
        self.elements, self.sent, self.log, self.messages, self.unhandled = [], [], [], [], []
        self.scheduled = []
        self.midi_map_rebuilds = 0
        self.grid = load_remote_script()
        self.config = self.grid.config
        self.surface = None

    def start(self):
        global _CURRENT
        _CURRENT = self
        try:
            self.surface = self.grid.GridAbleton(self)
        finally:
            _CURRENT = None
        return self.surface

    # time

    def tick(self, count=1):
        for _ in range(count):
            due = [s for s in self.scheduled if s[0] <= 1]
            self.scheduled = [[delay - 1, callback] for delay, callback in self.scheduled if delay > 1]
            for _delay, callback in due:
                callback()
            self.surface.update_display()

    # MIDI from the Grid

    def send(self, cc, value, channel=None):
        channel = self.config.CHANNEL if channel is None else channel
        handled = False
        for element in self.elements:
            if element.channel != channel or element.identifier != cc:
                continue
            if isinstance(element, EncoderElement) and element.mapped is not None:
                # Live's MIDI map, absolute mode: 0-127 over the parameter's range.
                p = element.mapped
                value_now = p.min + (p.max - p.min) * value / 127.0
                p.value = round(value_now) if p.is_quantized else value_now
                handled = True
            elif element.listeners:
                for listener in list(element.listeners):
                    listener(value)
                handled = True
        if not handled:
            self.surface.receive_midi((0xB0 | channel, cc, value))

    def press(self, cc):
        self.send(cc, 127)
        self.send(cc, 0)

    # what the script sent

    def cc(self, cc):
        """Last value the script sent on this CC, or None."""
        status = 0xB0 | self.config.CHANNEL
        for message in reversed(self.sent):
            if len(message) == 3 and message[0] == status and message[1] == cc:
                return message[2]
        return None

    def sysex(self):
        """Every SysEx message sent, as (field, text)."""
        head = tuple(self.grid.SYSEX_HEAD)
        return [(m[3], "".join(chr(b) for b in m[4:-1])) for m in self.sent
                if m[:3] == head and m[-1] == 0xF7]

    def screen(self):
        """The last text sent for each screen field: what the VSN1 has now."""
        return dict(self.sysex())

    def settle(self, ticks=30):
        """Enough ticks for every pending refresh and screen field to go out."""
        self.tick(ticks)


def demo_song():
    """A small set: 6 tracks (one block of 4, then 2), 3 returns, a plugin with 20 parameters
    (2 pages), a native device with toggles, a plugin with no parameters."""
    synth = Device("Synth", [Param("P%d" % i, i / 20.0) for i in range(1, 21)], "PluginDevice")
    reverb = Device("Reverb", [
        Param("Decay", 0.5, text="2.00 s"),
        Param("Freeze On", 0.0, items=["Off", "On"]),
        Param("Bypass", 0.0, texts=["On", "On", "On", "On", "Off"]),   # plugin style, on at min
        Param("Sync", 1.0, texts=["Free", "Free", "Sync", "Sync", "Sync"]),
    ], "Reverb")
    empty = Device("Pigments", [], "PluginDevice")
    tracks = [
        Track("Drums", 0xFF5F57, [synth, reverb], volume=(0.80, "-2.1 dB"), sends=(0.35, 0.0, 0.1)),
        Track("Bass", 0xFFA529, [empty], pan=-0.2, sends=(0.15, 0.30, 0.0)),
        Track("Keys", 0x5CC8FF, [], mute=True, sends=(0.5, 0.2, 0.0)),
        Track("Vox", 0xD86CE4, [], solo=True, arm=True, sends=(0.6, 0.45, 0.0)),
        Track("Pads", 0x3DC95A, [], sends=(0.7, 0.1, 0.0)),
        Track("FX", 0xF7F47C, [], sends=(0.0, 0.0, 0.0)),
    ]
    returns = [Track("A-Reverb", 0x92A7FF, [], can_be_armed=False, sends=(0.0, 0.0, 0.0)),
               Track("B-Delay", 0x8BC5FF, [], can_be_armed=False, sends=(0.0, 0.0, 0.0)),
               Track("C-Room", 0x8BC5AA, [], can_be_armed=False, sends=(0.0, 0.0, 0.0))]
    return Song(tracks, returns)


# ---------------- a GridAbleton without __init__ (screenshots) ----------------

def make_state(grid, tracks, returns, selected, nav, device=None, touched=None, playing=False,
               recording=False, loop=False, bank=0):
    """A GridAbleton object in this state, without Live: what _screen_fields needs."""
    master = Master()
    song = types.SimpleNamespace(
        view=types.SimpleNamespace(selected_track=selected), is_playing=playing,
        record_mode=recording, loop=loop, visible_tracks=tracks, return_tracks=returns,
        master_track=master, cue_points=[])
    s = grid.GridAbleton.__new__(grid.GridAbleton)
    s.song = lambda: song
    s._track = selected
    s._device = device if device is not None else selected.view.selected_device
    s._nav = grid.NAV_PLUGINS if nav == "plugins" else grid.NAV_TRACKS
    s._mode = grid.MODE_DEVICE if nav == "plugins" else grid.MODE_TRACK
    s._toggles, s._strip_colors, s._tick = {}, None, 1
    s._last_values = [None] * grid.NUM_ENCODERS
    navigable = list(tracks) + list(returns) + [master]
    index = grid.index_of(navigable, selected)
    s._mixer_tracks = grid.mixer_window(navigable, index)
    if s._mode == grid.MODE_TRACK:
        s._banks = grid.build_mixer_banks(navigable, index, list(returns))
        s._mixer_bank, s._bank = bank, 0
    else:
        s._banks = grid.build_banks(s._device)
        s._bank, s._mixer_bank = bank, 0
    s._touched, s._touched_slot = "", None
    if touched is not None:  # slot index in the bank: what turning that encoder would show
        s._touched_slot = touched
        label = s._slot_label(touched)
        s._touched = getattr(label, "long", label)
    return s, navigable
