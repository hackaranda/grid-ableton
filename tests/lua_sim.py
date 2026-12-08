"""Runs the generated Grid profiles' Lua in desktop Lua, with a mock of the Grid API.

The mock records every call to the Grid API (LEDs, MIDI out, drawing...) with its arguments,
and answers the few calls that return something (ind, bva, gmr...). A scenario is a list of
steps: element setups, events, incoming MIDI or SysEx, and values to read back. run() returns
what happened as dicts.

Unknown fields of an element are nil, as on the Grid: the mock only knows the API names the
profiles use (API below). A script calling a new API function fails with "attempt to call a
nil value": add the name to API.
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import runpy
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LUA = shutil.which("lua") or shutil.which("lua5.4") or shutil.which("lua5.5")

# Grid API functions the profiles call on an element (self:name(...)).
API = ("gmrr glc glp gms gks eva bva gmr ind emo ev0 emi ema ese bmo bmi bma epmo epv0 epmi "
       "epma epse ldaf ldrf ldr ldrrf ldrr ldl ldpx ldpof ldt ldsw ldft").split()

PRELUDE = r"""
local function ser(v, depth)
  depth = depth or 0
  local t = type(v)
  if t == "nil" then return "null"
  elseif t == "boolean" then return tostring(v)
  elseif t == "number" then
    if math.type(v) == "integer" then return string.format("%d", v) end
    return string.format("%.17g", v)
  elseif t == "string" then
    return '"' .. v:gsub('[%c"\\]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
  elseif t == "table" then
    if depth > 6 then return '"<deep>"' end
    local n = #v
    local keys = 0
    for _ in pairs(v) do keys = keys + 1 end
    local parts = {}
    if keys == n then
      for i = 1, n do parts[i] = ser(v[i], depth + 1) end
      return "[" .. table.concat(parts, ",") .. "]"
    end
    for k, x in pairs(v) do
      if type(x) ~= "function" then parts[#parts + 1] = ser(tostring(k)) .. ":" .. ser(x, depth + 1) end
    end
    return "{" .. table.concat(parts, ",") .. "}"
  end
  return '"<' .. t .. '>"'
end
local STEP = ""
local function emit(record) record.step = STEP io.write(ser(record), "\n") end
function step(name) STEP = name end
function record_value(name, v) emit({value = v, name = name}) end

ROTATION = 0   -- what gmr() answers
BVA = {}       -- button value per element, what bva() answers
EVA = {}       -- encoder value per element
local RET = {
  ind = function(i) return i end,
  bva = function(i) return BVA[i] or 0 end,
  gmr = function(i) return ROTATION end,
  eva = function(i, v) if v ~= nil then EVA[i] = v end return EVA[i] or 0 end,
}
local API = {}
for name in ("__API__"):gmatch("%S+") do API[name] = true end
function element(i)
  return setmetatable({}, {__index = function(t, k)
    if not API[k] then return nil end
    return function(self, ...)
      emit({el = i, fn = k, args = {...}})
      local r = RET[k]
      if r then return r(i, ...) end
    end
  end})
end
local function global(name, f) _G[name] = function(...) emit({el = "global", fn = name, args = {...}}) if f then return f(...) end end end
global("gmr", function() return ROTATION end)
global("glsb") global("gpl") global("gks") global("gpn", function() return 0 end)
print = function(...) emit({el = "global", fn = "print", args = {...}}) end
E = {}
ele = E
function run(code, self) assert(load("local self = ...\n" .. code))(self) end
function broadcast_midi(d)
  for _, i in ipairs(ORDER) do local e = E[i] if rawget(e, "midirx_cb") then e.midirx_cb(e, nil, d) end end
end
function broadcast_sysex(hex)
  for _, i in ipairs(ORDER) do local e = E[i] if rawget(e, "sysexrx_cb") then e.sysexrx_cb(e, nil, hex) end end
end
""".replace("__API__", " ".join(API))


def lua_string(text):
    level = "=" * 4
    assert "]" + level + "]" not in text
    return "[%s[%s]%s]" % (level, text, level)


def profiles(target="mac"):
    """The generated element configs: {"en16": [...], "vsn1": [...]}."""
    module = runpy.run_path(os.path.join(ROOT, "grid", "make_profiles.py"))
    return {"en16": module["en16"](), "vsn1": module["vsn1"](target)}


class LuaSim(object):
    def __init__(self, configs, rotation=0):
        self.events = {}
        for element in configs:
            self.events[element["controlElementNumber"]] = dict(
                (e["event"], e["config"]) for e in element["events"])
        numbers = sorted(self.events)
        self.lines = [PRELUDE, "ROTATION = %d" % rotation,
                      "ORDER = {%s}" % ",".join(str(n) for n in numbers)]
        self.lines += ["E[%d] = element(%d)" % (n, n) for n in numbers]

    def step(self, name):
        self.lines.append("step(%s)" % lua_string(name))
        return self

    def setup(self):
        """Every element's setup (event 0), the system element (255) first: its globals are
        used by the others."""
        self.step("setup")
        for number in [255] + sorted(n for n in self.events if n != 255):
            self.event(number, 0)
        return self

    def event(self, number, event, button_value=None):
        """Runs one event of an element (2 encoder, 3 button, 7 endless, 8 draw...)."""
        if button_value is not None:
            self.lines.append("BVA[%d] = %d" % (number, button_value))
        code = self.events.get(number, {}).get(event)
        if code is not None:
            self.lines.append("run(%s, E[%d])" % (lua_string(code), number))
        return self

    def has_event(self, number, event):
        return event in self.events.get(number, {})

    def midi(self, cc, value, channel=0, command=176):
        self.lines.append("broadcast_midi({%d,%d,%d,%d})" % (channel, command, cc, value))
        return self

    def sysex(self, data):
        self.lines.append('broadcast_sysex("%s")' % "".join("%02X" % b for b in data))
        return self

    def rotation(self, value):
        self.lines.append("ROTATION = %d" % value)
        return self

    def read(self, name, expression):
        """Records the value of a Lua expression, e.g. read("S", "S")."""
        self.lines.append("record_value(%s, %s)" % (lua_string(name), expression))
        return self

    def lua(self, code):
        self.lines.append(code)
        return self

    def run(self):
        """Runs the scenario. Returns the records: {"step", "el", "fn", "args"} for each API
        call and {"step", "name", "value"} for each read()."""
        with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, encoding="utf-8") as f:
            f.write("\n".join(self.lines))
        try:
            result = subprocess.run([LUA, f.name], capture_output=True, text=True, encoding="utf-8")
        finally:
            os.unlink(f.name)
        if result.returncode:
            raise AssertionError("Lua failed:\n" + result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def calls(records, fn=None, el=None, step=None):
    return [r for r in records if "fn" in r and (fn is None or r["fn"] == fn)
            and (el is None or r["el"] == el) and (step is None or r["step"] == step)]


def values(records):
    return dict((r["name"], r.get("value")) for r in records if "name" in r)
