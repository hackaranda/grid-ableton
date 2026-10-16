# Grid Ableton - Ableton Live Remote Script for Intech Grid (EN16 + VSN1)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import absolute_import

import importlib

from . import banks, config
from . import GridAbleton as grid_ableton


def create_instance(c_instance):
    # Live imports this package once, at startup. Reloading the modules here means that
    # choosing the control surface again in Preferences (None, then Grid_Ableton) picks up a
    # new deploy without restarting Live. Order matters: GridAbleton imports the other two.
    # Changes to this file itself still need a restart.
    for module in (config, banks, grid_ableton):
        importlib.reload(module)
    return grid_ableton.GridAbleton(c_instance)
