"""Generates Grid Editor profiles (EN16 and VSN1) for the Grid_Ableton Remote Script.

Format taken from the grid-editor source (src/content/preset/*.json and grid-protocol 1.20261007).
Every control sends CC on channel 1: no control sends notes.

Usage: python3 make_profiles.py <output folder> [--os mac|windows]
"""
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import runpy
import sys
import uuid
from datetime import datetime, timezone

# Every CC comes from the Remote Script's config.py, so Live and the Grid can't disagree.
CONFIG = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "..", "remote_script", "Grid_Ableton", "config.py"))
CH = CONFIG["CHANNEL"]  # 0 = channel 1
TURN_CC = CONFIG["ENCODER_CCS"][0]        # EN16 element e turns on TURN_CC + e
PUSH_CC = CONFIG["ENCODER_PUSH_CCS"][0]   # and is pressed on PUSH_CC + e

INIT = {
    "encoder": "--[[@cb]]--[[Encoder Init]]",
    "button": "--[[@cb]]--[[Button Init]]",
    "endless": "--[[@cb]]--[[Endless Init]]",
}
TIMER = '--[[@cb]]print("tick")'
LED = "--[[@sglc]]self:glc(-1,{{-1,-1,-1,1}})self:glp(-1,-1)"
SYSTEM = [
    {"event": 0, "config": "--[[@cb]]--[[page init]]"},
    {"event": 4, "config": "--[[@cb]]gpl(gpn())"},
    {"event": 6, "config": TIMER},
]
# Text metrics: draw_text uses Space Mono Regular (grid-fw grid_font.c, font_list[1]), a
# monospaced font. Each character moves the cursor int(size * 612 / 1481) px (advance 612,
# ascent - descent 1481): 5 px at size 14, 7 at 17-19, 9 at 22-24. Widths in the layout use this.
# Vertically, y is about the top of the capitals and the baseline is y + size/2 (capitals are
# ~size/2 tall: 11 px at 24).
CHAR_PX = {size: int(size * 612 / 1481) for size in (14, 17, 19, 22, 24)}

# Grid Editor rejects an event whose script is longer than this
# (GRID_PARAMETER_ACTIONSTRING_maxlength: "Config limit reached.").
MAX_SCRIPT_LENGTH = 909

# One color per column of parameters, left to right: blue, green, yellow, red. Used by the value
# bars on the VSN1 screen and by the EN16 LEDs (column = element index % 4).
COLUMN_COLORS = [(0, 0, 255), (0, 255, 0), (255, 255, 0), (255, 0, 0)]
LUA_COLUMN_COLORS = "{%s}" % ",".join("{%d,%d,%d}" % c for c in COLUMN_COLORS)

# VSN1 screen icons, defined as globals in the system element's setup because the screen's own
# setup event has no room left (MAX_SCRIPT_LENGTH). Only the draw event uses them.
LCD_ICONS = " ".join([
    "--[[@cb]]--[[page init]]",
    "Q=" + LUA_COLUMN_COLORS,  # value bar color per column
    # Strip of all tracks, 4 px tall across the whole width (y 28-31, 1 px of black above and
    # below): one block per track in its color, 1 px of black between blocks. z = "k:" (index of
    # the selected track, from 0) then 3 hex digits per track (R, G, B, 0-F each). The selected
    # track gets a 1 px white border, drawn over the black separators around its block.
    'TS=function(s,z)local k k,z=z:match("^(%d*):?(.*)$")k=tonumber(k)local n=#z//3 for i=0,n-1 do',
    'local a,b=i*321//n,(i+1)*321//n-2 if i==k then s:ldaf(a>0 and a-1 or 0,27,b<319 and b+1 or 319,32,{255,255,255})end',
    'local q=function(j)return(tonumber(z:sub(3*i+j,3*i+j),16)or 8)*17 end s:ldaf(a,28,b,31,{q(1),q(2),q(3)})end end',
    # Loop icon in a 17x17 box with its top-left corner at (X, Y), like play and record, drawn
    # after Live's own: a wide ring (y 2-12, 2 px thick, corners barely rounded) with a gap in
    # the bottom line and one left-pointing arrow head (5x8, tip at ~40% of the width) centered
    # on that line, right after the gap, as in Live's own loop button.
    # L = color, K = background.
    'LI=function(s,L,K,X,Y)s:ldrrf(X,Y+2,X+16,Y+12,2,L)s:ldrrf(X+2,Y+4,X+14,Y+10,1,K)',
    's:ldaf(X+4,Y+11,X+5,Y+12,K)s:ldpof({X+6,X+11,X+11,X+6},{Y+11,Y+8,Y+15,Y+12},L)end',
    # Value of a parameter cell (x, y = cell origin), right under its name. v = "ON"/"OFF" for
    # a toggle: just the text, as big as the name (19, from y+17), ON in white, OFF in gray.
    # Otherwise v = 0-100: a bar (y+18 to y+22) in c over a gray track G.
    'VB=function(s,x,y,v,c,G)if v=="ON"or v=="OFF"then s:ldt(v,x+2,y+17,19,v=="ON"and{255,255,255}or{120,120,120})',
    'return end',
    's:ldrf(x+2,y+18,x+74,y+22,G)local p=tonumber(v or"")if p then s:ldrf(x+2,y+18,x+2+72*p//100,y+22,c)end end',
])
VSN1_SYSTEM = [{"event": 0, "config": LCD_ICONS}] + SYSTEM[1:]

# Transport at the top right of the screen, in a black gap after the track bar (x 244-319):
# play, record and loop, 17 px tall, centered on the bar, in their color when on (T = "PRL"
# flags, G = off color). Defined in the jog's setup (element 8), which has nothing else to do,
# because the screen's and the system element's setups are full (MAX_SCRIPT_LENGTH).
LCD_TRANSPORT = " ".join([
    'TR=function(s,T,G,K)s:ldaf(244,0,319,26,K)local o=function(i,a)return T:sub(i,i)=="1"and a or G end',
    's:ldpof({251,251,265},{5,21,13},o(1,{0,220,90}))s:ldrrf(273,5,289,21,8,o(2,{230,30,30}))',
    'LI(s,o(3,{255,140,0}),K,297,5)end',
    # Strip of the selected track's devices, 4 px tall across the whole width, under the plugin
    # band (y 61-64, 1 px of black above and below): one block per device, #a9d2e6 when it is on,
    # gray when off, 1 px of black between blocks. z = "k:" (index of the selected device, from
    # 0) then "1"/"0" per device. The selected device gets a 1 px white border.
    'PS=function(s,z)local k k,z=z:match("^(%d*):?(.*)$")k=tonumber(k)local n=#z for i=0,n-1 do',
    'local a,b=i*321//n,(i+1)*321//n-2 if i==k then s:ldaf(a>0 and a-1 or 0,60,b<319 and b+1 or 319,65,{255,255,255})end',
    's:ldaf(a,61,b,64,z:sub(i+1,i+1)=="1"and{169,210,230}or{90,90,90})end end',
])
# VSN1 screen: draws what the Remote Script sends via SysEx (F0 7D 47 <field> <text> F7).
# Fields: 1 track, 2 color RRGGBB, 3 device/bank, 4 mode, 5 transport "PRL",
# 6 last touched parameter, 7 page, 8 touched cell, 9 track strip, 10-13 names (4 per row),
# 20-23 values 0-100, 30 device strip, 31 last touched value, 32 its track color (Tracks mode),
# 40-43 mixer channel strips (30 and up are stored as plain text in S).
# At startup it asks Live to resend everything (CC 119).
# R keeps the last text per field: Live's keepalive resends unchanged fields, and those
# must not trigger a full redraw.
LCD_INIT = " ".join([
    '--[[@cb]]glsb(255)S={"","404040","Grid Ableton","","000",""}N={}V={}R={}self.f=1',
    'hx=function(h)return{tonumber(h:sub(1,2),16)or 64,tonumber(h:sub(3,4),16)or 64,tonumber(h:sub(5,6),16)or 64}end',
    'sp=function(s)local t={}for w in(s.."|"):gmatch("(.-)|")do t[#t+1]=w end return t end',
    # Plugin name band under the track strip, same height as the track bar (y 33-59): #a9d2e6
    # in Plugins mode (P), light gray otherwise. Text always black, same weight in both modes.
    'SB=function(s,u,P,K)s:ldaf(0,33,319,59,P and{169,210,230}or{200,200,200})s:ldt(u,8,39,22,K)end',
    'self.sysexrx_cb=function(self,h,d)local b={}for i=1,#d-1,2 do b[#b+1]=tonumber(d:sub(i,i+1),16)end',
    'if #b<5 or b[#b]~=247 or b[2]~=125 or b[3]~=71 then return end local s={}for i=5,#b-1 do s[#s+1]=string.char(b[i])end s=table.concat(s)',
    'local f=b[4]if R[f]==s then return end R[f]=s if f>=30 then S[f]=s elseif f>=20 then V[f-19]=sp(s)elseif f>=10 then N[f-9]=sp(s)else S[f]=s end self.f=1 end',
    'self:gms(%d,176,%d,127)' % (CH, CONFIG["REFRESH_CC"]),
])
LCD_DRAW = " ".join([
    '--[[@cb]]if self.f>0 then self.f=0 local W,K,G={255,255,255},{0,0,0},{60,60,60}',
    'local c=hx(S[2])local t=(c[1]+c[2]+c[3])>380 and K or W',
    # Track bar (y 0-26), strip of all tracks (y 28-31, field 9) and plugin band (y 33-59).
    'self:ldaf(0,0,319,239,K)self:ldaf(0,0,319,26,c)self:ldt(S[1]:sub(1,24),8,5,24,t)TS(self,S[9]or"")',
    # Page "n/total" (field 7) in black on a plain white patch at the right end of the plugin
    # band, 4 px of padding on each side (CHAR_PX: 9 px per character at size 22). The patch
    # also cuts a long plugin name.
    'local I=S[4]:sub(1,1)SB(self,S[3]:sub(1,30),I=="P",K)local g=S[7]or""if g~=""then',
    'local x=315-#g*9 self:ldaf(x-4,33,319,59,W)self:ldt(g,x,39,22,K)end',
    # Mode: a 4 px red edge on the left of the track bar (Tracks) or of the plugin band (Plugins).
    # Then the strip of the track's devices (y 61-64, field 30).
    'if I~=""then local o=I=="P"and 33 or 0 self:ldaf(0,o,3,o+26,{255,0,0})end PS(self,S[30]or"")',
    # Plugins mode: the parameter grid (LCD_PLUGIN_GRID). Tracks mode: 4 mixer channel strips
    # (LCD_MIXER_*), one per EN16 column.
    'if I=="P"then PG(self,S[8])else for k=0,3 do MX(self,k,S[8])end end',
    # Transport (LCD_TRANSPORT) drawn last so its black gap also cuts a long track name. Footer:
    # last touched parameter, uppercase, size 24: name on the left, Live's value text (field 31)
    # right-aligned at x 315 (CHAR_PX: 9 px per character at size 24); the name is cut to leave
    # it one character of room. In Tracks mode a square in the track's color (field 32) comes
    # first, as tall as the capitals (y 211-222), the name after it.
    'TR(self,S[5],G,K)local u,e,x=S[31]or"",S[32]or"",6 if e~=""then self:ldaf(6,211,17,222,hx(e))x=24 end',
    'self:ldt(S[6]:sub(1,(315-x)//9-#u-1):upper(),x,210,24,W)',
    'self:ldt(u,315-#u*9,210,24,W)self:ldsw()end',
])


# Screen code that does not fit in the screen's own events, as globals defined in the setups of
# keys 0-2 (they have room; globals are shared by every element of the module). CW, CK, CG =
# white, black and the gray of empty bars.
#
# Plugins mode: the parameter grid, 4 rows of 32 px from y 70, 5 px under the device strip. The
# last touched parameter (cell number h = field 8) has its name in black on a white card with
# ~1 px of padding left, above and below the capitals (size 19, drawn from x+2, y+2).
LCD_PLUGIN_GRID = " ".join([
    'CW={255,255,255}CK={0,0,0}CG={60,60,60}',
    'PG=function(s,h)for r=1,4 do local n,v=N[r]or{},V[r]or{}for k=1,4 do local x,y,m=4+(k-1)*79,70+(r-1)*32,n[k]',
    'if m and m~=""then local o=h==""..((r-1)*4+k)if o then s:ldaf(x+1,y+1,x+75,y+16,CW)end',
    's:ldt(m:sub(1,9):upper(),x+2,y+2,19,o and CK or CW)VB(s,x,y,v[k],Q[k],CG)end end end end',
])
# Tracks mode: channel strip k (0-3) from field 40+k = "flags|RRGGBB|name|send|send|pan|vol|dB".
# flags: @ selected, M muted (Track Activator off), S solo, R armed. A send is its letter and
# 0-100 ("A42"), empty when the track has none. pan -50..50, vol 0-100 (0 dB = 85), dB = Live's
# text without the unit. Cells are 75 px wide, 79 px apart, like the parameter grid. h = touched
# cell (field 8, 1-16 row by row): sends are rows 1-2, pan row 3, volume row 4.
# Split in four functions, each in the setup of a different key (MAX_SCRIPT_LENGTH).
# MX: white frame around the selected track, name on the track color (y 68-85), then the rest.
# Bars are in the track color, dark gray when the track is muted (d).
LCD_MIXER_HEAD = " ".join([
    'MX=function(s,k,h)local t=sp(S[40+k]or"")if #t<8 then return end local x,c,f=4+k*79,hx(t[2]),t[1]',
    'local d=f:find("M")and{90,90,90}or c',
    'if f:find("@")then s:ldaf(x-2,66,x+76,205,CW)s:ldaf(x-1,67,x+75,204,CK)end',
    's:ldaf(x,68,x+74,85,c)s:ldt(t[3]:sub(1,8):upper(),x+3,70,17,c[1]+c[2]+c[3]>380 and CK or CW)',
    'MS(s,k,h,t,x,d)MP(s,k,h,t,x,d)MV(s,k,h,t,x,d)end',
])
# MS: the two sends as horizontal bars, rows of 17 px from y 90, letter on a white card when
# touched.
LCD_MIXER_SENDS = " ".join([
    'MS=function(s,k,h,t,x,d)for r=0,1 do local v=t[4+r]if v~=""then local y,o=90+r*17,h==""..(r*4+k+1)',
    'if o then s:ldaf(x+1,y,x+11,y+13,CW)end s:ldt(v:sub(1,1),x+2,y,14,o and CK or CW)',
    's:ldaf(x+14,y+4,x+73,y+9,CG)local p=tonumber(v:sub(2))or 0',
    'if p>0 then s:ldaf(x+14,y+4,x+14+59*p//100,y+9,d)end end end end',
])
# MP: pan as a bar from the center (y 128-133), white frame when touched, white center mark.
LCD_MIXER_PAN = " ".join([
    'MP=function(s,k,h,t,x,d)local m=x+37 if h==""..(9+k)then s:ldaf(x+1,127,x+74,134,CW)end',
    's:ldaf(x+2,128,x+73,133,CG)local p=(tonumber(t[6])or 0)*35//50',
    'if p<0 then s:ldaf(m+p,128,m,133,d)elseif p>0 then s:ldaf(m,128,m+p,133,d)end s:ldaf(m,125,m,136,CW)end',
])
# MV: volume as a vertical fader (y 140-186) with a white 0 dB mark, its dB value at the right
# (on a white card when touched), and S (solo, blue) / a red dot (armed) at the bottom
# (y 190-203).
LCD_MIXER_VOLUME = " ".join([
    'MV=function(s,k,h,t,x,d)s:ldaf(x+8,140,x+19,186,CG)local q=47*(tonumber(t[7])or 0)//100',
    'if q>0 then s:ldaf(x+8,187-q,x+19,186,d)end s:ldaf(x+4,148,x+23,148,CW)',
    'local o=h==""..(13+k)if o then s:ldaf(x+28,156,x+74,174,CW)end s:ldt(t[8],x+30,158,17,o and CK or CW)',
    's:ldt("dB",x+30,177,14,CW)local f=t[1]if f:find("S")then s:ldaf(x+2,190,x+16,203,{0,100,255})',
    's:ldt("S",x+5,190,14,CW)end if f:find("R")then s:ldrrf(x+20,190,x+33,203,7,{230,30,30})end end',
])
# Element -> extra setup code. Keys 0-3 and the button under the screen 9; MX calls the others.
SCREEN_CODE_IN_KEYS = {0: LCD_MIXER_HEAD, 1: LCD_MIXER_SENDS, 2: LCD_PLUGIN_GRID, 3: LCD_MIXER_PAN,
                       9: LCD_MIXER_VOLUME}

# Show/Hide Plug-In Windows, typed by the Grid as a USB keyboard when Live can't open a plugin's
# window itself: Cmd+Option+P on macOS, Ctrl+Alt+P on Windows (untested). Modifiers are USB HID
# bits: Ctrl 0x01, Alt/Option 0x04, GUI/Cmd 0x08; P is key 0x13. Hold the two modifiers, tap P,
# release them. Format: gks(delay, [is_modifier, state(1 down / 0 up / 2 tap), code]...)
SHORTCUT_MODIFIERS = {"mac": (8, 4), "windows": (1, 4)}


def plugin_windows_shortcut(target):
    a, b = SHORTCUT_MODIFIERS[target]
    return "gks(25,1,1,%d,1,1,%d,0,2,19,1,0,%d,1,0,%d)" % (a, b, b, a)


def gms(cc):
    return "--[[@gms]]self:gms(%d,176,%s,-1)" % (CH, cc)


def button_init(cc):
    # The button LED shows the state Live sends back on the same CC (play, loop, mute...).
    # gmrr(element, channel, command, param1, {sync value, sync LED intensity}, resolution),
    # element -1 = this element, as Grid Editor writes it.
    return INIT["button"] + 'self:gmrr(-1,%d,176,%s,{false,true},0)' % (CH, cc)


def button_event(cc):
    # Momentary: 127 on press, 0 on release.
    return "--[[@sbc]]self:bmo(0)self:bmi(0)self:bma(127)" + LED + gms(cc)


# EN16: Live sends CC 80-95 back with 127 when the encoder has a usable parameter, 64 when that
# parameter is a toggle (on at its maximum), 32 for a toggle that is on at its minimum (the
# plugin shows "Off" at the high value) and 0 when it is empty. Empty encoders are fully off:
# LED alpha and intensity 0 on both layers (1 = button, 2 = encoder ring), and turning or
# pressing them sends no MIDI. Toggles (self.tg) are dim when off and full when on, instead of
# fading from dark; self.iv swaps the two ends for toggles that are on at their minimum.
# The same callback also copies the parameter value Live sends on the turn CC (48-63) into the
# encoder and redraws its ring (layer 2, auto = from the value). Assigning midirx_cb can replace
# gmrr's own value sync; without this the first turn would start from 0 and jump the parameter.
# LEDs use the color of their physical column (COLUMN_COLORS) on both layers, painted at
# startup too, before Live sends anything. self.c(alpha) -> color table for glc.
# The module can be mounted rotated: elements are numbered row by row on the module and turn
# with it. gmr() = module_rotation() (0-3); each step moves element (row, col) to (col, 3-row).
# Element 0 reports the rotation to Live on ROTATION_CC at startup and whenever Live sends 127
# there (Live asks every couple of seconds), so Live maps each parameter to the encoder that is
# physically in its place. Until one answer has gone out after startup it reports rotation + 4
# (self.rs), telling Live the module restarted and needs its values and LED states again.
ROTATION_CC = CONFIG["ROTATION_CC"]
ROTATION_CLOCKWISE = True  # flip if the firmware counts module_rotation() the other way
LUA_ROTATION = "gmr()%4" if ROTATION_CLOCKWISE else "(4-gmr()%4)%4"
# The rotation may not be known yet right after the module is plugged in, so each encoder
# recomputes its physical column (self.k) every time Live asks for the rotation (self:u()) and
# repaints only when the column changed.
EN16_ACTIVE = (
    "self.on=1 Q=%(colors)s self.c=function(a)local q=Q[self.k+1]local t={q[1],q[2],q[3],a}"
    " local m={q[1],q[2],q[3],a/4}return self.tg and(self.iv and{t,m}or{m,t})or{t}end"
    " self.u=function(s)local r,c=s:ind()//4,s:ind()%%4 for _=1,%(rot)s do r,c=c,3-r end"
    " if c~=s.k then s.k=c for l=1,2 do s:glc(l,s.c(s.on))end end end self:u()"
    " self.rs=4 if self:ind()==0 then self:gms(%(ch)d,176,%(cc)d,%(rot)s+4)end"
    " self.midirx_cb=function(s,h,d)if d[1]~=%(ch)d or d[2]~=176 then return end"
    " if d[3]==%(cc)d and d[4]==127 then s:u()if s:ind()==0 then s:gms(%(ch)d,176,%(cc)d,%(rot)s+s.rs)s.rs=0 end end"
    " if d[3]==%(turn)d+s:ind()then s:eva(d[4])s:glp(2,s.on>0 and -1 or 0)end"
    " if d[3]==%(push)d+s:ind()then"
    " s.on=d[4]>0 and 1 or 0 s.tg=d[4]==64 or d[4]==32 s.iv=d[4]==32 for l=1,2 do s:glc(l,s.c(s.on))s:glp(l,s.on>0 and -1 or 0)end end end"
    % {"colors": LUA_COLUMN_COLORS, "rot": LUA_ROTATION, "ch": CH, "cc": ROTATION_CC,
       "turn": TURN_CC, "push": PUSH_CC}
)
EN16_LED = "--[[@cb]]self:glc(-1,self.c(self.on))self:glp(-1,self.on>0 and -1 or 0)"

# Column colors from Live: SysEx F0 7D 47 50 <r g b> x 4 F7, each component halved to fit in 7
# bits. Tracks mode = the color of each mixer track (white when muted), Plugins mode = the fixed
# COLUMN_COLORS. Received by the system element (the encoders' own setups are full): it replaces
# the shared Q and repaints every encoder with its own c() (ele[0..15] = the encoders).
EN16_COLORS_RX = " ".join([
    'self.sysexrx_cb=function(s,h,d)if #d<34 or d:sub(3,8):upper()~="7D4750"then return end',
    'local b=function(i)return tonumber(d:sub(2*i+1,2*i+2),16)*2 end',
    'for k=0,3 do Q[k+1]={b(4+3*k),b(5+3*k),b(6+3*k)}end',
    'for i=0,15 do local e=ele[i]if e and e.c then for l=1,2 do e:glc(l,e.c(e.on))end end end end',
])
EN16_SYSTEM = [{"event": 0, "config": SYSTEM[0]["config"] + " " + EN16_COLORS_RX}] + SYSTEM[1:]


def en16_send(cc):
    return "--[[@cb]]if self.on>0 then self:gms(%d,176,%s,-1)end" % (CH, cc)


def en16():
    configs = []
    for i in range(16):
        configs.append({
            "controlElementNumber": i,
            "events": [
                # Live sends the parameter value back on the same CC: it updates the encoder value
                # (no jumps when switching banks or plugins) and the LED ring.
                {"event": 0, "config": INIT["encoder"] + 'self:gmrr(-1,%d,176,%d+self:ind(),{true,true},0)' % (CH, TURN_CC) + EN16_ACTIVE},
                # Turn: absolute 0-127 (Grid default), CC 48-63.
                {"event": 2, "config": "--[[@sec]]self:emo(0)self:ev0(50)self:emi(0)self:ema(127)self:ese(100)" + EN16_LED + en16_send("%d+self:ind()" % TURN_CC)},
                # Press: CC 80-95 (resets the parameter to its default value).
                {"event": 3, "config": "--[[@sbc]]self:bmo(0)self:bmi(0)self:bma(127)" + EN16_LED + en16_send("%d+self:ind()" % PUSH_CC)},
                {"event": 6, "config": TIMER},
            ],
        })
    configs.append({"controlElementNumber": 255, "events": EN16_SYSTEM})
    return configs


NAV_MODE_CC = CONFIG["NAV_MODE_CC"]  # Live -> Grid: 127 = Plugins mode, 0 = Tracks, 100 = see PLUGIN_EDIT_KEY
BUTTON_SETTINGS = "--[[@sbc]]self:bmo(0)self:bmi(0)self:bma(127)"
GREEN, RED, ORANGE, BLUE = (0, 255, 0), (255, 0, 0), (255, 140, 0), (0, 100, 255)
WHITE = (255, 255, 255)
PLUGIN_BLUE = (169, 210, 230)  # #a9d2e6, same as the plugin band on the screen

# The 8 large keys: element -> (CC or None, LED color in Tracks mode, in Plugins mode).
# Color None = the element's default color.
# Row 1: play/stop, record, loop, Session/Arrangement view (lit while Session is shown).
# Row 2 depends on the mode; Live decides what each CC does:
#   Tracks : track activator, solo, arm, switch to Plugins (colors as in Live's mixer)
#   Plugins: device activator, device view, Plug-in Edit (typed by the Grid), switch to Tracks
ROW2 = CONFIG["ROW2_CCS"]
KEYS = {
    0: (CONFIG["PLAY_CC"], GREEN, GREEN),
    1: (CONFIG["RECORD_CC"], RED, RED),
    2: (CONFIG["LOOP_CC"], ORANGE, ORANGE),
    3: (CONFIG["VIEW_CC"], WHITE, WHITE),
    4: (ROW2[0], ORANGE, PLUGIN_BLUE),
    5: (ROW2[1], BLUE, PLUGIN_BLUE),
    6: (ROW2[2], RED, PLUGIN_BLUE),
    7: (ROW2[3], PLUGIN_BLUE, PLUGIN_BLUE),  # only lit in Plugins mode
}
PLUGIN_EDIT_KEY = 6
# The 4 buttons under the screen (element -> CC): 1-2 = previous/next track or device (by mode),
# 3-4 = previous/next page (parameters in Plugins mode, sends in Tracks mode). Live lights each
# one when there is something in its direction.
SCREEN_BUTTONS = {9: CONFIG["PREV_ITEM_CC"], 10: CONFIG["NEXT_ITEM_CC"],
                  11: CONFIG["PREV_BANK_CC"], 12: CONFIG["NEXT_BANK_CC"]}


def lua_color(var, tracks, plugins):
    """Lua expression for the LED color: depends on <var>.nav when the two modes differ."""
    t, p = ["{%d,%d,%d,1}" % c if c else "{-1,-1,-1,1}" for c in (tracks, plugins)]
    return t if t == p else "%s.nav and %s or %s" % (var, p, t)


def vsn1_key(cc, tracks, plugins):
    """Init and press scripts of a key whose LED shows the state Live sends back on its CC
    (127 = on, 0 = off). The key's own midirx_cb sets color and intensity directly and also
    follows NAV_MODE_CC (self.nav), so the color changes with the mode; gmrr's LED sync
    stays as a fallback. The press itself never touches the LED intensity: on release it would
    turn off a state Live just lit."""
    listen = (
        " self.nav=false self.on=false self.midirx_cb=function(s,h,d)if d[1]==%d and d[2]==176 then"
        " if d[3]==%d then s.nav=d[4]>0 s.kb=d[4]==100 end if d[3]==%d then s.on=d[4]>0 end"
        " if d[3]==%d or d[3]==%d then s:glc(1,{%s})s:glp(1,s.on and 255 or 0)end end end"
        % (CH, NAV_MODE_CC, cc, NAV_MODE_CC, cc, lua_color("s", tracks, plugins)))
    paint = "self:glc(1,{%s})" % lua_color("self", tracks, plugins)
    init = button_init(str(cc)) + listen + " " + paint
    press = BUTTON_SETTINGS + "--[[@cb]]" + paint + gms(str(cc))
    return init, press


JOG_LEDS_OFF = "for l=1,2 do self:glc(l,{{0,0,0,1}})self:glp(l,0)end"


def vsn1(target="mac"):
    configs = []
    for i, (cc, tracks, plugins) in sorted(KEYS.items()):
        if cc is None:
            init, press = INIT["button"], BUTTON_SETTINGS  # unassigned: no MIDI, LED off
        else:
            init, press = vsn1_key(cc, tracks, plugins)
        if i in SCREEN_CODE_IN_KEYS:
            init += " " + SCREEN_CODE_IN_KEYS[i]
        if i == PLUGIN_EDIT_KEY:
            # Plug-in Edit in Plugins mode: Live opens/closes the selected plugin's window itself
            # (PluginDevice.is_editor_open). Only when Live says it can't (NAV_MODE_CC = 100,
            # self.kb) the Grid types Show/Hide Plug-In Windows as a USB keyboard instead of
            # sending the CC.
            press = (BUTTON_SETTINGS + "--[[@cb]]if self.kb then if self:bva()>0 then " +
                     plugin_windows_shortcut(target) +
                     " end else self:gms(%d,176,%d,-1)end" % (CH, cc))
        configs.append({"controlElementNumber": i, "events": [
            {"event": 0, "config": init},
            {"event": 3, "config": press},
            {"event": 6, "config": TIMER},
        ]})
    # 8: jog. Relative turn (64 = no change) on CC 70 -> song position. Press/release on CC 75
    # (held = fine steps). Its LEDs show nothing: black and off on both layers, never repainted.
    configs.append({"controlElementNumber": 8, "events": [
        {"event": 0, "config": INIT["endless"] + JOG_LEDS_OFF + " " + LCD_TRANSPORT},
        {"event": 3, "config": BUTTON_SETTINGS + gms(str(CONFIG["JOG_PUSH_CC"]))},
        {"event": 7, "config": "--[[@sen]]self:epmo(1)self:epv0(0)self:epmi(0)self:epma(127)self:epse(50)" + gms(str(CONFIG["JOG_CC"]))},
        {"event": 6, "config": TIMER},
    ]})
    # 9-12: the 4 buttons under the screen (SCREEN_BUTTONS).
    for i in range(9, 13):
        cc = SCREEN_BUTTONS.get(i)
        if cc is None:
            init, press = INIT["button"], BUTTON_SETTINGS + LED
        else:
            init, press = vsn1_key(cc, PLUGIN_BLUE, PLUGIN_BLUE)
        if i in SCREEN_CODE_IN_KEYS:
            init += " " + SCREEN_CODE_IN_KEYS[i]
        configs.append({"controlElementNumber": i, "events": [
            {"event": 0, "config": init},
            {"event": 3, "config": press},
            {"event": 6, "config": TIMER},
        ]})
    configs.append({"controlElementNumber": 13, "events": [
        {"event": 0, "config": LCD_INIT},
        {"event": 8, "config": LCD_DRAW},
    ]})
    configs.append({"controlElementNumber": 255, "events": VSN1_SYSTEM})
    return configs


def existing(path):
    """The profile already on disk, if any (to keep its id and creation date)."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def check_lengths(name, configs):
    for element in configs:
        for event in element["events"]:
            length = len(event["config"])
            if length > MAX_SCRIPT_LENGTH:
                raise SystemExit("%s: element %d event %d is %d characters (Grid limit %d)" % (
                    name, element["controlElementNumber"], event["event"], length, MAX_SCRIPT_LENGTH))


def profile(name, module_type, description, configs, old=None):
    check_lengths(name, configs)
    old = old or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {
        "id": old.get("id") or str(uuid.uuid4()),
        "name": name,
        "description": description,
        "type": module_type,
        "version": {"major": "1", "minor": "6", "patch": "2"},
        "configType": "profile",
        "configs": configs,
        "createdAt": old.get("createdAt") or now,
        "modifiedAt": now,
        "virtualPath": "",
    }


if __name__ == "__main__":
    args = sys.argv[1:]
    # The keyboard shortcut of the Plug-in Edit fallback depends on the computer running Live,
    # by default the one running this script.
    target = "windows" if sys.platform.startswith("win") else "mac"
    if "--os" in args:
        i = args.index("--os")
        target = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
        if target not in SHORTCUT_MODIFIERS:
            raise SystemExit("--os must be one of: %s" % ", ".join(sorted(SHORTCUT_MODIFIERS)))
    out = args[0] if args else "."
    vsn1_description = "Grid_Ableton: screen with Live info, jog CC 70 = song position in half bars (held, CC 75 = 1/16), keys row 1 play/stop, record, loop, Session/Arrangement (CC 100-103), row 2 by mode (CC 104-107; key 8 = Tracks/Plugins), buttons under screen: 1-2 track/plugin -/+ (CC 76-77), 3-4 parameter page -/+ (CC 71-72), channel 1."
    specs = [
        ("Grid Ableton EN16", "EN16",
         "Grid_Ableton: turn CC 48-63 absolute (synced from Live), press CC 80-95, encoders without a parameter fully off (Live sends CC 80-95 back), channel 1.",
         en16),
        ("Grid Ableton VSN1L", "VSN1L", vsn1_description, lambda: vsn1(target)),
        ("Grid Ableton VSN1R", "VSN1R", vsn1_description, lambda: vsn1(target)),
    ]
    for name, module_type, description, build in specs:
        path = os.path.join(out, name + ".json")
        data = profile(name, module_type, description, build(), existing(path))
        with open(path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print("ok", path)
