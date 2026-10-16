"""Checks that run without Live or the Grid hardware (see AGENTS.md, section 8).

1. Every Python file compiles.
2. The Grid profiles generate (mac and windows), which also checks the 909-character limit
   per event script.
3. Every generated Lua script parses (needs `luac` from Lua 5.4 on the PATH; skipped with a
   warning when it is missing).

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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def compile_python():
    files = (glob.glob(os.path.join(ROOT, "remote_script", "*", "*.py"))
             + glob.glob(os.path.join(ROOT, "grid", "*.py"))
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


def main():
    compile_python()
    with tempfile.TemporaryDirectory() as tmp:
        for target in ("mac", "windows"):
            out = os.path.join(tmp, target)
            os.mkdir(out)
            check_lua(generate_profiles(out, target), tmp)
    print("All checks passed. Behaviour on real hardware still needs testing.")


if __name__ == "__main__":
    main()
