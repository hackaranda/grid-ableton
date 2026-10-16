"""Generates the tutorial images in docs/images/ without Live or the Grid hardware.

VSN1 screenshots are pixel exact:
1. The Remote Script's own GridAbleton._screen_fields() builds the SysEx text fields for a
   scenario, from small fake Live objects (tracks, devices, parameters).
2. The VSN1 profile's real Lua (grid/make_profiles.py) runs in desktop Lua: every element's
   setup, then sysexrx_cb with those fields, then the screen's draw event. A mock element
   records each draw call.
3. render_vsn1.c replays the calls with the Grid firmware's own drawing code and font
   (grid-fw, pinned to FIRMWARE_COMMIT), and writes the frame as the 18-bit panel shows it.

EN16 pictures are 8-bit style illustrations (not pixel exact): the LED colors and intensities
come from the same scenario, the drawing is ours.

Needs: python3, lua (5.4 or later) and a C compiler on the PATH, and git for the first run (it
fetches grid-fw into tools/screenshots/.cache/).

Usage: python3 tools/screenshots/make_screenshots.py [output folder, default docs/images]
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import math
import os
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CACHE = os.path.join(HERE, ".cache")
FIRMWARE_REPO = "https://github.com/intechstudio/grid-fw.git"
FIRMWARE_COMMIT = "e867d858c891b9304b715ff9cc80f77a2cf0e66b"
SCALE = 2  # screenshots are saved at 2x, nearest neighbour, so every screen pixel stays sharp


# ---------------- firmware renderer ----------------

def build_renderer():
    """Fetches grid-fw at FIRMWARE_COMMIT (once) and compiles render_vsn1.c against its drawing
    code. Returns the path of the binary."""
    binary = os.path.join(CACHE, "render_vsn1")
    source = os.path.join(HERE, "render_vsn1.c")
    if os.path.exists(binary) and os.path.getmtime(binary) > os.path.getmtime(source):
        return binary
    fw = os.path.join(CACHE, "grid-fw")
    if not os.path.isdir(os.path.join(fw, ".git")):
        os.makedirs(fw, exist_ok=True)
        run(["git", "init", "-q"], cwd=fw)
        run(["git", "remote", "add", "origin", FIRMWARE_REPO], cwd=fw)
    if run(["git", "rev-parse", "HEAD"], cwd=fw, check=False).strip() != FIRMWARE_COMMIT:
        print("fetching grid-fw %s..." % FIRMWARE_COMMIT[:7])
        run(["git", "fetch", "-q", "--depth", "1", "origin", FIRMWARE_COMMIT], cwd=fw)
        run(["git", "checkout", "-q", FIRMWARE_COMMIT], cwd=fw)

    # Copy what is needed next to each other, with an empty grid_lua_api_gui.h: the Lua
    # bindings (and their dependencies on the rest of the firmware) are not used.
    build = os.path.join(CACHE, "build")
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build)
    lcd = os.path.join(fw, "esp32s3", "components", "grid_esp32_lcd")
    common = os.path.join(fw, "common", "src", "c")
    for path in [os.path.join(lcd, name) for name in (
            "grid_gui.c", "grid_gui.h", "grid_font.c", "grid_font.h", "stb_truetype.h")] + [
            os.path.join(lcd, "generated_fonts", name) for name in (
            "spacemono_regular.c", "spacemono_bold.c", "interdisplay_regular.c")] + [
            os.path.join(common, name) for name in ("grid_swsr.c", "grid_swsr.h", "grid_math.h")]:
        shutil.copy(path, build)
    with open(os.path.join(build, "grid_lua_api_gui.h"), "w") as f:
        f.write("/* not needed to render */\n")
    sources = [os.path.join(build, name) for name in (
        "grid_gui.c", "grid_font.c", "grid_swsr.c",
        "spacemono_regular.c", "spacemono_bold.c", "interdisplay_regular.c")]
    cc = os.environ.get("CC", "cc")
    # __EMSCRIPTEN__ selects plain malloc instead of the ESP32 heap in grid_font.c.
    run([cc, "-O2", "-w", "-D__EMSCRIPTEN__", "-I", build, "-o", binary, source] + sources + ["-lm"])
    return binary


def run(cmd, cwd=None, check=True, data=None):
    result = subprocess.run(cmd, cwd=cwd, input=data, capture_output=True)
    if check and result.returncode:
        raise SystemExit("%s failed:\n%s" % (" ".join(cmd), result.stderr.decode(errors="replace")))
    return result.stdout if data is not None else result.stdout.decode()


# ---------------- the VSN1 profile's Lua ----------------

LUA_MOCK = r"""
local out = {}
local function n(v) return string.format("%.17g", v) end
local function emit(op, ...)
  local t = {op}
  for _, v in ipairs({...}) do t[#t + 1] = n(v) end
  out[#out + 1] = table.concat(t, " ")
end
local function noop() end
local API = {
  ldaf = function(s, a, b, c, d, k) emit("af", a, b, c, d, k[1], k[2], k[3]) end,
  ldrf = function(s, a, b, c, d, k) emit("rf", a, b, c, d, k[1], k[2], k[3]) end,
  ldr = function(s, a, b, c, d, k) emit("r", a, b, c, d, k[1], k[2], k[3]) end,
  ldrrf = function(s, a, b, c, d, r, k) emit("rrf", a, b, c, d, r, k[1], k[2], k[3]) end,
  ldrr = function(s, a, b, c, d, r, k) emit("rr", a, b, c, d, r, k[1], k[2], k[3]) end,
  ldl = function(s, a, b, c, d, k) emit("l", a, b, c, d, k[1], k[2], k[3]) end,
  ldpx = function(s, a, b, k) emit("px", a, b, k[1], k[2], k[3]) end,
  ldpof = function(s, xs, ys, k)
    local t = {"pof", tostring(#xs)}
    for _, v in ipairs(xs) do t[#t + 1] = n(v) end
    for _, v in ipairs(ys) do t[#t + 1] = n(v) end
    t[#t + 1] = n(k[1]) t[#t + 1] = n(k[2]) t[#t + 1] = n(k[3])
    out[#out + 1] = table.concat(t, " ")
  end,
  ldt = function(s, text, x, y, size, k)
    local hex = text:gsub(".", function(c) return string.format("%02X", c:byte()) end)
    out[#out + 1] = table.concat({"t", n(x), n(y), n(size), n(k[1]), n(k[2]), n(k[3]),
                                  hex ~= "" and hex or "-"}, " ")
  end,
  ldsw = noop, ldft = function() error("draw_text_fast is not rendered") end,
  gmrr = noop, glc = noop, glp = noop, gms = noop, gks = noop, eva = noop,
  bva = function() return 0 end, gmr = function() return 0 end,
}
glsb = noop
local function element(index)
  return setmetatable({}, {__index = function(t, k)
    if k == "ind" then return function() return index end end
    return API[k]
  end})
end
local function run(code, self) assert(load("local self = ...\n" .. code))(self) end
"""


def lua_string(text):
    level = "=" * 4
    assert "]" + level + "]" not in text
    return "[%s[%s]%s]" % (level, text, level)


def vsn1_draw_calls(fields):
    """Runs the VSN1 profile with these (field, text) SysEx fields and returns the draw calls."""
    profiles = runpy.run_path(os.path.join(ROOT, "grid", "make_profiles.py"))
    elements = profiles["vsn1"]()
    by_number = dict((e["controlElementNumber"], e) for e in elements)
    lines = [LUA_MOCK, "local E = {}"]
    for number in sorted(by_number):
        lines.append("E[%d] = element(%d)" % (number, number))
    # Setups: the system element first (its globals are used by the others), then in order.
    for number in [255] + sorted(n for n in by_number if n != 255):
        for event in by_number[number]["events"]:
            if event["event"] == 0:
                lines.append("run(%s, E[%d])" % (lua_string(event["config"]), number))
    for field, text in fields:
        data = [0xF0, 0x7D, 0x47, field] + [ord(c) for c in text] + [0xF7]
        lines.append('E[13].sysexrx_cb(E[13], nil, "%s")' % "".join("%02X" % b for b in data))
    draw = [e for e in by_number[13]["events"] if e["event"] == 8][0]["config"]
    lines.append("out = {}")  # only the draw event's calls
    lines.append("run(%s, E[13])" % lua_string(draw))
    lines.append('io.write(table.concat(out, "\\n"), "\\n")')
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as f:
        f.write("\n".join(lines))
    try:
        return run(["lua", f.name])
    finally:
        os.unlink(f.name)


def render_vsn1(renderer, fields):
    """The 320x240 frame for these fields, as rows of (r, g, b)."""
    ppm = run([renderer], data=vsn1_draw_calls(fields).encode())
    ppm = ppm[ppm.index(b"P6\n"):]  # grid_font_init prints a couple of lines first
    header, pixels = ppm.split(b"\n255\n", 1)
    width, height = map(int, header.split()[1:3])
    return [[tuple(pixels[(y * width + x) * 3:(y * width + x) * 3 + 3]) for x in range(width)]
            for y in range(height)]


# ---------------- the Remote Script with fake Live objects ----------------

def load_remote_script():
    """Imports GridAbleton with stand-ins for Live's modules (only names are needed)."""
    live = types.ModuleType("Live")
    live.MidiMap = types.SimpleNamespace(MapMode=types.SimpleNamespace(
        relative_binary_offset=0, relative_two_compliment=1, absolute=2))
    sys.modules["Live"] = live
    framework = types.ModuleType("_Framework")
    sys.modules["_Framework"] = framework
    for module, names in (("ButtonElement", ["ButtonElement"]), ("ControlSurface", ["ControlSurface"]),
                          ("EncoderElement", ["EncoderElement"]),
                          ("InputControlElement", ["MIDI_CC_TYPE"])):
        m = types.ModuleType("_Framework." + module)
        for name in names:
            setattr(m, name, type(name, (object,), {}) if name != "MIDI_CC_TYPE" else 0)
        sys.modules["_Framework." + module] = m
    sys.dont_write_bytecode = True  # no __pycache__ in the Remote Script folder
    sys.path.insert(0, os.path.join(ROOT, "remote_script"))
    import Grid_Ableton.GridAbleton as grid  # noqa: E402
    return grid


class Param(object):
    def __init__(self, name, value=0.0, low=0.0, high=1.0, texts=None, items=None, text=None):
        self.name, self.min, self.max = name, low, high
        self.value = value
        self.texts = texts          # the plugin's text at 0, 25, 50, 75 and 100%
        self.items = items or []    # quantized parameters
        self.text = text            # text at the current value, when given
        self.is_quantized = bool(items)
        self.value_items = self.items
        self.default_value = low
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


def dump_params(name):
    """The parameters of a dumped device (dumps/<name>.json) as fake parameters at minimum."""
    with open(os.path.join(ROOT, "dumps", name + ".json")) as f:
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


class Device(object):
    def __init__(self, name, params, class_name="PluginDevice", on=True):
        self.name = self.class_display_name = name
        self.class_name = class_name
        on_param = Param("Device On", 1.0 if on else 0.0, items=["Off", "On"])
        self.parameters = [on_param] + [p for p in params if p.name != "Device On"]
        self.view = types.SimpleNamespace(is_collapsed=False)


class Track(object):
    def __init__(self, name, color, devices=(), volume=(0.85, "0.0 dB"), pan=0.0, sends=(0.0, 0.0),
                 mute=False, solo=False, arm=False, can_be_armed=True):
        self.name, self.color = name, color
        self.devices = list(devices)
        self.mute, self.solo, self.arm, self.can_be_armed = mute, solo, arm, can_be_armed
        vol = Param("Track Volume", volume[0], text=volume[1])
        pan_param = Param("Track Panning", pan, -1.0, 1.0, text="C")
        send_params = [Param("Send %s" % chr(65 + i), v, text="%.1f dB" % (-40 + 40 * v))
                       for i, v in enumerate(sends)]
        self.mixer_device = types.SimpleNamespace(volume=vol, panning=pan_param, sends=send_params)
        self.view = types.SimpleNamespace(selected_device=self.devices[0] if self.devices else None)


class Master(Track):
    """Live's master track has no mute, solo or arm."""

    def __init__(self):
        Track.__init__(self, "Main", 0x8C8C8C, sends=(), can_be_armed=False)

    def __getattribute__(self, name):
        if name in ("mute", "solo", "arm"):
            raise AttributeError(name)
        return object.__getattribute__(self, name)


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


def en16_leds(grid, state):
    """Per physical position (row by row): (r, g, b, kind, value 0-127) of each EN16 encoder;
    kind None = empty, "cont" = continuous, "on"/"off" = a toggle."""
    order = grid.config.EN16_ORDER
    slots = state._banks[state._bank_index()][1]
    colors = [grid.led_color(c) for c in state._column_colors()]
    leds = [None] * 16
    for slot, param in enumerate(slots):
        position = order[slot]
        r, g, b = colors[position % 4]
        if param is None:
            leds[position] = (r, g, b, None, 0)
        elif state._is_toggle(param):
            leds[position] = (r, g, b, "on" if state._toggle_on(param) else "off", 0)
        else:
            leds[position] = (r, g, b, "cont", grid.value_midi(param))
    return leds


# ---------------- EN16 illustration ----------------

def en16_picture(leds):
    """8-bit style EN16 from above: 4x4 encoders, each LED in its color and intensity, a white
    tick for the value of continuous parameters. Returns rows of (r, g, b) at 1x."""
    cell, border = 22, 6
    size = 2 * border + 4 * cell
    body, edge, knob, knob_top = (46, 46, 50), (70, 70, 76), (24, 24, 26), (40, 40, 44)
    img = [[(0, 0, 0, 0)] * size for _ in range(size)]

    def put(x, y, c):
        if 0 <= x < size and 0 <= y < size:
            img[y][x] = c + (255,) if len(c) == 3 else c

    for y in range(size):  # module body with cut corners and a lighter edge
        for x in range(size):
            corner = min(x, size - 1 - x) + min(y, size - 1 - y)
            if corner < 3:
                continue
            on_edge = x in (0, size - 1) or y in (0, size - 1) or corner == 3
            put(x, y, edge if on_edge else body)
    for p, led in enumerate(leds):
        cx = border + (p % 4) * cell + cell // 2
        cy = border + (p // 4) * cell + cell // 2
        r, g, b, kind, value = led
        if kind is None:
            level = 0.0
        elif kind == "cont":
            level = 0.25 + 0.75 * value / 127.0
        else:
            level = 1.0 if kind == "on" else 0.25
        light = tuple(int(c * level + d * (1 - level)) for c, d in zip((r, g, b), body))
        for y in range(cy - 10, cy + 11):
            for x in range(cx - 10, cx + 11):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if d <= 8.5 and d > 6.5:
                    put(x, y, light if level else (34, 34, 38))
                elif d <= 6.5:
                    put(x, y, knob_top if d <= 5 else knob)
        if kind == "cont":  # value tick: -135 degrees (0) to +135 degrees (127)
            angle = math.radians(-135 + 270 * value / 127.0)
            for step in range(2, 6):
                put(int(round(cx - 0.5 + step * math.sin(angle))),
                    int(round(cy - 0.5 - step * math.cos(angle))), (235, 235, 235))
    return img


# ---------------- images ----------------

def write_png(path, rows, scale=1):
    """rows of (r, g, b) or (r, g, b, a); saved with nearest neighbour scaling."""
    alpha = len(rows[0][0]) == 4
    raw = bytearray()
    for row in rows:
        line = bytearray()
        for px in row:
            line += bytes(px) * scale
        for _ in range(scale):
            raw += b"\x00" + line
    height, width = len(rows) * scale, len(rows[0]) * scale

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6 if alpha else 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
        f.write(chunk(b"IEND", b""))
    print("ok  ", os.path.relpath(path, ROOT))


def crop(rows, x1, y1, x2, y2):
    return [row[x1:x2] for row in rows[y1:y2]]


# ---------------- scenarios ----------------

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "images")
    os.makedirs(out, exist_ok=True)
    renderer = build_renderer()
    grid = load_remote_script()

    def save_vsn1(name, state, navigable):
        frame = render_vsn1(renderer, state._screen_fields(navigable))
        write_png(os.path.join(out, name), frame, SCALE)
        return frame

    # A small set: four tracks and two returns, like a sketch in progress.
    _, reverb_params = dump_params("Reverb")
    _, delay_params = dump_params("Delay")
    reverb = Device("Reverb", reverb_params, "Reverb")
    delay = Device("Delay", delay_params, "Delay", on=False)
    eq = Device("EQ Eight", [Param("1 Frequency A", 0.3)], "Eq8")
    comp = Device("Compressor", [Param("Threshold", 0.6)], "Compressor2")
    synth = Device("Drift", [Param("Osc 1 Shape", 0.4)], "Drift")
    sat = Device("Saturator", [Param("Drive", 0.3)], "Saturator")
    drums = Track("Drums", 0xFF5F57, [Device("Drum Rack", [], "DrumGroupDevice"), comp],
                  volume=(0.80, "-2.1 dB"), sends=(0.35, 0.0))
    bass = Track("Bass", 0xFFA529, [synth, sat, eq], volume=(0.72, "-3.5 dB"), pan=-0.2,
                 sends=(0.15, 0.30))
    keys = Track("Keys", 0x5CC8FF, [Device("Electric", [], "LoungeLizard")], volume=(0.85, "0.0 dB"),
                 pan=0.35, sends=(0.55, 0.20), mute=True)
    vox = Track("Vox", 0xD86CE4, [eq, comp, reverb, delay], volume=(0.88, "0.9 dB"),
                sends=(0.60, 0.45), solo=True, arm=True)
    vox.view.selected_device = reverb
    pads = Track("Pads", 0x3DC95A, [synth], volume=(0.70, "-4.2 dB"), sends=(0.70, 0.10))
    fx = Track("FX", 0xF7F47C, [], volume=(0.60, "-9.3 dB"))
    returns = [Track("A-Reverb", 0x92A7FF, [reverb], can_be_armed=False),
               Track("B-Delay", 0x8BC5FF, [delay], can_be_armed=False)]
    tracks = [drums, bass, keys, vox, pads, fx]

    # 1. Before Live talks to it: the profile's own defaults.
    write_png(os.path.join(out, "vsn1-startup.png"), render_vsn1(renderer, []), SCALE)

    # 2. Tracks mode: the mixer, Bass selected, its volume just touched.
    state, navigable = make_state(grid, tracks, returns, bass, "tracks", touched=7,
                                  playing=True, loop=True)
    frame = save_vsn1("vsn1-tracks.png", state, navigable)
    write_png(os.path.join(out, "en16-tracks.png"), en16_picture(en16_leds(grid, state)), 4)
    write_png(os.path.join(out, "vsn1-header.png"), crop(frame, 0, 0, 320, 66), SCALE)

    # 3. Plugins mode: Live's Reverb on the Vox track, page 2 of 2, Decay Time just touched.
    set_values(reverb.parameters, {
        "Chorus On": 0, "Chorus Rate": 0.3, "Chorus Amount": 0.2, "Decay Time": 0.5,
        "Diffusion": 0.75, "Scale": 0.45, "Freeze On": 0, "Flat On": 1, "Cut On": 1,
        "Room Size": 0.6, "Size Smoothing": 0.5, "Stereo Image": 0.8, "Density": 0.66,
        "Reflect Level": 0.55, "Diffuse Level": 0.6, "Dry/Wet": 0.35})
    state, navigable = make_state(grid, tracks, returns, vox, "plugins", device=reverb, bank=1,
                                  touched=3, playing=True, loop=True)
    save_vsn1("vsn1-plugins.png", state, navigable)
    write_png(os.path.join(out, "en16-plugins.png"), en16_picture(en16_leds(grid, state)), 4)

    # 4. Transport: playing, recording and looping.
    state, navigable = make_state(grid, tracks, returns, drums, "tracks", playing=True,
                                  recording=True, loop=True)
    frame = render_vsn1(renderer, state._screen_fields(navigable))
    write_png(os.path.join(out, "vsn1-transport.png"), crop(frame, 244, 0, 320, 27), 4)

    # 5. A plugin that exposes no parameters yet (needs Configure in Live).
    empty = Device("Pigments", [], "PluginDevice")
    keys_plugin = Track("Keys", 0x5CC8FF, [empty])
    state, navigable = make_state(grid, [drums, bass, keys_plugin, vox, pads, fx], returns,
                                  keys_plugin, "plugins", device=empty)
    save_vsn1("vsn1-no-parameters.png", state, navigable)


if __name__ == "__main__":
    main()
