#!/usr/bin/env python3
"""Snow outpost in the style of artic_site: a worked example of an OUTDOOR build.
Run it from anywhere; it writes snow_outpost.gma and snow_outpost.vscene.dat in ../builds.

    x = east, y = north, z = up; the snow lies at z = 0

              glacier wall
      +--------- fence ---------+   y  512
      | mast   [ ready | comms ]|   bunker, floor at z = 8, door at x = 0
      |  crates    apron        |   y  104 .. -96
      | parking    road   stairs|
      |            |      tower |   watch platform, deck at z = 144
      +----------[gate]---------+   y -512
                 road
"""
import math, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
from PIL import Image, ImageDraw, ImageFont
from kit import Build, out

# Outdoors the scene brings its own sun and lamps; these baking settings are the ones artic_site uses.
b = Build("snow_outpost", packs=[HERE + "/../packs"], settings={
    "bakeLightingOnSpawn": True, "includeMapLights": False, "dynamicEntityLighting": True, "lightBounces": 2,
    "lightBounceRays": 64, "maxLightGroups": 32, "visibilityCulling": True, "lightmapSmoothAngle": 40})
rng = random.Random(7)                              # fixed seed: the same drifts on every run

SNOW, ICE = "nature/snowfloor003a", "nature/snowwall003a"
CURB, ROAD = "concrete/concwsnow01", "concrete/roadparkinglot"
CONC, SMOOTH = "agency/concrete/concretewall03", "climb/concrete/concrete_brushed01"
DARK, METAL = "ttt_foundation/metal_wall_03", "ares/grey_metal"
DECK, ROOF = "bshift/bs_freightyard/bs_fy_steamtnnl_metalfloor00", "building_template/roof_template001a"
STRIPES = "bshift/bs_prototype/bs_proto_stripes_yel_lmp"
WARM, COOL, RED = (243, 225, 175), (179, 215, 236), (255, 60, 50)


def put(name, x, y, z, face=None, turn=0, **kw):
    """Prop standing on height z with its front to `face`, then turned a few degrees so it looks used."""
    e = b.prop(f"models/{name}.mdl", (x, y, z), face=face, on_floor=True, **kw)
    e["Angles"][1] += turn


def top(name, z):
    """Height of the top surface of a table or crate that stands at height z."""
    return z + b.surfaces(f"models/{name}.mdl")[-1]


# ================================================================ ground, road, glacier
with b.group():
    for x in (-1152, 0):                            # four big slabs of snow
        for y0, y1 in ((-1152, -128), (-128, 896)):
            b.add(b.mesh().box((x, y0, -16), (x + 1152, y1, 0), SNOW))

    # Road, parking, curbs and paths are thin slabs standing on the snow: (x0, y0, x1, y1, height, material).
    # The road curbs leave a gap at y -496 .. -480, where the gate slides.
    m = b.mesh()
    for x0, y0, x1, y1, h, mat in (
            (-112, -1152, 112, -96, 2, ROAD), (-608, -432, -112, -96, 2, ROAD),
            (-128, -1152, -112, -496, 5, CURB), (-128, -480, -112, -432, 5, CURB),
            (112, -1152, 128, -496, 5, CURB), (112, -480, 128, -96, 5, CURB),
            (-624, -448, -128, -432, 5, CURB), (-624, -432, -608, -96, 5, CURB), (-624, -96, -160, -80, 5, CURB),
            (-160, -96, 160, 104, 4, CURB),                                         # apron at the bunker
            (160, 16, 288, 80, 3, CURB), (288, -224, 400, 104, 1, CURB)):           # path to the stairs
        m.box((x0, y0, 0), (x1, y1, h), mat, skip=("bottom",))
    b.add(m)
    for x in (-524, -356):
        b.decal("decals/csrev_parkings", (x, -260, 2), "up", 165, 250, turn=-90)

    # Glacier: one zigzag line, repeated at four heights and pushed back a bit more each time.
    line = [(-1152, 640), (-960, 704), (-736, 736), (-512, 672), (-256, 700), (0, 672), (256, 704), (512, 672),
            (768, 720), (960, 640), (1152, 576)]
    tiers = [(0, -8), (24, 176), (72, 400), (200, 640)]                             # (push back, height)
    for (o0, z0), (o1, z1) in zip(tiers, tiers[1:]):
        m = b.mesh()
        for (xa, ya), (xb, yb) in zip(line, line[1:]):
            m.face([(xa, ya + o0, z0), (xb, yb + o0, z0), (xb, yb + o1, z1), (xa, ya + o1, z1)], ICE,
                   (0, -1, .3), scale=5, smooth=1)
        b.add(m)


def drift(x, y, r, h, sides=12):
    """Low snow drift: a steep skirt and a flat cap with an uneven outline, smooth shaded."""
    m = b.mesh()
    rays = [(math.cos(a) * r * j, math.sin(a) * r * j) for a, j in
            ((2 * math.pi * k / sides, rng.uniform(.8, 1.1)) for k in range(sides))]
    for (ax, ay), (bx, by) in zip(rays, rays[1:] + rays[:1]):
        a0, b0 = (x + ax, y + ay, 0), (x + bx, y + by, 0)
        a1, b1 = (x + ax / 2, y + ay / 2, h * .7), (x + bx / 2, y + by / 2, h * .7)
        for tri in ((a0, b0, b1), (a0, b1, a1), (a1, b1, (x, y, h))):
            m.face(tri, SNOW, (ax + bx, ay + by, r), smooth=1)
    b.add(m)


with b.group():
    for d in ((-820, -300, 190, 44), (-900, 240, 220, 60), (860, 60, 200, 50), (820, -520, 230, 56),   # outside
              (-420, -860, 210, 40), (420, -800, 180, 34), (-700, 560, 200, 60), (690, 560, 210, 54),
              (60, 660, 190, 60), (-560, 440, 110, 34), (560, 430, 100, 36), (-900, -860, 200, 46), (890, -900, 200, 40),
              (-300, 300, 80, 24), (545, 60, 90, 22), (490, 250, 80, 30), (-215, 380, 70, 34),         # in the yard
              (-215, 170, 60, 16), (400, 120, 60, 18), (-600, -20, 90, 26), (600, -200, 80, 20), (210, -330, 60, 14)):
        drift(*d)

# ================================================================ fence and gate
# Fence modules run along y with the barbed wire leaning to +x, so yaw 0 is an east side. The mesh of the
# fence stands 11 behind its origin: with origins on y = -512 the wire netting is at y = -501.
FENCE = "models/props_wasteland/exterior_fence002e.mdl"             # 512 long
FENCE_HALF = "models/props_wasteland/exterior_fence002d.mdl"        # 256 long
with b.group():
    for s in (-256, 256):
        b.prop(FENCE, (640, s, 0), (0, 0, 0), on_floor=True, st_serverside=True)
        b.prop(FENCE, (-640, s, 0), (0, 180, 0), on_floor=True, st_serverside=True)
        b.prop(FENCE, (s * 1.5, 512, 0), (0, 90, 0), on_floor=True, st_serverside=True)
        b.prop(FENCE, (s * 1.5, -512, 0), (0, -90, 0), on_floor=True, st_serverside=True)
    b.prop(FENCE_HALF, (0, 512, 0), (0, 90, 0), on_floor=True, st_serverside=True)

# The gate is a fence module used as a door. It stands on a rail just inside the fence and slides west.
GATE, RAIL_Y, RAIL_TOP = "models/props_wasteland/exterior_fence001b.mdl", -489, 4
with b.group():
    m = b.mesh()
    m.box((-390, RAIL_Y - 4, 0), (130, RAIL_Y + 4, RAIL_TOP), METAL, skip=("bottom",))
    for x in (-133, 133):                                           # posts, clear of the moving gate
        m.box((x - 6, -511, 0), (x + 6, -497, 124), DARK, skip=("bottom",))
        m.box((x - 12, -518, 0), (x + 12, -500, 16), SMOOTH, skip=("bottom",))
        m.box((x - 7, -512, 40), (x + 7, -496, 72), STRIPES, scale=.25)
    b.add(m)
    lo = b.size(GATE)[0]
    b.door(GATE, (0, RAIL_Y - 10.6, RAIL_TOP - lo[2]), (0, -90, 0), slide=(0, -250, 0), name="yard_gate", sounds={
        "open": "doors/door_chainlink_move1.wav", "opened": "doors/door_chainlink_close2.wav",
        "close": "doors/door_chainlink_move1.wav", "closed": "doors/door_chainlink_close2.wav"})


def sign(name, title, text, bg, fg):
    """A painted sign, 2:1, made into a material."""
    im = Image.new("RGB", (512, 256), bg)
    d = ImageDraw.Draw(im)
    d.rectangle((8, 8, 503, 247), outline=fg, width=6)
    d.text((256, 92), title, font=ImageFont.load_default(80), fill=fg, anchor="mm")
    d.text((256, 180), text, font=ImageFont.load_default(42), fill=fg, anchor="mm")
    return b.texture("snow_outpost/" + name, im, "metal")


NAME = sign("sign_name", "OUTPOST 7", "RESTRICTED AREA", (28, 46, 66), (235, 240, 245))
GATE_SIGN = sign("sign_gate", "GATE", "OPEN / CLOSE", (220, 180, 30), (20, 20, 20))
with b.group():
    # One button on a post outside and one inside. Each press moves the gate the other way, so it can stay
    # open for vehicles. The button reaches 6.3 behind its origin and its middle is 2.4 beside it.
    for y, s, side, yaw in ((-590, -1, "south", 270), (-440, 1, "north", 90)):
        m = b.mesh().box((168, y - 5, 0), (184, y + 5, 60), DARK)
        m.box((162, y - 9, 0), (190, y + 9, 6), SMOOTH, skip=("bottom",))
        m.box((174, y - 2, 60), (178, y + 2, 66), METAL)
        m.box((160, y - 1, 66), (192, y + 1, 82), {side: GATE_SIGN, "default": METAL}, fit=True)
        b.add(m)
        b.button((176 + 2.4 * s, y + s * 11.3, 50), (0, yaw, 0), outputs=[out("yard_gate", "ToggleDoor")], st_cooldown=4)
    m = b.mesh().box((208, -566, 60), (316, -563, 114), {"south": NAME, "default": METAL}, fit=True)
    for x in (214, 310):
        m.box((x - 3, -563, 0), (x + 3, -557, 112), METAL, skip=("bottom",))
    b.add(m)

# ================================================================ bunker: rooms
F, H, TOP = 8, 136, 168                             # floor, ceiling (128 above it), top of the outer shell
S, N = 160, 416                                     # inside of the south and north walls
A0, A1, B0, B1 = -160, 160, 168, 424                # inside of the ready room (A) and the comms room (B), west to east
DOOR_Y = 336                                        # middle of the door between them
MID = S - 4                                         # halfway through the south wall
main, inner = b.opening("bunker_double"), b.opening("steel_single")
with b.group():
    b.room((A0, S, F), (A1, N, H), CONC, "ares/tile_a", SMOOTH, edge=SMOOTH,
           doors=[("south", 0, *main), ("east", DOOR_Y, *inner)])
    b.room((B0, S, F), (B1, N, H), CONC, "lab/labfloor02", SMOOTH, edge=SMOOTH, sides="nse",    # A owns the shared wall
           windows=[("south", 296, 144, 28, 48)])
    m = b.mesh()
    for x0, x1 in ((A0, A1), (B0, B1)):             # ceiling beams
        for y in (232, 344):
            m.box((x0, y - 6, H - 10), (x1, y + 6, H), DARK, skip=("top",))
    for x0, y0, x1, y1 in (                         # plinth, 3 thick and 10 high, interrupted at the doors
            (A0, S, -57, S + 3), (57, S, A1, S + 3), (A0, N - 3, A1, N), (A0, S + 3, A0 + 3, N - 3),
            (A1 - 3, S + 3, A1, DOOR_Y - 36), (A1 - 3, DOOR_Y + 36, A1, N - 3),
            (B0, S, B1, S + 3), (B0, N - 3, B1, N), (B1 - 3, S + 3, B1, N - 3),
            (B0, S + 3, B0 + 3, DOOR_Y - 36), (B0, DOOR_Y + 36, B0 + 3, N - 3)):
        m.box((x0, y0, F), (x1, y1, F + 10), DARK, skip=("bottom",))
    b.add(m)
    m = b.mesh()                                    # heating pipes along the west wall
    for z in (H - 16, H - 26):
        m.pipe((A0 + 8, S, z), (A0 + 8, N, z), 4, METAL)
    b.add(m)

# ================================================================ bunker: outer shell
X0, X1, Y0, Y1 = A0 - 8, B1 + 8, S - 8, N + 8       # outside of the room walls


def lean(z):
    """How far the shell stands in front of the room walls at height z: 40 at the ground, 8 at the roof."""
    return 40 - 32 * z / TOP


with b.group():
    m = b.mesh()
    def south(xa, xb, z0, z1):
        """Part of the sloped front. xa or xb None means: up to the slanted corner of the building."""
        left = lambda z: X0 - lean(z) if xa is None else xa
        right = lambda z: X1 + lean(z) if xb is None else xb
        m.face([(left(z0), Y0 - lean(z0), z0), (right(z0), Y0 - lean(z0), z0),
                (right(z1), Y0 - lean(z1), z1), (left(z1), Y0 - lean(z1), z1)], DARK, (0, -1, .2))
    south(None, -64, 0, TOP); south(-64, 64, 112, TOP); south(64, 216, 0, TOP)      # around the door
    south(216, 376, 0, 50); south(216, 376, 92, TOP); south(376, None, 0, TOP)      # around the firing slit
    a, c = lean(0), lean(TOP)                       # the other three sides are one face each
    low = [(X0 - a, Y0 - a, 0), (X0 - a, Y1 + a, 0), (X1 + a, Y1 + a, 0), (X1 + a, Y0 - a, 0)]
    high = [(X0 - c, Y0 - c, TOP), (X0 - c, Y1 + c, TOP), (X1 + c, Y1 + c, TOP), (X1 + c, Y0 - c, TOP)]
    for k, facing in enumerate(((-1, 0, .2), (0, 1, .2), (1, 0, .2))):
        m.face([low[k], low[k + 1], high[k + 1], high[k]], DARK, facing)
    b.add(m)
    b.add(b.mesh().box((X0 - 24, Y0 - 24, TOP), (X1 + 24, Y1 + 24, TOP + 16), {"default": SMOOTH, "top": SNOW}))

    m = b.mesh()                                    # entrance: jambs, infill over the door, lintel, step
    for s in (-1, 1):
        m.box((s * 45, 96, 0), (s * 80, Y0, 116), SMOOTH, skip=("bottom",))
    m.box((-45, Y0 - 1, F + main[1]), (45, Y0, 116), SMOOTH)
    m.box((-80, 92, 116), (80, Y0, 132), SMOOTH)
    m.rect((-80, 91.5, 118), (80, 91.5, 130), STRIPES, (0, -1, 0), scale=.25)
    m.box((-45, 96, 0), (45, Y0, F), CURB, skip=("bottom",))
    b.add(m)

    m = b.mesh()                                    # concrete hood around the firing slit, and buttresses
    for x0, x1, z0, z1 in ((212, 224, 40, 100), (368, 380, 40, 100), (224, 368, 40, 56), (224, 368, 84, 100)):
        m.box((x0, 104, z0), (x1, Y0, z1), SMOOTH)
    for x in (-148, 148, 440):
        m.box((x - 10, 92, 0), (x + 10, Y0, TOP), SMOOTH, skip=("bottom",))
    b.add(m)
    b.add(b.mesh().box((224, MID - 1, 56), (368, MID + 1, 84), "resort/glass/glass01a"), lightBlocking=0)

    # Stained vent on the slope: a decal's angles point INTO the surface, here north and slightly down.
    b.decal("decals/csrev_concreteventa", (-110, Y0 - lean(80), 80), (math.degrees(math.atan(32 / TOP)), 90, 0), 32, 64)
    # Ventilation cowl on the roof: a wall vent needs a wall, so it gets a concrete box with a lid.
    R = TOP + 16
    m = b.mesh().box((280, 280, R), (320, 320, R + 30), SMOOTH, skip=("bottom",))
    b.add(m.box((276, 276, R + 30), (324, 324, R + 34), {"default": METAL, "top": SNOW}))
    b.prop("models/props/de_nuke/hr_nuke/airduct_hvac_001/airduct_hvac_002b_sidevent_b.mdl", (300, 280, R + 16),
           face="south", scale=2)

# ================================================================ doors
b.doorway("bunker_double", (0, MID, F), wall="x", name="bunker_door")
b.doorway("steel_single", ((A1 + B0) / 2, DOOR_Y, F), wall="y", name="comms_door", opens_to="east", usable=True)
# Both pads trigger one relay: it opens the door, closes it after 6 s and ignores presses until then.
cycle = b.door_cycle("bunker_door", 6, (0, 180, 120))
for pos, yaw in (((68, 96, 56), 270), ((72, S, 56), 90)):
    b.button(pos, (0, yaw, 0), model="models/props/keycard_scanner_half_nowire_fd1.mdl", outputs=[out(cycle, "Trigger")],
             st_press_sound="vwar/scp/keycard_access.wav", st_locked_sound="vwar/scp/keycard_denied.wav")

# ================================================================ lamps used in several places
TUBE = "models/cod4/bc/bc_militarytentceilinglight_on.mdl"


def tube_lamp(**light):
    """Prefab: ceiling tube with its light, hanging from z = 0."""
    with b.prefab() as p:
        b.prop(TUBE, (0, 0, -b.size(TUBE)[1][2]))
        b.point_light((0, 0, -24), **light)
    return p


warm_lamp, cool_lamp = tube_lamp(radius=280, brightness=100, tint=WARM), tube_lamp(radius=280, brightness=110, tint=COOL)
for x, lamp in ((-80, warm_lamp), (80, warm_lamp), (232, cool_lamp), (360, cool_lamp)):
    b.place(lamp, (x, 288, H), (0, 90, 0))

# ================================================================ furniture
# Things against a wall stay 3 away from it, because of the plinth.
TABLE, DESK = "props/cs_militia/wood_table", "props_interiors/desk_metal"
CUPBOARD = "props/de_nuke/hr_nuke/nuke_office_desk/nuke_office_cupboard"
with b.group():                                     # ready room: lockers west, table north-east, coffee by the door
    for y in (252, 316, 380):
        put("props/de_nuke/hr_nuke/nuke_locker/nuke_lockers_row", A0 + 13, y, F, "east")
    put("props/de_train/locker_bench_new", -96, 310, F)
    put("props/threshold/labcoatroom_hanger", -50, 397, F)
    put(TABLE, 72, 380, F)
    t = top(TABLE, F)
    put("ares/chair_c", 50, 346, F, "north", 8); put("ares/chair_c", 98, 342, F, "north", -14)
    put("griim/foodpack/coffee_large", 52, 372, t); put("griim/foodpack/coffee_small", 94, 388, t)
    put("foodnhouseholditems/mcdburger", 68, 384, t); put("ares/ashtray", 82, 374, t)
    put("props_office/waterdispencer", 148, 250, F, "west")
    put(CUPBOARD, 125, 184, F, "north"); put("props_biotec/coffeemachine", 125, 184, top(CUPBOARD, F), "north")
    put("elan/rooms/props/trash_bin", -142, 171, F, "north")
    b.prop("models/props_interiors/corkboardverticle01.mdl", (40, N, 86), face="south")
    b.prop("models/props/de_nuke/clock.mdl", (-60, N, 112), face="south")
    b.prop("models/props/de_nuke/hr_nuke/signs/sign_authorised_personel_001.mdl", (A1, DOOR_Y - 58, 78), face="west")
with b.group():                                     # comms room: racks north, desks east, stores west; slit kept free
    put("props_lab/server_rack", 226, 393, F, "south"); put("props_lab/servers", 298, 399, F, "south")
    put("props/cs_office/file_cabinet1_group", 382, 399, F, "south")
    t = top(DESK, F)
    for y, turn in ((302, 10), (222, -12)):         # two work places, used from the west side
        put(DESK, 405, y, F, "west")
        put("props_office/computer_monitor02", 408, y + 10, t, "west", turn, skin=1)
        put("elan/rooms/props/keyboard", 393, y + 10, t, "west", turn / 3)
        put("ares/chair_b", 364, y + 4, F, "east", turn)
    for z in (t, t + 6.9):                          # two receivers on top of each other
        put("props_lab/reciever01b", 407, 279, z, "west")
    put("props/lamps/desklamp01", 410, 203, t, "west", -20); put("props_lab/clipboard", 396, 212, t, "west", 15)
    put("props_furniture/embassy_office_shelves_i", B0 + 20, 205, F, "east")
    put("illusion/eftcontainers/medscase", 262, 176, F, turn=5)
    b.prop("models/ares/duct_a_vent.mdl", (B0, 192, 108), face="east")
    b.prop("models/models/props/de_nuke/hr_nuke/wires_001/wires_001a_256.mdl", ((B0 + B1) / 2, 405, H - 2), center=True)
    b.decal("decals/offwhtbrda", (B1, 262, 100), "west", 96, 48)
    b.sound("ambient/electrical/fluorescent_lights_001.wav", (300, 380, 90), 220, .15)

# ================================================================ watch platform
Z, PX0, PX1, PY0, PY1 = 144, 288, 608, -480, -224   # deck height and outline
PXM = (PX0 + PX1) // 2
with b.group():
    m = b.mesh()                                    # deck on a frame of girders, legs with concrete feet
    m.box((PX0, PY0, Z - 4), (PX1, PY1, Z), {"top": DECK, "bottom": DARK, "side": METAL})
    for y in (PY0, PY1 - 8):
        m.box((PX0, y, Z - 16), (PX1, y + 8, Z - 4), DARK, skip=("top",))
    for x in (PX0, PXM - 4, PX1 - 8):
        m.box((x, PY0 + 8, Z - 16), (x + 8, PY1 - 8, Z - 4), DARK, skip=("top",))
    for x in (PX0 + 8, PXM, PX1 - 8):
        for y in (PY0 + 8, PY1 - 8):
            m.box((x - 6, y - 6, 0), (x + 6, y + 6, Z - 16), DARK, skip=("bottom", "top"))
            m.box((x - 14, y - 14, 0), (x + 14, y + 14, 10), SMOOTH, skip=("bottom",))
    b.add(m)
    m = b.mesh()                                    # cross braces: west, east and two on the south side
    for (xa, ya), (xb, yb) in (((PX0 + 8, PY0 + 12), (PX0 + 8, PY1 - 12)), ((PX1 - 8, PY0 + 12), (PX1 - 8, PY1 - 12)),
                               ((PX0 + 12, PY0 + 8), (PXM - 4, PY0 + 8)), ((PXM + 4, PY0 + 8), (PX1 - 12, PY0 + 8))):
        m.beam((xa, ya, 14), (xb, yb, Z - 20), 4, METAL)
        m.beam((xb, yb, 14), (xa, ya, Z - 20), 4, METAL)
    b.add(m)

    # Open metal stairs, climbing south to the deck. m.stairs() makes solid ones, so the treads are boxes.
    # The front edges of all treads lie on one line; stringers and handrails follow it.
    SX, HALF, STEPS, RUN = 344, 40, 12, 14          # centre, half the width; 12 steps of 12 up and 14 forward
    rise = Z / STEPS
    nose = lambda k: (PY1 + RUN * (STEPS - k), rise * k)    # (y, z) on that line; k = 0 is the ground, STEPS the deck
    m = b.mesh()
    for k in range(1, STEPS):
        y, z = nose(k)
        m.box((SX - HALF, y - RUN - 2, z - 3), (SX + HALF, y, z), {"top": DECK, "default": METAL})
    for x in (SX - HALF - 2, SX + HALF + 2):
        (ya, za), (yb, zb) = nose(0), nose(STEPS)
        m.beam((x, ya, za - 6), (x, yb, zb - 6), 4, DARK, height=10)
        m.railing([(x, *nose(1)), (x, *nose(STEPS))], METAL)
    m.box((SX - 48, nose(0)[0] - 12, 0), (SX + 48, nose(0)[0] + 44, 3), CURB, skip=("bottom",))
    b.add(m)
    # Handrail round the deck, open where the stairs arrive.
    w, e, s, n = PX0 + 2, PX1 - 2, PY0 + 2, PY1 - 2
    b.add(b.mesh().railing([(SX + HALF + 2, n, Z), (e, n, Z), (e, s, Z), (w, s, Z), (w, n, Z), (SX - HALF - 2, n, Z)], METAL))
    b.point_light((450, -300, Z - 30), radius=220, brightness=50, tint=COOL)

with b.group():                                     # lookout cabin, doorway on its west side
    cx, cy = 520, -392
    b.prop("models/custom/civilnetworks/tower_1_2.mdl", (cx, cy, Z), face="west", on_floor=True, st_serverside=True)
    b.add(b.mesh().box((cx - 84, cy - 84, Z + 129), (cx + 84, cy + 84, Z + 137), {"default": ROOF, "top": SNOW, "bottom": DARK}))
    b.place(warm_lamp, (cx, cy, Z + 129))
    put(TABLE, cx + 24, cy - 50, Z)                 # table under the south window, chair facing it
    t = top(TABLE, Z)
    put("props_lab/reciever01b", cx + 46, cy - 52, t, "north", -10); put("griim/foodpack/coffee_large", cx - 2, cy - 48, t)
    put("props_lab/clipboard", cx + 20, cy - 44, t, "north", 10); put("ares/chair_c", cx + 22, cy - 14, Z, "south", 8)

# ================================================================ yard: vehicles, stores, mast, lamps
CRATE = "props_junk/warehouse_pallet02"
with b.group():
    put("props_foundation/m35back_scp", -524, -262, 2, "north", st_serverside=True)
    put("props_foundation/hummer_scp", -356, -270, 2, "north", st_serverside=True)
    put(CRATE, -226, 60, 0, turn=4); put(CRATE, -290, 44, 0, turn=12); put(CRATE, -228, 58, top(CRATE, 0), turn=9)
    put("props_junk/warehouse_pallet04", -228, 0, 0, turn=86)
    for x, y in ((-150, -590), (150, -650), (-150, -700)):
        put("props_junk/trafficcone001a", x, y, 0, turn=rng.uniform(0, 90))
    b.add(b.mesh().box((-468, 212, 0), (-372, 308, 6), CURB, skip=("bottom",)))     # radio mast on its foundation
    put("props_radiostation/radio_antenna01", -420, 260, 6, turn=30, scale=.15)
    b.point_light((-420, 260, 590), radius=300, brightness=60, tint=RED)
with b.group():
    for x, y in ((-240, -440), (-240, -60), (230, -150)):                           # lamp posts with two heads each
        put("sickness/parkinglotlight", x, y, 0, st_serverside=True)
        for s in (-1, 1):
            b.spot_light((x, y + s * 33, 284), (60, 90 * s, 0), radius=600, brightness=180, tint=WARM, inner=40, outer=75)
    SMALL = "models/de_subzero/subzero_light_3.mdl"                                 # over the entrance, under the lintel
    b.prop(SMALL, (0, 124, 116 - b.size(SMALL)[1][2]), (0, 90, 0))
    b.spot_light((0, 120, 108), radius=220, brightness=130, tint=WARM, outer=75)

# ================================================================ moonlight and sky
b.entity("environment_light", (0, 0, 420), (56.5, 125, 0), st_sun_color={"r": 70, "g": 82, "b": 105, "a": 255},
         st_ambient_color={"r": 10, "g": 13, "b": 20, "a": 255})
b.entity("skybox_volume", (0, -128, 700), st_skysphere_texture="models/infinitestratos/other/skydom/arena_7_sky_night",
         st_skysphere_hemisphere=True, st_preview_skybox=True,
         st_bounds=[{"angle": "{0 0 0}", "size": "[2304 2048 1440]", "pos": "[0 0 0]"}])
b.camera = (-700, -1300, 620, 22, 58, 0)            # where the editor's camera starts

if __name__ == "__main__":
    b.save(HERE + "/../builds")
