#!/usr/bin/env python3
"""KETER containment area. South to north: guard checkpoint -> airlock -> big sunken cell, with an
observation room beside the airlock that looks down into the cell.

            +--------------------------+  y 1248
            |   cell, floor 96 lower   |
            +---[inner]---=window=-----+  y 608     x = east, y = north, z = up, 1 unit = 1 inch
                |airlock|= observation |
        +-------[outer]-----------[door]  y 328
        | lockers | lane |    booth    |
        +-------[entrance]-------------+  y 0

Run it from anywhere; it writes keter_cell.vscene.dat and keter_cell.gma in ../builds."""
import math, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from kit import Build, out

b = Build("keter_cell", packs=[HERE + "/../packs"])
R = random.Random(173)                              # fixed seed: every run gives the same scratches and shards

# ================================================================ materials and main sizes
LAB, PANEL = "lab/c3a2lab_metalwall01a", "bshift/bs_prototype/bs_proto_metalwall00"
PLANK, PLATE, STEEL = "ttt_foundation/metal_wall_01", "ttt_foundation/metal_wall_03", "ares/grey_metal"
STAIN, BUNKER, CEIL = "concrete/tunnelwall001", "cs_havana/concrete01", "contagion/plastic/plasticceiling001"
FL_GUARD, FL_CELL = "concrete/c3a2e_cfloor", "concrete/concrete_floor_c1a1flr2c"
FL_PLATE, TREAD = "bshift/bs_freightyard/bs_fy_steamtnnl_metalfloor02_bmsnd", "metal/hr_metal/hr_metal_floor_001_dark"
TRIM, STRIPE = "ph_resortmadness/metaltrim01_sg", "bshift/bs_prototype/bs_proto_stripes_yel_lmp"
GLASS = "glass/unbreakable_glass_a_01"              # clear, with wire mesh

H, T = 160, 8                                       # ceiling height; wall thickness. Every room has all its own walls
                                                    # and neighbours stand 16 apart, so doors sit in a 16 thick wall
PIT, TOP = -96, 256                                 # floor and ceiling of the cell
AX, OX = 224, 608                                   # x of the airlock axis and of the observation door
AY0, AY1 = 336, 592                                 # south and north wall of the airlock and observation room
CX0, CX1, CY0, CY1 = -64, 768, 608, 1248            # cell
WX, WW, WZ, WH = 520, 288, 40, 80                   # window into the cell: centre, width, sill, height
PX, PY = 490, 984                                   # centre of the containment pad
ENTRY, GATE, SIDE = b.opening("hcz"), b.opening("bunker_double"), b.opening("lcz")      # (width, height)

# ================================================================ own pictures: signs, blood, screens
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
WHITE, BLACK, RED, YELLOW, GREEN = "#e4e0d4", "#161414", "#961612", "#deb220", "#1e5230"

def font(size):
    return ImageFont.truetype(FONT, size) if os.path.exists(FONT) else ImageFont.load_default(size)

def worn(im, dots=900):
    """Add scratches and flaked paint, so nothing looks brand new."""
    d, (w, h) = ImageDraw.Draw(im), im.size
    for _ in range(dots):
        x, y, r = R.randrange(w), R.randrange(h), R.choice((1, 1, 1, 2, 3))
        d.ellipse((x, y, x + r, y + r), fill="#302a26")
    for _ in range(14):
        x, y = R.randrange(w), R.randrange(h)
        d.line((x, y, x + R.randrange(-70, 70), y + R.randrange(-25, 25)), fill="#3c3632")
    return im

def sign(name, w, h, back, border, *lines):
    """lines: (text, y, size, colour), centred"""
    im = Image.new("RGBA", (w, h), back)
    d = ImageDraw.Draw(im)
    d.rectangle((8, 8, w - 9, h - 9), outline=border, width=8)
    for text, y, size, col in lines:
        d.text((w / 2, y), text, font=font(size), fill=col, anchor="mm")
    return b.texture("keter_cell/" + name, worn(im), surfaceprop="metal", decal=True)

S_KETER = sign("keter", 1024, 512, RED, WHITE, ("KETER", 165, 230, WHITE), ("CONTAINMENT CELL 01", 330, 72, WHITE),
               ("CLEARANCE 4 REQUIRED", 425, 54, YELLOW))
S_LOCK = sign("airlock", 1024, 512, YELLOW, BLACK, ("AIRLOCK", 120, 150, BLACK), ("ONE DOOR OPENS AT A TIME", 250, 60, BLACK),
              ("SWIPE ONCE  -  STAND CLEAR", 335, 56, BLACK), ("WAIT 5 SECONDS", 415, 56, BLACK))
S_CHECK = sign("checkpoint", 1024, 256, BLACK, YELLOW, ("CHECKPOINT  -  SHOW ID", 128, 68, WHITE))
S_OBS = sign("observation", 1024, 256, BLACK, WHITE, ("OBSERVATION  -  LEVEL 3", 128, 66, WHITE))
S_EYES = sign("eyes", 512, 512, WHITE, RED, ("DO NOT", 95, 100, RED), ("LOOK", 215, 150, BLACK), ("AWAY", 345, 150, BLACK),
              ("2 STAFF MINIMUM", 455, 44, RED))
S_DOWN = sign("lockdown", 512, 256, RED, WHITE, ("LOCKDOWN", 95, 66, WHITE), ("seals both airlock doors", 185, 34, WHITE))
S_FREE = sign("release", 512, 256, GREEN, WHITE, ("RELEASE", 95, 86, WHITE), ("scanners back on", 185, 40, WHITE))

def stain(name, colour, draw):
    """Decal that is one flat colour behind a soft hand-drawn mask."""
    mask = Image.new("L", (512, 512), 0)
    draw(ImageDraw.Draw(mask))
    im = Image.new("RGBA", (512, 512), colour)
    im.putalpha(mask.filter(ImageFilter.GaussianBlur(1.6)))
    return b.texture("keter_cell/" + name, im, decal=True)

def drag(d):                                        # a smear that thins out towards the top of the picture
    for _ in range(130):
        x, y0, y1 = R.gauss(256, 55), R.randrange(20, 250), R.randrange(300, 500)
        d.line([(x + 18 * math.sin(y / 70), y) for y in range(y0, y1, 12)], fill=R.randrange(90, 215), width=R.choice((2, 3, 5, 9, 14)))
    d.ellipse((150, 380, 370, 500), fill=225)

def splat(d):
    for _ in range(170):
        r, t = abs(R.gauss(0, 105)), R.uniform(0, math.tau)
        x, y, s = 256 + r * math.cos(t), 256 + r * math.sin(t), max(2, 34 - r / 6) * R.uniform(.4, 1.1)
        d.ellipse((x - s, y - s, x + s, y + s), fill=R.randrange(170, 235))

def claw(d):
    for k in range(4):
        for q in range(5):                          # five thinner and thinner lines make one tapered scratch
            d.line([(110 + 80 * k + 2 * q + t * .22 + 7 * math.sin(t / 60 + k), 30 + 14 * k + t)
                    for t in range(0, 400 - 25 * abs(k - 1), 10)], fill=235 - 30 * q, width=7 - q)

B_DRAG, B_SPLAT, B_CLAW = stain("drag", "#3a0504", drag), stain("splat", "#3a0504", splat), stain("claw", "#100f0f", claw)

def screen(name, back, draw):
    im = Image.new("RGB", (512, 256), back)
    d = ImageDraw.Draw(im)
    draw(d)
    for y in range(0, 256, 4):                      # scan lines
        d.line((0, y, 512, y), fill="#020809")
    return b.texture("keter_cell/" + name, im, surfaceprop="glass")

CYAN, ORANGE = "#46ebbe", "#f05a3c"
def vitals(d):
    d.text((14, 8), "CELL 01  KETER", font=font(30), fill=CYAN)
    d.text((14, 218), "PULSE: NONE   TEMP: 4C", font=font(24), fill=CYAN)
    for y, col in ((90, CYAN), (165, ORANGE)):
        d.line([(x, y + (R.randrange(-34, 34) if x % 112 < 24 else R.randrange(-2, 3))) for x in range(8, 504, 6)], fill=col, width=3)
def breach(d):
    d.text((256, 78), "RING 3 OFFLINE", font=font(48), fill="#ffe2cd", anchor="mm")
    d.text((256, 160), "SUBJECT NOT ON PAD", font=font(40), fill="#ffbe3c", anchor="mm")
def plan(d):
    d.text((12, 12), "SITE", font=font(26), fill=CYAN)
    for box in ((180, 170, 330, 240), (200, 112, 240, 168), (250, 112, 330, 168), (150, 10, 350, 110)):
        d.rectangle(box, outline=CYAN, width=3)
    d.ellipse((245, 40, 285, 80), outline=ORANGE, width=4)
    d.ellipse((322, 18, 334, 30), fill="#ff281e")   # the red dot is where the thing really is
SCREENS = [screen("scr_vitals", "#040e10", vitals), screen("scr_breach", "#600806", breach), screen("scr_plan", "#040e10", plan)]

REDLAMP = b.texture("keter_cell/redlamp", Image.new("RGB", (64, 64), "#e11c12"), surfaceprop="glass")
PAINT = b.texture("keter_cell/yellow", worn(Image.new("RGB", (256, 256), "#b08816"), 500), surfaceprop="metal")

# ================================================================ helpers
def stripes(m, lo, hi, facing=(0, 0, 1)):
    """hazard stripes; keep them .5 off the surface they lie on, or they flicker"""
    return m.rect(lo, hi, STRIPE, facing, scale=.25)

def strip(m, lo, hi):
    """16 high steel strip that shows the trim texture exactly once from bottom to top"""
    return m.box(lo, hi, TRIM, scale=(.5, 1 / 8), shift=(0, -8 * lo[2] % 128))

def surround(opening, x, y, out_, depth=6, post=12):
    """Steel posts and a striped header around an opening in an east-west wall whose face is at y.
    out_ is the side the wall looks to: 1 = north, -1 = south. Post stays under 16: scanners start there."""
    (w, h), front, m = opening, y + out_ * depth, b.mesh()
    for s in (-1, 1):
        m.box((x + s * w / 2, y, 0), (x + s * (w / 2 + post), front, h), PLATE)
    m.box((x - w / 2 - post, y, h), (x + w / 2 + post, front, h + post), PLATE)
    stripes(m, (x - w / 2 - post, front + out_ * .5, h), (x + w / 2 + post, front + out_ * .5, h + post), (0, out_, 0))
    b.add(m)

def controls(opening, x, y, out_, **kw):
    """keycard scanner to the east of an opening, on the wall face at y, looking the way the wall does"""
    b.scanner((x + opening[0] / 2 + 24, y, 50), (0, 90 * out_, 0), **kw)

def pane(lo, hi):
    b.add(b.mesh().box(lo, hi, GLASS), lightBlocking=0)

# Repeated things are prefabs: built once around (0, 0, 0), then placed with b.place(prefab, pos, angles)
TUBE, PENDANT = "models/cod4/bc/bc_militarytentceilinglight_on.mdl", "models/ares/light_c.mdl"
def lamp(radius, brightness, tint):
    """ceiling lamp and its light; the origin is on the ceiling"""
    with b.prefab() as p:
        b.prop(TUBE, (0, 0, -b.size(TUBE)[1][2]))
        b.point_light((0, 0, -16), radius, brightness, tint)
    return p
WORK, WARM, AMBER, COLD = lamp(280, 95, "#dfe9ee"), lamp(220, 85, "#ffe2b0"), lamp(240, 80, "#ffab4a"), lamp(260, 100, "#a9d4e6")

def alarm(radius, brightness):
    """red wall lamp; the origin is on the wall and it looks east, so yaw 90 hangs it on a south wall"""
    with b.prefab() as p:
        m = b.mesh().box((0, -7, -9), (3, 7, 9), STEEL)
        b.add(m.cylinder((8, 0, -6), 5, 12, REDLAMP, sides=8), collisions=False)
        b.point_light((20, 0, 0), radius, brightness, "#ff2a18")
    return p
ALARM, BIG_ALARM = alarm(170, 70), alarm(320, 85)

with b.prefab() as FLOOD:                           # hanging floodlight that shines down and to the east
    b.prop(PENDANT, (0, 0, -b.size(PENDANT)[1][2]))
    b.spot_light((0, 0, -60), (52, 0, 0), radius=560, brightness=160, tint="#dfeaf2", inner=30, outer=62)

# ================================================================ guard checkpoint: 704 x 320
with b.group():
    b.room((0, 0, 0), (704, 320, H), LAB, FL_GUARD, CEIL, outside=BUNKER, edge=PLATE, thickness=T,
           doors=[("south", AX, *ENTRY), ("north", AX, *GATE), ("north", OX, *SIDE)])
    m = b.mesh()
    # second skin that makes the entrance wall 16 thick: the door halves are 8 thick and slide into it
    m.wall((704 + T, -2 * T, 0), (-T, -2 * T, 0), H, BUNKER, thickness=T, edge=PLATE, openings=[(704 + T - AX - ENTRY[0] / 2, *ENTRY)])
    m.box((AX - ENTRY[0] / 2, -2 * T, -T), (AX + ENTRY[0] / 2, -T, 0), PLATE)          # its door sill
    for y in (0, 310):                              # dark band above the wall panels, which are 128 high
        m.box((0, y, 128), (704, y + 10, H), PLATE)
    for x in (0, 694):
        m.box((x, 10, 128), (x + 10, 310, H), PLATE)
    for y in (106, 213):                            # ceiling beams
        m.box((10, y - 8, H - 14), (694, y + 8, H), PLATE)
    b.add(m)
    m = b.mesh()
    m.pipe((10, 26, 146), (694, 26, 146), 6, TRIM, scale=.5).pipe((10, 40, 148), (694, 40, 148), 4, PLATE, scale=.5)
    b.add(m, collisions=False)

    # the lane: entrance -> walk-through detector -> outer airlock door. The rails end at y 208,
    # which leaves over 100 units to turn off to the lockers or to the booth and the observation door
    m = b.mesh().rect((AX - 72, 8, .5), (AX + 72, 208, .5), TREAD, (0, 0, 1), scale=.25)
    stripes(m, (AX - 80, 8, .5), (AX - 72, 208, .5))
    stripes(m, (AX + 72, 8, .5), (AX + 80, 208, .5))
    stripes(m, (AX - 80, 272, .5), (AX + 80, 312, .5))
    b.add(m, collisions=False)
    m = b.mesh()
    for s in (-1, 1):
        m.railing([(AX + s * 76, 12, 0), (AX + s * 76, 206, 0)], PAINT)
        m.box((AX + s * 32, 136, 0), (AX + s * 46, 168, 96), PLATE)
        m.box((AX + s * 31, 150, 20), (AX + s * 32, 154, 88), REDLAMP)
    m.box((AX - 46, 136, 96), (AX + 46, 168, 112), PLATE)
    stripes(m, (AX - 46, 135.5, 104), (AX + 46, 135.5, 112), (0, -1, 0))
    b.add(m)

    # guard booth in the south-east corner, armoured glass on two sides
    m = b.mesh()
    m.wall((432, 0, 0), (432, 176, 0), 128, PLANK, thickness=8, openings=[(24, 128, 56, 44)])
    m.wall((440, 176, 0), (704, 176, 0), 128, PLANK, thickness=8, openings=[(16, 128, 56, 44), (168, 56, 104)])
    m.box((424, 16, 42), (452, 160, 46), STEEL)     # counter through the window, 2 above the sill
    m.box((424, 0, 128), (704, 184, 134), PLATE)    # roof
    b.add(m)
    pane((435, 24, 46), (437, 152, 100))
    pane((456, 171, 44), (584, 173, 100))
    DESK, MONITOR = "models/props_interiors/desk_metal.mdl", "models/props_office/computer_monitor02.mdl"
    RACK, CRT = "models/props_lab/server_rack.mdl", "models/props_wasteland/controlroom_monitor001a.mdl"
    CHAIR, BOARD = "models/ares/chair_b.mdl", "models/props_lab/clipboard.mdl"
    top = b.surfaces(DESK)[-1]                      # the guard sits east of the desk and looks west, out of the window
    b.prop(DESK, (474, 88, 0), face="east", on_floor=True)
    b.prop(MONITOR, (470, 66, top), (0, 12, 0), skin=5, on_floor=True)
    b.prop(MONITOR, (468, 106, top), (0, -8, 0), skin=4, on_floor=True)
    b.prop("models/elan/rooms/props/keyboard.mdl", (485, 86, top), face="east", on_floor=True)
    b.prop("models/griim/foodpack/coffee_large.mdl", (480, 122, top), on_floor=True)
    b.prop(BOARD, (446, 134, 46), (0, 84, 0), on_floor=True)
    b.prop(CHAIR, (514, 92, 0), (0, 170, 0), on_floor=True)
    for x in (566, 608):
        b.prop(RACK, (x, 20, 0), face="north", on_floor=True)
    b.prop("models/cheddar/scp_drawer/full_cabinet_2.mdl", (690, 60, 0), face="west", center=True, on_floor=True)
    b.prop("models/props_interiors/corkboardverticle01.mdl", (703, 118, 76), face="west")

    # west side: lockers, bench, water. East side: waiting bench
    for y in (48, 114):
        b.prop("models/props/de_nuke/hr_nuke/nuke_locker/nuke_lockers_row.mdl", (12, y, 0), face="east", on_floor=True)
    b.prop("models/props/de_train/lockerbench.mdl", (64, 84, 0), on_floor=True)
    b.prop("models/props_office/waterdispencer.mdl", (10, 182, 0), face="east", on_floor=True)
    b.prop("models/props_interiors/trashcan01.mdl", (20, 292, 0), on_floor=True)
    b.prop("models/static_props/waiting_bench_01.mdl", (686, 248, 0), face="west", on_floor=True)
    b.prop("models/props/threshold/misc_fusebox5.mdl", (346, 314, 142), face="south")
    b.decal(S_KETER, (440, 320, 84), "south", 96, 48)
    b.decal(S_LOCK, (108, 320, 84), "south", 88, 44)
    b.decal(S_OBS, (OX, 310, 143), "south", 80, 20)
    b.decal(S_CHECK, (520, 176, 114), "north", 88, 22)
    b.decal("decals/signs/notice_vert_nofooddrink", (0, 232, 72), "east", 22.7, 45.3)
    b.decal("decals/plugsocket01", (0, 266, 18), "east", 12, 12)

    for x, y in ((70, 160), (AX, 60), (AX, 254), (400, 254), (580, 254)):
        b.place(WORK, (x, y, H))
    for x in (512, 632):
        b.place(WARM, (x, 96, 128))
    for s in (-1, 1):
        b.place(ALARM, (AX + s * 112, 310, 142), (0, 270, 0))

# ================================================================ airlock: 224 x 256
with b.group():
    b.room((112, AY0, 0), (336, AY1, H), PLANK, FL_PLATE, PLATE, outside=BUNKER, edge=PLATE, thickness=T,
           doors=[("south", AX, *GATE), ("north", AX, *GATE)], windows=[("east", 464, 112, 48, 44)])
    pane((343, 408, 44), (345, 520, 92))            # window to the observation room
    m = b.mesh()
    for y in (384, 544):                            # ribs that arch over the chamber
        m.box((112, y - 8, 0), (124, y + 8, H), PLATE)
        m.box((324, y - 8, 0), (336, y + 8, H), PLATE)
        m.box((124, y - 8, H - 16), (324, y + 8, H), PLATE)
    for y in (450, 482, 514):                       # decontamination tanks along the west wall
        m.cylinder((130, y, 0), 15, 8, STEEL, sides=12)
        m.cylinder((130, y, 8), 14, 92, PANEL, sides=12, scale=.5)
        m.cylinder((130, y, 62), 14.5, 8, STRIPE, sides=12, scale=.25)
        m.cylinder((130, y, 100), 8, 8, STEEL, sides=12)
        m.pipe((130, y, 108), (130, y, 140), 2, STEEL)
    b.add(m)
    m = b.mesh()
    for x in (130, 316):                            # supply pipes, and spray bars between them
        m.pipe((x, AY0, 140), (x, AY1, 140), 5, TRIM, scale=.5)
    for y in (424, 464, 504):
        m.beam((130, y, 140), (316, y, 140), 4, STEEL)
        for x in range(164, 300, 30):
            m.cylinder((x, y, 131), 3, 7, "black", sides=6)
    m.rect((AX - 56, 400, .5), (AX + 56, 528, .5), "metal/metalgrate004a", (0, 0, 1), scale=.6)
    stripes(m, (AX - 56, AY0 + 12, .5), (AX + 56, AY0 + 40, .5))
    stripes(m, (AX - 56, AY1 - 40, .5), (AX + 56, AY1 - 12, .5))
    b.add(m, collisions=False)
    b.decal(S_EYES, (112, 404, 70), "east", 28, 28)
    b.decal("decals/decalsigncaution001b", (112, 404, 104), "east", 24, 24)
    b.decal(S_LOCK, (138, AY1, 84), "south", 44, 22)
    b.decal(B_DRAG, (AX + 24, 490, .5), "up", 60, 120, turn=90)
    b.place(AMBER, (AX, 444, H))
    b.place(AMBER, (AX, 484, H))
    b.place(ALARM, (124, 384, 118))
    b.place(ALARM, (324, 544, 118), (0, 180, 0))

# ================================================================ doors, scanners, lockdown
# Airlock: b.airlock() closes the open door first and opens the other one 5 seconds later, which is the proven
# time for bunker_double at its default speed. Nothing else in the scene ever opens these two doors.
with b.group():
    b.doorway("bunker_double", (AX, 328, 0), wall="x", name="airlock_outer")
    b.doorway("bunker_double", (AX, 600, 0), wall="x", name="airlock_inner")
    cycle = b.airlock("airlock", "airlock_outer", "airlock_inner", (AX, 464, 200), delay=5)     # both start closed
    swipe = dict(name="airlock_scanner", clearance=4, style=3, outputs=[out(cycle, "Trigger")])
    for y, side in ((320, -1), (AY0, 1), (AY1, -1), (CY0, 1)):      # checkpoint, chamber twice, cell landing
        surround(GATE, AX, y, side)
        controls(GATE, AX, y, side, **swipe)

    # LOCKDOWN stops the scanners and closes both doors. A cycle that is already running still opens its door
    # up to 5 s later, so both are closed again after 6 s, and RELEASE waits 7 s so it cannot run into that.
    # Known limit: if the outer door was open at LOCKDOWN, the first swipe after RELEASE opens the inner one.
    # The button model reaches 6.3 behind its origin
    b.button((468, 6.3, 52), (0, 90, 0), st_cooldown=2, outputs=[
        out("airlock_scanner", "Disable", message="LOCKDOWN"),
        *[out(door, "SetDoorClosed", delay=t) for door in ("airlock_outer", "airlock_inner") for t in (0, 6)]])
    b.button((508, 6.3, 52), (0, 90, 0), st_cooldown=2, outputs=[out("airlock_scanner", "Enable", delay=7)])
    b.decal(S_DOWN, (468, 0, 74), "north", 32, 16)
    b.decal(S_FREE, (508, 0, 74), "north", 32, 16)

with b.group():                                     # these two open for 5 s; going out needs no clearance (0)
    b.doorway("hcz", (AX, -T, 0), wall="x", name="entrance")
    surround(ENTRY, AX, -2 * T, -1)
    b.point_light((AX, -80, 116), radius=300, brightness=130)
    surround(ENTRY, AX, 0, 1)
    controls(ENTRY, AX, -2 * T, -1, door="entrance", auto_close=5, clearance=2)
    controls(ENTRY, AX, 0, 1, door="entrance", auto_close=5, clearance=0)
    b.doorway("lcz", (OX, 328, 0), wall="x", name="observation_door")
    surround(SIDE, OX, 320, -1)
    surround(SIDE, OX, AY0, 1)
    controls(SIDE, OX, 320, -1, door="observation_door", auto_close=5, clearance=3)
    controls(SIDE, OX, AY0, 1, door="observation_door", auto_close=5, clearance=0)

# ================================================================ observation room: 352 x 256
with b.group():
    b.room((352, AY0, 0), (704, AY1, H), PANEL, FL_GUARD, CEIL, outside=BUNKER, edge=PLATE, thickness=T,
           doors=[("south", OX, *SIDE)], windows=[("north", WX, WW, WH, WZ), ("west", 464, 112, 48, 44)])
    x0, x1 = WX - WW / 2, WX + WW / 2
    m = b.mesh()
    strip(m, (698, AY0, 0), (704, AY1, 16))         # skirting
    strip(m, (352, AY0, 0), (358, AY1, 16))
    m.box((352, 568, H - 28), (704, AY1, H), PLATE)                 # lowered soffit over the window
    stripes(m, (352, 567.5, H - 28), (704, 567.5, H - 20), (0, -1, 0))
    for y in (416, 500):
        m.box((352, y - 6, H - 12), (704, y + 6, H), PLATE)
    for k in range(4):                              # window frame in the middle of the 16 thick wall
        x = x0 + 4 + k * (WW - 8) / 3
        m.box((x - 4, 596, WZ), (x + 4, 604, WZ + WH), STEEL)
    for z in (WZ, WZ + WH - 4):
        m.box((x0, 596, z), (x1, 604, z + 4), STEEL)
    b.add(m)
    pane((x0 + 2, 599, WZ + 2), (x1 - 2, 601, WZ + WH - 2))         # its edges end inside the frame

    # control console under the window; its top slopes from (y 546, z 32) up to (y 584, z 46)
    m, up = b.mesh(), (0, -14, 38)                  # up = the direction the slope faces
    on = lambda x, t, lift=.5: (x, 546 + 38 * t, 32 + 14 * t + lift)                # point t = 0..1 up the slope
    def on_slope(x, w, t0, t1, mat, **kw):
        m.face([on(x, t0), on(x + w, t0), on(x + w, t1), on(x, t1)], mat, up, **kw)
    m.box((x0, 546, 0), (x1, AY1, 32), PLATE, skip=["top"])
    m.box((x0, 584, 32), (x1, AY1, 46), PLATE)
    m.face([on(x0, 0, 0), on(x1, 0, 0), on(x1, 1, 0), on(x0, 1, 0)], STEEL, up)
    for x, side in ((x0, -1), (x1, 1)):
        m.face([(x, 546, 32), (x, 584, 32), (x, 584, 46)], PLATE, (side, 0, 0))
    for k, picture in enumerate(SCREENS):
        x = x0 + 18 + 92 * k
        on_slope(x, 60, .2, .9, picture, fit=True)
        for j in range(4):                          # buttons beside the screen
            t = .3 + .3 * (j // 2)
            on_slope(x + 65 + 5 * (j % 2), 3.5, t, t + .12, (REDLAMP, STRIPE)[j % 2], scale=.1)
    b.add(m)
    b.prop(CHAIR, (432, 522, 0), (0, 84, 0), on_floor=True)
    b.prop(CHAIR, (536, 514, 0), (0, 112, 0), on_floor=True)

    # east wall: machines. South wall: records, coffee
    for y in (444, 538):
        b.prop("models/props_lab/servers.mdl", (683, y, 0), face="west", center=True, on_floor=True)
    b.prop("models/props/cs_office/file_cabinet1_group.mdl", (394, 351, 0), face="north", on_floor=True)
    TABLE = "models/props_office/commercial_kitchen_table_003.mdl"
    top = b.surfaces(TABLE)[-1]
    b.prop(TABLE, (482, 351, 0), (0, 90, 0), on_floor=True)
    b.prop("models/props_lab/reciever01b.mdl", (464, 351, top), (0, 84, 0), on_floor=True)
    b.prop("models/props_biotec/coffeemachine.mdl", (504, 350, top), face="north", on_floor=True)
    b.prop("models/griim/foodpack/coffee_small.mdl", (485, 358, top), on_floor=True)
    b.prop(BOARD, (449, 356, top), (0, 100, 0), on_floor=True)
    b.prop("models/props/cs_office/trash_can.mdl", (536, 350, 0), (0, 95, 0), on_floor=True)
    for x in (412, 628):                            # their brackets are bolted to the front of the soffit
        b.prop(CRT, (x, 550, 128), face="south")
    b.decal("decals/offwhtbrda", (482, AY0, 92), "north", 89.6, 44.8)
    b.decal(S_EYES, (352, 552, 88), "east", 32, 32)
    for x, y in ((450, 458), (600, 458), (OX, 376)):
        b.place(COLD, (x, y, H))
    b.point_light((WX, 560, 62), 130, 35, CYAN)     # glow of the screens
    b.sound("ambient/electrical/fluorescent_lights_001.wav", (600, 456, 140), 220, .2)

# ================================================================ the cell: 832 x 640, 352 high
with b.group():
    # One copy of the stained wall texture (2.75 x 128 = 352) runs the full height, dark at the top.
    # The airlock door is a "window" here, because it starts 96 above the floor of the cell
    b.room((CX0, CY0, PIT), (CX1, CY1, TOP), STAIN, FL_CELL, BUNKER, outside=BUNKER, edge=PLATE, thickness=T,
           windows=[("south", AX, *GATE, -PIT), ("south", WX, WW, WH, WZ - PIT)], wall_kw=dict(scale=2.75))
    m = b.mesh()
    # steel ribs up the walls and across the ceiling; they reach 1 into the wall, so their backs do not share
    # a plane with the backs of the girders that cross them
    for y in (768, 928, 1088):
        for x in (CX0 - 1, CX1 - 20):
            m.box((x, y - 12, PIT), (x + 21, y + 12, TOP), PLATE)
        m.box((CX0 + 20, y - 12, TOP - 28), (CX1 - 20, y + 12, TOP), PLATE)
    for x in (80, 272, 464, 656):
        m.box((x - 12, CY1 - 20, PIT), (x + 12, CY1 + 1, TOP), PLATE)
    for lo, hi in (((CX0, CY0), (CX0 + 10, CY1)), ((CX1 - 10, CY0), (CX1, CY1)), ((CX0 + 10, CY1 - 10), (CX1 - 10, CY1)),
                   ((CX0 + 10, CY0), (84, CY0 + 10)), ((364, CY0), (CX1 - 10, CY0 + 10))):
        strip(m, (*lo, -16), (*hi, 0))              # girder ring at the height of the landing
    b.add(m)
    m = b.mesh()                                    # hazard border around the floor
    stripes(m, (CX0 + 20, CY1 - 44, PIT + .5), (CX1 - 20, CY1 - 20, PIT + .5))
    for x in (CX0 + 20, CX1 - 44):
        stripes(m, (x, CY0, PIT + .5), (x + 24, CY1 - 44, PIT + .5))
    b.add(m, collisions=False)

    # landing in front of the airlock, and stairs down
    foot = 740 + 12 * 14                            # y where 12 steps of 14 end
    m = b.mesh().box((88, CY0, PIT), (360, 736, 0), {"top": FL_PLATE, "side": BUNKER})
    strip(m, (84, 736, -16), (364, 740, 0))
    strip(m, (84, CY0, -16), (88, 736, 0))
    strip(m, (360, CY0, -16), (364, 736, 0))
    m.stairs((AX, foot, PIT), "south", 112, 96, 12, TREAD, run=14, scale=.25)
    stripes(m, (AX - 56, 712, .5), (AX + 56, 736, .5))
    for side in (-1, 1):                            # along the edge, to the stairs, and down
        edge, stair = AX + side * 133, AX + side * 58
        m.railing([(edge, CY0 + 2, 0), (edge, 737, 0), (stair, 737, 0), (stair, foot, PIT)], PAINT, width=3)
    b.add(m)
    b.decal(S_KETER, (AX, CY0, 172), "north", 144, 72)

    # containment pad: two octagonal steps, a plinth, and a ring of posts with armoured glass between them
    def octagon(r):
        return [(PX + r * math.cos(math.radians(45 * k + 22.5)), PY + r * math.sin(math.radians(45 * k + 22.5))) for k in range(8)]
    base, ring = PIT + 24, octagon(148)
    m = b.mesh()
    m.prism(octagon(196), PIT, PIT + 12, STRIPE, top=FL_PLATE, bottom="", scale=.25)
    m.prism(octagon(160), PIT + 12, base, TRIM, top=TREAD, bottom="", scale=.25)
    m.prism(octagon(60), base, base + 6, STRIPE, top=PLATE, bottom="", scale=.25)
    for x, y in ring:
        m.cylinder((x, y, base), 6, 116, PLATE, sides=8)
        m.cylinder((x, y, base + 116), 8, 6, STRIPE, sides=8, scale=.25)
    b.add(m)
    m = b.mesh()
    for k in (1, 2, 3, 4, 6, 7):                    # side 5 is the way in from the stairs, side 0 has burst
        m.beam((*ring[k], base + 56), (*ring[(k + 1) % 8], base + 56), 1, GLASS, height=104)
    b.add(m, lightBlocking=0)

    # the burst panel (it faced north-east): jagged rests in the frame, shards thrown outwards
    (ax, ay), (bx, by) = ring[0], ring[1]
    nx, ny = math.cos(math.radians(45)), math.sin(math.radians(45))
    m = b.mesh()
    for tri in (((0, 4), (.42, 4), (0, 88)), ((1, 4), (.55, 4), (1, 60)), ((0, 108), (.3, 108), (0, 92)), ((1, 108), (.62, 108), (1, 78))):
        for side in (1, -1):                        # faces are one-sided, so glass needs two
            m.face([(ax + (bx - ax) * t, ay + (by - ay) * t, base + z) for t, z in tri], GLASS, (side * nx, side * ny, 0))
    for _ in range(22):
        far, along, size, turn = R.uniform(70, 150), R.gauss(0, 32), R.uniform(3, 11), R.uniform(0, math.tau)
        x, y = (ax + bx) / 2 + nx * far - ny * along, (ay + by) / 2 + ny * far + nx * along
        m.face([(x + size * math.cos(turn + a), y + size * math.sin(turn + a), PIT + .6) for a in (0, 1.9, 3.7)], GLASS, (0, 0, 1))
    b.add(m, collisions=False, lightBlocking=0)

    # suppression rig that hangs from the ceiling over the pad
    m = b.mesh()
    m.cylinder((PX, PY, 196), 44, 60, PLATE, sides=12)
    m.cylinder((PX, PY, 184), 52, 12, STRIPE, sides=12, scale=.25)
    m.cylinder((PX, PY, 96), 16, 88, PLANK, sides=10, scale=.5)
    m.cylinder((PX, PY, 80), 34, 16, PLATE, sides=12)
    m.cylinder((PX, PY, 77), 26, 3, REDLAMP, sides=12)
    for k in range(4):                              # arms with emitters
        x, y = PX + 92 * math.cos(math.radians(45 + 90 * k)), PY + 92 * math.sin(math.radians(45 + 90 * k))
        m.beam((PX, PY, 106), (x, y, 106), 12, PLATE)
        m.cylinder((x, y, 74), 9, 44, STEEL, sides=8)
        m.cylinder((x, y, 68), 5, 6, REDLAMP, sides=8)
    b.add(m)

    # pipes and vents
    m = b.mesh()
    for x, z, r, mat in ((CX0 + 30, 150, 9, TRIM), (CX0 + 28, 126, 6, PLATE), (CX1 - 30, 168, 9, TRIM)):
        m.pipe((x, CY0, z), (x, CY1, z), r, mat, scale=.5)
    b.add(m, collisions=False)
    fill = (CX1 - CX0) / (3 * 256)                  # scale that makes three 256 long pipes reach from wall to wall
    for k in range(3):
        b.prop("models/props_mill/pipeset32d_256a.mdl", (CX0 + 256 * fill * (k + .5), CY1 - 41, 176), scale=fill)
    VENT = "models/ares/duct_a_vent.mdl"
    b.prop(VENT, (CX0 + 4, 848, 60), face="east", center=True)
    b.prop(VENT, (CX1 - 4, 1008, 60), face="west", center=True)
    b.decal("decals/csrev_concreteventa", (CX1, 848, -45), "west", 56, 56)
    for x, y in ((180, 1000), (640, 760)):
        b.decal("decals/decalmetalgrate025a", (x, y, PIT), "up", 64, 64)

    # what happened here: it broke out to the north-east and now stares up at the observation window
    b.prop("models/scp173_new/scp173_new.mdl", (712, 1176, PIT), (0, 252, 0), on_floor=True)
    b.decal(B_SPLAT, (PX + 6, PY + 8, base + 6), "up", 84, 84)
    b.decal(B_DRAG, (668, 1110, PIT), "up", 90, 170, turn=122)
    b.decal(B_SPLAT, (700, 1164, PIT), "up", 110, 110)
    b.decal(B_SPLAT, (CX1, 1164, -56), "west", 76, 76)
    b.decal(B_CLAW, (CX1, 1010, -57), "west", 72, 72)
    b.decal(B_CLAW, (560, CY1, 52), "south", 100, 100)
    b.decal(B_CLAW, (WX + 188, CY0, 42), "north", 70, 70)
    CART = "models/props_downtown/downtown_lab_tray01.mdl"
    b.prop("models/props_c17/hospital_surgerytable01.mdl", (20, 1140, PIT), (0, 72, 0), skin=1, on_floor=True)
    b.prop("models/medicmod/medical_stand/medical_stand.mdl", (58, 1086, PIT), on_floor=True)
    b.prop(CART, (244, 1130, PIT + b.size(CART)[1][1]), (0, 30, 90))         # tipped over, so it rests on its side
    b.prop("models/chernobylitepropspack/sm_utilitiestray_01c.mdl", (208, 1096, PIT), (0, 50, 0), on_floor=True)
    b.prop("models/props_junk/mopbucket02.mdl", (-22, 664, PIT), (0, 35, 0), on_floor=True)
    b.prop("models/props_junk/mop01.mdl", (-55, 706, PIT), (-13, 0, 0), on_floor=True)       # leans on the west wall
    for x, y, yaw in ((404, 650, 4), (462, 652, -7)):
        b.prop("models/props_junk/warehouse_pallet02_static.mdl", (x, y, PIT), (0, yaw, 0), on_floor=True)
    b.prop("models/props_junk/warehouse_pallet04.mdl", (722, 672, PIT), (0, 94, 0), on_floor=True)
    b.prop("models/props_construction/constructioncone_stack3.mdl", (310, 790, PIT), (0, 20, 0), on_floor=True)

    # light: hard white pools on the pad, weak fill, red alarms. The far corners stay dark
    for dx, dy in ((-190, -120), (190, -120), (190, 120), (-190, 120)):
        b.place(FLOOD, (PX + dx, PY + dy, TOP), (0, math.degrees(math.atan2(-dy, -dx)), 0))
    b.place(AMBER, (AX, 690, TOP))
    b.point_light((AX, 690, 120), 260, 70, "#ffab4a")
    for x, y in ((60, 760), (560, 700), (40, 1080)):
        b.point_light((x, y, 40), 380, 55, "#9fb4bd")
    for y in (768, 1088):
        b.place(BIG_ALARM, (CX0 + 20, y, 60))
        b.place(BIG_ALARM, (CX1 - 20, y, 60), (0, 180, 0))
    b.place(BIG_ALARM, (272, CY1 - 20, 60), (0, 270, 0))
    b.sound("vcraft/react_loop.mp3", (PX, PY, 100), 700, .25)

if __name__ == "__main__":
    b.save(HERE + "/../builds")
