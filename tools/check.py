"""Checks that run without Live or the Grid hardware (see AGENTS.md, section 8).

1. Every Python file compiles.
2. The Grid profiles generate (mac and windows), which also checks the 909-character limit
   per event script.
3. Every generated Lua script parses (needs `luac` from Lua 5.4 on the PATH; skipped with a
   warning when it is missing).
4. The tests in tests/: the Remote Script with fake Live objects, the contract between the
   Python and the Lua sides, and the VSN1 screenshots pixel for pixel (the last two need lua,
   the screenshots also a C compiler; skipped without them).

Usage: python3 tools/check.py
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import glob
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def compile_python():
    files = (glob.glob(os.path.join(ROOT, "remote_script", "*", "*.py"))
             + glob.glob(os.path.join(ROOT, "grid", "*.py"))
             + glob.glob(os.path.join(ROOT, "tests", "*.py"))
             + glob.glob(os.path.join(ROOT, "tools", "**", "*.py"), recursive=True))
    for path in files:
        # cfile in a temporary folder: no __pycache__ left in the project.
        with tempfile.TemporaryDirectory() as tmp:
            py_compile.compile(path, cfile=os.path.join(tmp, "x.pyc"), doraise=True)
    print("ok   %d Python files compile" % len(files))


def generate_profiles(out, target):
    subprocess.run([sys.executable, "-I", os.path.join(ROOT, "grid", "make_profiles.py"),
                    out, "--os", target], check=True, stdout=subprocess.DEVNULL)
    profiles = glob.glob(os.path.join(out, "*.json"))
    print("ok   %d profiles generated for %s" % (len(profiles), target))
    return profiles


def check_lua(profiles, tmp):
    luac = shutil.which("luac") or shutil.which("luac5.4")
    if luac is None:
        print("skip Lua syntax: no luac on the PATH (install Lua 5.4)")
        return
    count = 0
    failed = False
    for path in profiles:
        with open(path) as f:
            data = json.load(f)
        for element in data["configs"]:
            for event in element["events"]:
                script = os.path.join(tmp, "event.lua")
                with open(script, "w") as f:
                    f.write(event["config"])
                result = subprocess.run([luac, "-p", script], capture_output=True, text=True)
                count += 1
                if result.returncode:
                    failed = True
                    print("FAIL %s element %d event %d: %s" % (
                        os.path.basename(path), element["controlElementNumber"], event["event"],
                        result.stderr.strip()))
    if failed:
        raise SystemExit(1)
    print("ok   %d Lua event scripts parse" % count)


def run_tests():
    sys.stdout.flush()  # the runner writes to stderr: keep the lines above in order
    suite = unittest.TestLoader().discover(os.path.join(ROOT, "tests"), top_level_dir=os.path.join(ROOT, "tests"))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    skipped = len(result.skipped)
    print("ok   %d tests pass%s" % (result.testsRun - skipped,
                                   " (%d skipped, see above)" % skipped if skipped else ""))


def main():
    sys.dont_write_bytecode = True  # no __pycache__ in the project
    compile_python()
    with tempfile.TemporaryDirectory() as tmp:
        for target in ("mac", "windows"):
            out = os.path.join(tmp, target)
            os.mkdir(out)
            check_lua(generate_profiles(out, target), tmp)
    run_tests()
    print("All checks passed. Behaviour on real hardware still needs testing.")


if __name__ == "__main__":
    main()
