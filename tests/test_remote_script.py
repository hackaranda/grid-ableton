"""The Remote Script on its own, with fake Live objects (tests/fakes.py): its helper functions,
then its behaviour as the Grid sees it (MIDI in, MIDI and SysEx out)."""
# SPDX-License-Identifier: GPL-3.0-or-later
import types
import unittest
from unittest import mock

from fakes import (Device, FakeLive, Param, Song, Track, demo_song, load_remote_script)

grid = load_remote_script()
config = grid.config
ORDER = config.EN16_ORDER


def element_cc(slot, rotation=0):
    """The CC the EN16 encoder holding this parameter slot sends when turned."""
    return config.ENCODER_CCS[grid.element_at(ORDER[slot], rotation)]


def push_cc(slot, rotation=0):
    return config.ENCODER_PUSH_CCS[grid.element_at(ORDER[slot], rotation)]


def started(song=None, application=None):
    live = FakeLive(song or demo_song(), application)
    live.start()
    live.settle()
    return live


# ---------------- helper functions ----------------

class Helpers(unittest.TestCase):

    def test_relative_delta(self):
        self.assertEqual(grid.relative_delta(1, "twos_complement"), 1)
        self.assertEqual(grid.relative_delta(127, "twos_complement"), -1)
        self.assertEqual(grid.relative_delta(65, "binary_offset"), 1)
        self.assertEqual(grid.relative_delta(63, "binary_offset"), -1)
        self.assertEqual(grid.relative_delta(100, "absolute"), 0)

    def test_find_parameter(self):
        params = [Param("Filter 1 Cutoff"), Param("Filter 2 Cutoff"), Param("Resonance"),
                  Param("Drive")]
        self.assertIs(grid.find_parameter(params, "Drive"), params[3])
        self.assertIs(grid.find_parameter(params, "resonance"), params[2])
        self.assertIs(grid.find_parameter(params, "Reso"), params[2])
        self.assertIsNone(grid.find_parameter(params, "Cutoff"))  # two matches: ambiguous
        self.assertIsNone(grid.find_parameter(params, "Missing"))

    def test_ascii_text(self):
        self.assertEqual(grid.ascii_text("Café Ünder", 30), "Cafe Under")
        self.assertEqual(grid.ascii_text("  a|b  ", 30), "ab")
        self.assertEqual(grid.ascii_text("ab cd", 3), "ab")       # no space left at the cut
        self.assertEqual(grid.ascii_text("Drums 😀", 30), "Drums")
        self.assertEqual(grid.ascii_text(None, 5), "")

    def test_pad(self):
        self.assertEqual(grid.pad([1, 2]), [1, 2] + [None] * 14)
        self.assertEqual(len(grid.pad(range(20))), 16)

    def test_build_banks_without_device(self):
        self.assertEqual(grid.build_banks(None)[0][0], "No device")

    def test_build_banks_pages_of_16_without_device_on(self):
        params = [Param("P%d" % i) for i in range(20)]
        banks = grid.build_banks(Device("Synth", params))
        self.assertEqual([name for name, _slots, _labels in banks], ["", ""])
        self.assertEqual(banks[0][1], params[:16])
        self.assertEqual(banks[1][1], params[16:] + [None] * 12)

    def test_build_banks_no_parameters(self):
        self.assertEqual(grid.build_banks(Device("Pigments", []))[0][0], "No parameters")

    def test_curated_banks_then_the_rest(self):
        params = [Param("Cutoff"), Param("Resonance"), Param("Drive"), Param("Mix")]
        spec = {"synth": [("Filter", ["Cutoff", None, "Reso"])]}
        with mock.patch.object(grid, "BANKS", spec):
            banks = grid.build_banks(Device("My Synth", params))
            self.assertEqual(banks[0][0], "Filter")
            self.assertEqual(banks[0][1][:3], [params[0], None, params[1]])
            self.assertEqual(banks[1][1][:2], [params[2], params[3]])
            with mock.patch.object(config, "APPEND_REMAINING", False):
                self.assertEqual(len(grid.build_banks(Device("My Synth", params))), 1)

    def test_mixer_window(self):
        tracks = list(range(10))
        self.assertEqual(grid.mixer_window(tracks, 5), [4, 5, 6, 7])
        self.assertEqual(grid.mixer_window(tracks, 9), [8, 9])
        self.assertEqual(grid.mixer_window(tracks, -1), [0, 1, 2, 3])

    def test_build_mixer_banks(self):
        song = demo_song()
        tracks = song.all_tracks()
        banks = grid.build_mixer_banks(tracks, 0, song.return_tracks)
        self.assertEqual([b[0] for b in banks], ["Sends A-B", "Sends C"])
        _name, slots, labels = banks[0]
        drums = tracks[0].mixer_device
        # Down the columns: send, send, pan, volume of the first track, then the next track.
        self.assertEqual(slots[:4], [drums.sends[0], drums.sends[1], drums.panning, drums.volume])
        self.assertEqual(labels[:4], ["A-Reverb", "B-Delay", "Pan", "Drums"])
        self.assertEqual([label.long for label in labels[:4]], ["Send A", "Send B", "Pan", "Volume"])
        _name, slots, labels = banks[1]
        self.assertEqual(slots[:2], [drums.sends[2], None])

    def test_mixer_without_returns(self):
        song = Song([Track("Solo", 0x123456, sends=())])
        banks = grid.build_mixer_banks(song.all_tracks(), 0, [])
        self.assertEqual(banks[0][0], "No sends")
        self.assertEqual(banks[0][1][:2], [None, None])

    def test_element_at_turns_the_grid(self):
        for rotation in range(4):
            elements = [grid.element_at(p, rotation) for p in range(16)]
            self.assertEqual(sorted(elements), list(range(16)))  # every encoder, once
        self.assertEqual([grid.element_at(p, 0) for p in range(16)], list(range(16)))
        self.assertEqual(grid.element_at(0, 1), 12)
        self.assertEqual(grid.element_at(0, 2), 15)
        for p in range(16):
            self.assertEqual(grid.element_at(p, 4), grid.element_at(p, 0))
            self.assertEqual(grid.element_at(grid.element_at(p, 1), 3), p)

    def test_toggle_detection(self):
        self.assertTrue(grid.is_toggle(Param("Freeze", items=["Off", "On"])))
        self.assertFalse(grid.is_toggle(Param("Mode", items=["A", "B", "C"])))
        self.assertTrue(grid.is_toggle(Param("Bypass", texts=["On", "On", "On", "On", "Off"])))
        self.assertTrue(grid.is_toggle(Param("Sync", texts=["Free", "Free", "Sync", "Sync", "Sync"])))
        self.assertFalse(grid.is_toggle(Param("Cutoff")))
        self.assertFalse(grid.is_toggle(Param("Fixed", low=1.0, high=1.0)))
        broken = Param("Broken")
        broken.str_for_value = mock.Mock(side_effect=RuntimeError)
        self.assertFalse(grid.is_toggle(broken))
        self.assertTrue(grid.toggle_inverted(Param("Bypass", texts=["On", "On", "On", "On", "Off"])))
        self.assertFalse(grid.toggle_inverted(Param("Freeze", items=["Off", "On"])))

    def test_colors(self):
        self.assertEqual(grid.color3(types.SimpleNamespace(color=0xFF5F57)), "F55")
        self.assertEqual(grid.color3(object()), "888")
        self.assertEqual(grid.track_hex(types.SimpleNamespace(color=0x0A0B0C)), "0A0B0C")
        self.assertEqual(grid.track_hex(object()), "808080")
        self.assertEqual(grid.led_color((10, 20, 30)), (10, 20, 30))  # no correction by default
        with mock.patch.object(config, "LED_GAMMA", 2.0):
            self.assertEqual(max(grid.led_color((100, 50, 25))), 255)
            self.assertEqual(grid.led_color((0, 0, 0)), (0, 0, 0))

    def test_values(self):
        p = Param("Pan", 0.0, -1.0, 1.0)
        self.assertEqual(grid.normalized(p), 0.5)
        self.assertEqual(grid.value_percent(p), 50)
        self.assertEqual(grid.value_midi(p), 64)
        self.assertEqual(grid.normalized(Param("Fixed", 1.0, 1.0, 1.0)), 0.0)

    def test_device_is_on(self):
        self.assertTrue(grid.device_is_on(Device("A", [], on=True)))
        self.assertFalse(grid.device_is_on(Device("A", [], on=False)))
        self.assertTrue(grid.device_is_on(types.SimpleNamespace(parameters=[], is_active=True)))


# ---------------- behaviour ----------------

class Startup(unittest.TestCase):

    def test_loads_in_tracks_mode_and_asks_for_the_rotation(self):
        live = started()
        self.assertIn("Grid Ableton: loaded", live.log)
        self.assertEqual(live.cc(config.ROTATION_CC), 127)
        self.assertEqual(live.cc(config.NAV_MODE_CC), 0)
        screen = live.screen()
        self.assertEqual(screen[grid.F_MODE], "TRACKS")
        self.assertEqual(screen[grid.F_TRACK], "Drums")
        self.assertEqual(screen[grid.F_SUBTITLE], "MIXER   SENDS A-B")
        self.assertEqual(screen[grid.F_PAGE], "1/2")
        self.assertEqual(screen[grid.F_TRANSPORT], "000")

    def test_logs_that_this_live_cannot_open_plugin_windows(self):
        live = started()
        self.assertTrue(any("is_editor_open) NOT available" in line for line in live.log))

    def test_sends_every_encoder_value_when_mapping(self):
        live = started()
        drums = live.song.visible_tracks[0]
        # Drums volume (slot 3) is at 0.80: the EN16 must start from it, not from 0.
        self.assertEqual(live.cc(element_cc(3)), grid.value_midi(drums.mixer_device.volume))


class Modes(unittest.TestCase):

    def test_key_8_switches_modes(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        live.settle()
        self.assertEqual(live.screen()[grid.F_MODE], "PLUGIN")
        self.assertEqual(live.screen()[grid.F_SUBTITLE], "Synth")
        self.assertIn("Detail/DeviceChain", live.application.view.shown)
        # A plugin this Live can't open: the Grid's key 7 types the shortcut instead.
        self.assertEqual(live.cc(config.NAV_MODE_CC), 100)
        live.press(config.ROW2_CCS[3])
        live.settle()
        self.assertEqual(live.screen()[grid.F_MODE], "TRACKS")
        self.assertEqual(live.cc(config.NAV_MODE_CC), 0)

    def test_each_mode_sends_only_its_own_fields(self):
        live = started()
        self.assertIn(grid.F_MIXER, live.screen())
        self.assertNotIn(grid.F_NAMES, live.screen())
        live.sent = []
        live.press(config.ROW2_CCS[3])
        live.settle()
        fields = set(field for field, _text in live.sysex())
        self.assertIn(grid.F_NAMES, fields)
        self.assertFalse(fields & set(range(grid.F_MIXER, grid.F_MIXER + 4)))

    def test_plugin_window_key_on_a_live_that_can_open_it(self):
        song = Song([Track("Keys", 0x123456, [Device("Synth", [Param("A")], editor=False)])])
        live = started(song)
        live.press(config.ROW2_CCS[3])
        live.settle()
        self.assertEqual(live.cc(config.NAV_MODE_CC), 127)
        live.press(config.ROW2_CCS[2])
        live.settle()
        self.assertTrue(song.visible_tracks[0].devices[0].is_editor_open)
        self.assertEqual(live.cc(config.ROW2_CCS[2]), 127)


class Navigation(unittest.TestCase):

    def test_track_buttons_wrap_around(self):
        live = started()
        song = live.song
        live.press(config.PREV_ITEM_CC)
        live.settle()
        self.assertIs(song.view.selected_track, song.master_track)
        live.press(config.NEXT_ITEM_CC)
        live.settle()
        self.assertIs(song.view.selected_track, song.visible_tracks[0])
        self.assertEqual(live.cc(config.PREV_ITEM_CC), 127)

    def test_mixer_follows_the_selected_track(self):
        live = started()
        for _ in range(4):
            live.press(config.NEXT_ITEM_CC)
            live.settle()
        screen = live.screen()
        self.assertEqual(screen[grid.F_TRACK], "Pads")
        self.assertTrue(screen[grid.F_MIXER].startswith("@|3DC95A|Pads|"))
        self.assertIn("|A-Reverb|", screen[grid.F_MIXER + 2])

    def test_send_pages_stop_at_the_ends(self):
        live = started()
        self.assertEqual((live.cc(config.PREV_BANK_CC), live.cc(config.NEXT_BANK_CC)), (0, 127))
        live.press(config.NEXT_BANK_CC)
        live.settle()
        screen = live.screen()
        self.assertEqual(screen[grid.F_SUBTITLE], "MIXER   SENDS C")
        self.assertEqual(screen[grid.F_PAGE], "2/2")
        self.assertEqual(screen[grid.F_MIXER].split("|")[3:5], ["C10", ""])
        self.assertEqual((live.cc(config.PREV_BANK_CC), live.cc(config.NEXT_BANK_CC)), (127, 0))
        live.press(config.NEXT_BANK_CC)
        live.settle()
        self.assertEqual(live.screen()[grid.F_PAGE], "2/2")

    def test_plugin_buttons_move_between_devices_and_remember_pages(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        live.settle()
        live.press(config.NEXT_BANK_CC)
        live.settle()
        self.assertEqual(live.screen()[grid.F_PAGE], "2/2")
        live.press(config.NEXT_ITEM_CC)
        live.settle()
        self.assertEqual(live.screen()[grid.F_SUBTITLE], "Reverb")
        self.assertEqual(live.screen()[grid.F_PAGE], "")
        self.assertEqual(live.screen()[grid.F_DEVICES], "1:11")
        live.press(config.NEXT_ITEM_CC)  # wraps around to the first device
        live.settle()
        self.assertEqual(live.screen()[grid.F_SUBTITLE], "Synth")
        self.assertEqual(live.screen()[grid.F_PAGE], "2/2")

    def test_plugin_without_parameters(self):
        live = started()
        live.press(config.NEXT_ITEM_CC)  # Bass, whose only device exposes nothing
        live.settle()
        live.press(config.ROW2_CCS[3])
        live.settle()
        self.assertEqual(live.screen()[grid.F_SUBTITLE], "Pigments - No parameters")
        for cc in config.ENCODER_PUSH_CCS:
            self.assertEqual(live.cc(cc), 0)


class Encoders(unittest.TestCase):

    def test_turning_shows_the_touched_control(self):
        live = started()
        live.send(element_cc(3), 127)  # Drums volume, through Live's MIDI map
        live.settle()
        drums = live.song.visible_tracks[0]
        self.assertEqual(drums.mixer_device.volume.value, 1.0)
        screen = live.screen()
        self.assertEqual(screen[grid.F_TOUCHED], "Volume")
        self.assertEqual(screen[grid.F_TOUCHED_CELL], "%d" % (ORDER[3] + 1))
        self.assertEqual(screen[grid.F_TOUCHED_COLOR], "FF5F57")

    def test_rotation_remaps_the_encoders(self):
        live = started()
        live.send(config.ROTATION_CC, 1)
        live.settle()
        self.assertTrue(any("rotation 90 degrees, remapping" in line for line in live.log))
        live.send(element_cc(3, rotation=1), 0)
        live.settle()
        self.assertEqual(live.song.visible_tracks[0].mixer_device.volume.value, 0.0)

    def test_restart_report_keeps_a_known_rotation(self):
        live = started()
        live.send(config.ROTATION_CC, 2)
        live.settle()
        live.send(config.ROTATION_CC, 4)  # restarted, says 0 before it knows its rotation
        live.settle()
        self.assertEqual(live.surface._rotation, 2)

    def test_pressing_resets_to_default(self):
        live = started()
        volume = live.song.visible_tracks[0].mixer_device.volume
        live.press(push_cc(3))
        self.assertEqual(volume.value, volume.default_value)

    def test_toggles_light_and_switch(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        live.press(config.NEXT_ITEM_CC)  # Reverb: Decay, Freeze On, Bypass (on at min), Sync
        live.settle()
        states = [live.cc(push_cc(slot)) for slot in range(5)]
        self.assertEqual(states, [127, 64, 32, 64, 0])
        self.assertEqual(live.screen()[grid.F_VALUES + 1].split("|")[0], "OFF")  # Freeze
        reverb = live.song.visible_tracks[0].devices[1]
        live.press(push_cc(1))
        live.settle()
        self.assertEqual(reverb.parameters[2].value, 1)
        self.assertEqual(live.screen()[grid.F_VALUES + 1].split("|")[0], "ON")
        # Bypass is on at its minimum: pressing switches it off.
        self.assertEqual(live.screen()[grid.F_VALUES + 2].split("|")[0], "ON")
        live.press(push_cc(2))
        live.settle()
        self.assertEqual(live.screen()[grid.F_VALUES + 2].split("|")[0], "OFF")

    def test_empty_encoders_are_released(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        live.press(config.NEXT_ITEM_CC)
        live.settle()
        live.send(element_cc(10), 100)  # no parameter there: reaches the script, unmapped
        self.assertEqual(live.unhandled[-1][1:], (element_cc(10), 100))


class Keys(unittest.TestCase):

    def test_transport(self):
        live = started()
        song = live.song
        for cc in (config.PLAY_CC, config.RECORD_CC, config.LOOP_CC):
            live.press(cc)
        live.settle()
        self.assertTrue(song.is_playing and song.record_mode and song.loop)
        self.assertEqual(live.screen()[grid.F_TRANSPORT], "111")
        self.assertEqual([live.cc(cc) for cc in (config.PLAY_CC, config.RECORD_CC, config.LOOP_CC)],
                         [127, 127, 127])
        live.press(config.PLAY_CC)
        live.settle()
        self.assertFalse(song.is_playing)

    def test_session_arrangement_key(self):
        live = started()
        self.assertEqual(live.cc(config.VIEW_CC), 127)
        live.press(config.VIEW_CC)
        live.settle()
        self.assertEqual(live.application.view.main, "Arranger")
        self.assertEqual(live.cc(config.VIEW_CC), 0)

    def test_track_keys(self):
        live = started()
        drums = live.song.visible_tracks[0]
        activator, solo, arm, _nav = config.ROW2_CCS
        self.assertEqual(live.cc(activator), 127)
        for cc in (activator, solo, arm):
            live.press(cc)
        live.settle()
        self.assertEqual((drums.mute, drums.solo, drums.arm), (True, True, True))
        self.assertEqual([live.cc(cc) for cc in (activator, solo, arm)], [0, 127, 127])
        self.assertTrue(live.screen()[grid.F_MIXER].startswith("@MSR|"))

    def test_master_and_returns_are_left_alone(self):
        live = started()
        song = live.song
        live.press(config.PREV_ITEM_CC)  # wraps to the master
        live.settle()
        for cc in config.ROW2_CCS[:3]:
            live.press(cc)
        live.press(config.PREV_ITEM_CC)  # last return track: can't be armed
        live.settle()
        live.press(config.ROW2_CCS[2])
        self.assertFalse(song.return_tracks[-1].arm)
        self.assertEqual(live.surface._display_error_logged, False)

    def test_device_keys(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        live.settle()
        synth = live.song.visible_tracks[0].devices[0]
        live.press(config.ROW2_CCS[0])
        live.press(config.ROW2_CCS[1])
        live.settle()
        self.assertEqual(synth.parameters[0].value, 0.0)
        self.assertTrue(synth.view.is_collapsed)
        self.assertEqual([live.cc(cc) for cc in config.ROW2_CCS[:2]], [0, 0])
        self.assertEqual(live.screen()[grid.F_DEVICES], "0:01")


class Jog(unittest.TestCase):

    def turn(self, live, clicks):
        for _ in range(abs(clicks)):
            live.send(config.JOG_CC, 65 if clicks > 0 else 63)

    def test_turning_moves_by_half_bars_or_16ths_held(self):
        live = started()
        song = live.song
        self.turn(live, 3)
        self.assertEqual(song.current_song_time, 6.0)
        self.turn(live, -4)
        self.assertEqual(song.current_song_time, 0.0)
        live.send(config.JOG_PUSH_CC, 127)
        self.turn(live, 3)
        live.send(config.JOG_PUSH_CC, 0)
        self.assertEqual(song.current_song_time, 0.75)
        self.assertEqual(song.cue_points, [])  # a turn while held is not a tap

    def test_tap_sets_a_play_mark_that_every_stop_returns_to(self):
        live = started()
        song = live.song
        self.turn(live, 2)
        live.press(config.JOG_PUSH_CC)
        live.settle()
        self.assertEqual([(c.time, c.name) for c in song.cue_points], [(4.0, "PLAY")])
        live.press(config.PLAY_CC)
        song.current_song_time = 13.0
        live.press(config.PLAY_CC)
        live.settle()
        self.assertEqual(song.current_song_time, 4.0)

    def test_holding_still_deletes_every_locator(self):
        live = started()
        song = live.song
        self.turn(live, 2)
        live.press(config.JOG_PUSH_CC)
        live.settle()
        clock = [1000.0]
        with mock.patch.object(grid, "time", types.SimpleNamespace(time=lambda: clock[0])):
            live.send(config.JOG_PUSH_CC, 127)
            clock[0] += config.JOG_CLEAR_SECONDS + 0.1
            live.tick()
            live.send(config.JOG_PUSH_CC, 0)
        self.assertEqual(song.cue_points, [])
        self.assertIsNone(live.surface._play_mark)


class Screen(unittest.TestCase):

    def test_at_most_a_few_sysex_per_tick(self):
        live = started()
        live.press(config.ROW2_CCS[3])
        for _ in range(20):
            live.sent = []
            live.tick()
            self.assertLessEqual(len(live.sysex()), grid.MAX_SYSEX_PER_TICK)

    def test_keepalive_resends_one_unchanged_field_now_and_then(self):
        live = started()
        state = live.screen()
        live.sent = []
        live.tick(10 * config.KEEPALIVE_TICKS)
        resent = live.sysex()
        self.assertEqual(len(resent), 10)
        for field, text in resent:
            self.assertEqual(state[field], text)

    def test_vsn1_refresh_request_resends_everything(self):
        live = started()
        state = live.screen()
        live.sent = []
        live.send(config.REFRESH_CC, 127)
        live.settle()
        self.assertEqual(live.screen(), state)
        self.assertEqual(set(f for f, _t in live.sysex()), set(state))
        self.assertEqual(live.cc(config.ROTATION_CC), 127)

    def test_sysex_stays_7_bit_and_fits_the_grid_buffer(self):
        devices = [Device("Dév %d" % i, [Param("Ünïcode 😀 %d" % i)]) for i in range(250)]
        tracks = [Track("Track — ñ %d 😀" % i, 0x10101 * i, devices if i == 0 else [])
                  for i in range(100)]
        live = started(Song(tracks))
        for nav in range(2):
            live.press(config.ROW2_CCS[3])
            live.settle()
            for message in live.sent:
                if message[0] != 0xF0:
                    continue
                self.assertEqual(message[-1], 0xF7)
                self.assertLess(len(message), 256)
                self.assertTrue(all(b < 0x80 for b in message[1:-1]), message)
        screen = live.screen()
        self.assertEqual(len(screen[grid.F_TRACKS]), len("0:") + 3 * grid.MAX_STRIP_TRACKS)
        self.assertEqual(len(screen[grid.F_DEVICES]), len("0:") + grid.MAX_STRIP_DEVICES)
        self.assertLessEqual(len(screen[grid.F_TRACK]), grid.LEN_TRACK)
        self.assertFalse(live.surface._display_error_logged)


if __name__ == "__main__":
    unittest.main()
