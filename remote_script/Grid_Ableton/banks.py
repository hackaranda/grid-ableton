# Grid Ableton - curated banks per plugin
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Key: part of the plugin name as Live shows it (case-insensitive).
# Value: list of banks. Each bank = (name, [up to 16 parameter names]).
#   - Names are matched exactly first, then as a unique substring ("Cutoff" finds
#     "Filter 1 Cutoff" if no other parameter contains "Cutoff").
#   - None leaves that encoder empty.
#   - Encoder order is by columns, like Live's device view: column 1 (left) = 1-4 top to
#     bottom, column 2 = 5-8, column 3 = 9-12, column 4 = 13-16 (see EN16_ORDER in config.py).
#
# Empty on purpose for now: load each plugin in Live first so the script saves its real
# parameter names to dumps/, then build the banks from those names.
# Until then every plugin works with pages of 16 parameters in order.
#
# Format example:
#
# BANKS = {
#     "Pigments": [
#         ("Engine 1", ["Engine 1 Volume", "Engine 1 Coarse", "Engine 1 Fine", None, ...]),
#         ("Filters",  ["Filter 1 Cutoff", "Filter 1 Resonance", ...]),
#     ],
# }

BANKS = {}
