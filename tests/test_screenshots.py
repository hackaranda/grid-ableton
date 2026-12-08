"""The VSN1 screen, pixel for pixel: every image in docs/images/ is rendered again (from the
profile's real Lua and the firmware's own drawing code, see tools/screenshots/) and compared
with the committed one. A change to the screen that was not meant fails here; a change that was
meant needs `python3 tools/screenshots/make_screenshots.py` and the new images committed.

Needs lua, a C compiler and, the first time, git and network access (it fetches grid-fw into
tools/screenshots/.cache/). Skipped without lua or a C compiler.
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import os
import shutil
import sys
import tempfile
import unittest

from fakes import load_remote_script
from lua_sim import LUA

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(ROOT, "docs", "images")
sys.path.insert(0, os.path.join(ROOT, "tools", "screenshots"))
import make_screenshots  # noqa: E402

COMPILER = shutil.which(os.environ.get("CC", "cc"))


@unittest.skipIf(LUA is None or COMPILER is None, "needs lua and a C compiler on the PATH")
class Screenshots(unittest.TestCase):

    def test_images_match_docs(self):
        images = make_screenshots.scenes(make_screenshots.build_renderer(), load_remote_script())
        names = sorted(name for name, _rows, _scale in images)
        committed = sorted(n for n in os.listdir(IMAGES) if n.endswith(".png"))
        self.assertEqual(names, committed, "docs/images/ and the screenshot scenes differ")
        changed = []
        out = os.path.join(tempfile.gettempdir(), "grid-ableton-screenshots")
        for name, rows, scale in images:
            if make_screenshots.png_pixels(rows, scale) != make_screenshots.read_png(os.path.join(IMAGES, name)):
                changed.append(name)
                os.makedirs(out, exist_ok=True)
                make_screenshots.write_png(os.path.join(out, name), rows, scale)
        self.assertEqual(changed, [], "these renders differ from docs/images/ (new ones in %s); if "
                         "the change is meant, run tools/screenshots/make_screenshots.py" % out)


if __name__ == "__main__":
    unittest.main()
