"""The contract between the two halves: the Remote Script (Python, in Live) and the profiles'
Lua (on the Grid). Each half can look right on its own and still disagree with the other, so
these run the real Python with fake Live (tests/fakes.py) and feed what it sends into the real
generated Lua (tests/lua_sim.py), and the other way round.

Needs `lua` (5.4 or later) on the PATH; skipped without it. Only test_cc_numbers and
test_default_shortcut_follows_this_computer run without Lua.
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest

from fakes import FakeLive, demo_song, load_remote_script
from lua_sim import LUA, LuaSim, calls, profiles, values

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
grid = load_remote_script()
config = grid.config
needs_lua = unittest.skipIf(LUA is None, "needs lua (5.4 or later) on the PATH")
SCREEN_W, SCREEN_H = 320, 240


def started():
    live = FakeLive(demo_song())
    live.start()
    live.settle()
    return live


def in_plugins_mode_on_reverb(live):
    live.press(config.ROW2_CCS[3])
    live.press(config.NEXT_ITEM_CC)
    live.settle()


def feed(sim, messages):
    """Live's MIDI to the Grid: CCs to every element's midirx_cb, SysEx to sysexrx_cb."""
    for message in messages:
        if message[0] == 0xF0:
            sim.sysex(message)
        elif len(message) == 3 and message[0] >> 4 == 0xB:
            sim.midi(message[1], message[2], channel=message[0] & 0x0F)
    return sim


def script_listens_on(live):
    """CCs that reach the script from the Grid: every button, and the encoders."""
    return set(e.identifier for e in live.elements if e.listeners or hasattr(e, "mapped"))


class Contract(unittest.TestCase):

    def test_cc_numbers(self):
        """Every Grid -> Live CC has one meaning, and fits in MIDI."""
        grid_to_live = (list(config.ENCODER_CCS) + list(config.ENCODER_PUSH_CCS) + list(config.ROW2_CCS) + [
            config.ROTATION_CC, config.JOG_CC, config.JOG_PUSH_CC, config.PREV_ITEM_CC,
            config.NEXT_ITEM_CC, config.PREV_BANK_CC, config.NEXT_BANK_CC, config.PLAY_CC,
            config.RECORD_CC, config.LOOP_CC, config.VIEW_CC, config.REFRESH_CC])
        self.assertEqual(len(grid_to_live), len(set(grid_to_live)), "a CC is used twice")
        self.assertNotIn(config.NAV_MODE_CC, grid_to_live)
        self.assertTrue(all(0 <= cc <= 127 for cc in grid_to_live + [config.NAV_MODE_CC]))
        self.assertEqual(len(config.ENCODER_CCS), 16)
        self.assertEqual(len(config.ENCODER_PUSH_CCS), 16)
        self.assertEqual(sorted(config.EN16_ORDER), list(range(16)))

    def test_default_shortcut_follows_this_computer(self):
        """make_profiles.py without --os picks the Plug-in Edit shortcut of the computer it runs
        on (Ctrl+Alt+P on Windows, Cmd+Option+P elsewhere)."""
        generator = runpy.run_path(os.path.join(ROOT, "grid", "make_profiles.py"))
        expected = "windows" if sys.platform.startswith("win") else "mac"
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, "-I", os.path.join(ROOT, "grid", "make_profiles.py"), out],
                           check=True, stdout=subprocess.DEVNULL)
            with open(os.path.join(out, "Grid Ableton VSN1L.json")) as f:
                data = json.load(f)
        key = [e for e in data["configs"] if e["controlElementNumber"] == generator["PLUGIN_EDIT_KEY"]][0]
        press = [e for e in key["events"] if e["event"] == 3][0]["config"]
        self.assertIn(generator["plugin_windows_shortcut"](expected), press)

    @needs_lua
    def test_every_script_runs(self):
        """Every event of every element runs without a Lua error, on both modules and for
        both shortcut targets, before and after Live has sent its state."""
        live = started()
        in_plugins_mode_on_reverb(live)
        for target in ("mac", "windows"):
            for module, configs in profiles(target).items():
                sim = LuaSim(configs).setup()
                for pass_ in ("before Live", "after Live"):
                    if pass_ == "after Live":
                        feed(sim.step("Live"), live.sent)
                    for number in sorted(sim.events):
                        for event in sorted(sim.events[number]):
                            if event:
                                sim.step("%s %s %d/%d" % (pass_, module, number, event))
                                sim.event(number, event, button_value=127)
                sim.run()  # raises with Lua's error

    @needs_lua
    def test_every_cc_the_grid_sends_reaches_the_script(self):
        """Both ways: every CC a Grid control sends is one the script listens on, and every
        CC the script listens on is sent by some control."""
        live = started()
        sent = set()
        for module, configs in profiles().items():
            sim = LuaSim(configs).setup()
            for number in sorted(sim.events):
                for event in (2, 3, 7):  # turn, press, endless turn
                    sim.event(number, event, button_value=127)
            sent |= set(c["args"][2] for c in calls(sim.run(), "gms") if c["args"][1] == 176)
        listening = script_listens_on(live)
        self.assertEqual(sent - listening, set(), "the Grid sends CCs the script ignores")
        self.assertEqual(listening - sent, set(), "the script waits for CCs no control sends")

    @needs_lua
    def test_screen_fields_reach_the_vsn1_intact(self):
        """The SysEx the script sends, parsed by the VSN1's own Lua, gives back the same
        fields, in both modes, and the screen draws them inside its 320x240 pixels."""
        for mode in ("tracks", "plugins"):
            live = started()
            if mode == "plugins":
                in_plugins_mode_on_reverb(live)
            live.send(config.ENCODER_CCS[0], 100)  # something touched, for the footer
            live.settle()
            sim = feed(LuaSim(profiles()["vsn1"]).setup().step("Live"), live.sent)
            sim.step("draw").event(13, 8).read("S", "S").read("N", "N").read("V", "V")
            records = sim.run()
            got = values(records)
            for field, text in live.screen().items():
                if 10 <= field < 20:
                    self.assertEqual(got["N"][field - 10], text.split("|"), field)
                elif 20 <= field < 30:
                    self.assertEqual(got["V"][field - 20], text.split("|"), field)
                elif field != grid.F_EN16_COLORS:
                    self.assertEqual(got["S"][str(field)], text, field)
            draws = calls(records, step="draw")
            texts = [c["args"][0] for c in draws if c["fn"] == "ldt"]
            self.assertIn(live.screen()[grid.F_TRACK][:24], texts)
            self.assertIn(live.screen()[grid.F_TOUCHED].upper()[:20], " ".join(texts))
            if mode == "plugins":
                for row in range(4):
                    for name in live.screen()[grid.F_NAMES + row].split("|"):
                        if name:
                            self.assertIn(name[:9].upper(), texts)
            else:
                for k in range(4):
                    name = live.screen()[grid.F_MIXER + k].split("|")[2]
                    self.assertIn(name[:8].upper(), texts)
            self.assert_on_screen(draws)

    def assert_on_screen(self, draws):
        for c in draws:
            fn, args = c["fn"], c["args"]
            if fn in ("ldaf", "ldrf", "ldr", "ldrrf", "ldrr", "ldl"):
                xs, ys = args[0:4:2], args[1:4:2]
            elif fn in ("ldt", "ldpx"):
                xs, ys = [args[1 if fn == "ldt" else 0]], [args[2 if fn == "ldt" else 1]]
            elif fn == "ldpof":
                xs, ys = args[0], args[1]
            else:
                continue
            for x in xs:
                self.assertTrue(0 <= x < SCREEN_W, "%s x=%s" % (fn, x))
            for y in ys:
                self.assertTrue(0 <= y < SCREEN_H, "%s y=%s" % (fn, y))

    @needs_lua
    def test_vsn1_asks_for_everything_at_startup(self):
        records = LuaSim(profiles()["vsn1"]).setup().run()
        self.assertIn([config.CHANNEL, 176, config.REFRESH_CC, 127],
                      [c["args"] for c in calls(records, "gms")])

    @needs_lua
    def test_en16_column_colors(self):
        """Field 0x50 (column colors, 7 bits per component) repaints the EN16 in the colors the
        script means, halved and doubled back."""
        live = started()
        sim = feed(LuaSim(profiles()["en16"]).setup().step("Live"), live.sent)
        got = values(sim.read("Q", "Q").run())["Q"]
        expected = [[(c >> 1) * 2 for c in grid.led_color(rgb)] for rgb in live.surface._column_colors()]
        self.assertEqual(got, expected)

    @needs_lua
    def test_en16_leds_follow_what_the_script_says(self):
        """Push CC states (127 in use, 64 toggle, 32 toggle on at min, 0 empty) decoded by each
        encoder, and every value Live sends lands on the right encoder."""
        live = started()
        in_plugins_mode_on_reverb(live)
        sim = feed(LuaSim(profiles()["en16"]).setup().step("Live"), live.sent)
        sim.read("state", "(function() local t = {} for i = 0, 15 do "
                          "t[i + 1] = {E[i].on, E[i].tg or false, E[i].iv or false} end return t end)()")
        records = sim.run()
        state = values(records)["state"]
        slots = live.surface._banks[live.surface._bank_index()][1]
        for slot, param in enumerate(slots):
            element = live.surface._slot_elements[slot]
            kind = None if param is None else live.surface._toggle_kind(param)
            expected = [0 if param is None else 1, kind is not None, kind == "min"]
            self.assertEqual(state[element], expected, "slot %d (%s)" % (slot, param))
        last_value = {}
        for c in calls(records, "eva", step="Live"):
            last_value[c["el"]] = c["args"][0]
        for slot, param in enumerate(slots):
            if param is not None:
                self.assertEqual(last_value[live.surface._slot_elements[slot]], grid.value_midi(param))

    @needs_lua
    def test_rotation_both_sides_agree(self):
        """For each mounting: the EN16 reports its rotation (+4 at startup), the script maps
        each parameter slot to an element, and that element's own idea of its physical column
        (used for its LED color) is the column the slot belongs to."""
        for rotation in range(4):
            live = started()
            sim = LuaSim(profiles()["en16"], rotation=rotation).setup()
            first = [c["args"] for c in calls(sim.run(), "gms", el=0)]
            self.assertEqual(first, [[config.CHANNEL, 176, config.ROTATION_CC, rotation + 4]])
            live.send(config.ROTATION_CC, rotation + 4)
            live.settle()
            self.assertEqual(live.surface._rotation, rotation)
            # Live asks again: the first answer still says "restarted", the next one doesn't.
            sim.step("ask").midi(config.ROTATION_CC, 127).step("ask again").midi(config.ROTATION_CC, 127)
            sim.read("k", "(function() local t = {} for i = 0, 15 do t[i + 1] = E[i].k end return t end)()")
            records = sim.run()
            answers = [c["args"][3] for c in calls(records, "gms", el=0) if c["step"].startswith("ask")]
            self.assertEqual(answers, [rotation + 4, rotation])
            for answer in answers:
                live.send(config.ROTATION_CC, answer)
                live.settle()
            self.assertEqual(live.surface._rotation, rotation)
            columns = values(records)["k"]
            for slot, element in enumerate(live.surface._slot_elements):
                self.assertEqual(columns[element], config.EN16_ORDER[slot] % 4,
                                 "rotation %d, slot %d on element %d" % (rotation, slot, element))

    @needs_lua
    def test_vsn1_key_leds_and_plugin_window_key(self):
        """Key LEDs light from the CC states the script sends; in Plugins mode on a Live that
        can't open plugin windows (NAV_MODE_CC = 100) key 7 types the shortcut instead of
        sending its CC."""
        generator_modifiers = {"mac": (8, 4), "windows": (1, 4)}
        for target, modifiers in generator_modifiers.items():
            live = started()
            live.press(config.PLAY_CC)
            live.press(config.ROW2_CCS[3])
            live.settle()
            self.assertEqual(live.cc(config.NAV_MODE_CC), 100)
            sim = feed(LuaSim(profiles(target)["vsn1"]).setup().step("Live"), live.sent)
            sim.step("press 7").event(6, 3, button_value=127)
            sim.step("release 7").event(6, 3, button_value=0)
            sim.step("Live can").midi(config.NAV_MODE_CC, 127).step("press 7 again").event(6, 3, button_value=127)
            records = sim.run()
            play = [c["args"] for c in calls(records, "glp", el=0, step="Live")]
            self.assertEqual(play[-1], [1, 255])
            typed = calls(records, "gks", step="press 7")
            self.assertEqual(len(typed), 1)
            args = typed[0]["args"]
            self.assertEqual((args[3], args[6]), modifiers, target)
            self.assertEqual(calls(records, "gms", step="press 7"), [])
            self.assertEqual(calls(records, step="release 7", fn="gks"), [])
            self.assertEqual([c["args"][2] for c in calls(records, "gms", step="press 7 again")],
                             [config.ROW2_CCS[2]])


if __name__ == "__main__":
    unittest.main()
