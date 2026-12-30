#!/usr/bin/env python3
"""Staff canteen: a corridor with the canteen and its kitchen on the north side and the manager's office on
the south side, in the materials of a1_bunks. Run it from anywhere; it writes builds/staff_canteen.gma and
builds/staff_canteen.vscene.dat.

  y  584 +------------------+----------+
         |  canteen      hatch kitchen |      x: 0 ... 576 | 584 ... 840
  y  136 +---DD---[window]--+--D-------+
  entry DD     corridor, 840 x 128     |
  y   -8 +------------------+-D-[win]--+
                            |  office  |
  y -264                    +----------+
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
from PIL import Image, ImageDraw, ImageFont
from kit import Build, out

b = Build("staff_canteen", packs=[HERE + "/../packs"])
H, T = 128, 8                                       # ceiling height, wall thickness

# --- materials: the bunks' plaster and floors, with dark wood to make it cosy ---
WALL, CEIL, KITCHEN_CEIL = "agency/plaster/urban_plasterwall_05g", "plaster/ceiling_popcorn02", "campus/plaster/ceiling_tile01"
CARPET, RUG, PARQUET = "agency/carpet/carpet_black01", "carpet/bs_office_carpet_blu", "de_piranesi/woodfloor02"
TILE, KITCHEN_TILE = "ares/tile_1", "ares/tile_a"
WOOD, STEEL, METAL = "woodwall_01", "metal/elevator_metal_wall", "ares/grey_metal"
PLASTIC, BLACK, GLASS = "models/mark2580/gtav/mp_apa_mid/hall/prop_grey_plastic", "black", "agency/glass/glass01"

# --- models used in more than one place, and the heights where things stand on them ---
DRAWERS, KITCHEN_TABLE = "props_furniture/ambassador_house_furniture_drawer_a", "props_office/commercial_kitchen_table_003"
CUP, BURGER = "catcraze777/animal_crossing/furniture_acnh/coffeecup", "foodnhouseholditems/mcdburger"
COLA, WATER = "foodnhouseholditems/cola", "props/cs_office/water_bottle"
PLANT, CLOCK, PAINTING = "props_office/plant_001", "props/de_nuke/clock", "embassy/embassy_painting_skins_lg"


def top(model, scale=1):
    return b.surfaces(f"models/{model}.mdl", scale)[-1]


def put(model, x, y, z=0, face=None, turn=0, **kw):
    """Stand a prop with its middle at x, y and its bottom at z. `turn` adds a few degrees, so that loose
    items do not look lined up with a ruler."""
    e = b.prop(f"models/{model}.mdl", (x, y, z), (0, turn, 0), face=face, center=True, on_floor=True, **kw)
    if face:                                        # face= replaces the angles, so add the turn afterwards
        e["Angles"][1] += turn


def hang(model, x, y, z, face, **kw):
    """Prop on a wall: these models have their origin on the wall plane."""
    b.prop(f"models/{model}.mdl", (x, y, z), face=face, **kw)


def box(lo, hi, mat, collisions=True, **kw):
    b.add(b.mesh().box(lo, hi, mat, **kw), collisions=collisions)


def trim(lo, hi, sill=True, posts=0):
    """Wooden frame around a wall opening from lo to hi: 3 wide, and 1 past the opening and the wall
    faces, so it also hides the cut through the painted wall texture."""
    along = 0 if hi[0] - lo[0] > hi[1] - lo[1] else 1       # the wall runs along x or y
    a0, a1, z0, z1 = lo[along], hi[along], lo[2], hi[2]
    m = b.mesh()

    def bar(a, c, za, zc):
        p, q = [lo[0] - 1, lo[1] - 1, za], [hi[0] + 1, hi[1] + 1, zc]
        p[along], q[along] = a, c
        m.box(p, q, WOOD)
    bar(a0 - 3, a1 + 3, z1 - 1, z1 + 3)
    if sill:
        bar(a0 - 3, a1 + 3, z0 - 3, z0 + 1)
    foot = z0 + 1 if sill else z0
    bar(a0 - 3, a0 + 1, foot, z1 - 1)
    bar(a1 - 1, a1 + 3, foot, z1 - 1)
    for k in range(1, posts + 1):
        mid = a0 + (a1 - a0) * k / (posts + 1)
        bar(mid - 1.5, mid + 1.5, foot, z1 - 1)
    b.add(m)


def window(x0, x1, y0, z0, z1, posts):
    """Frame and glass for a window in a wall along x whose south face is at y0."""
    trim((x0, y0, z0), (x1, y0 + T, z1), posts=posts)
    b.add(b.mesh().box((x0, y0 + 3.5, z0), (x1, y0 + 4.5, z1), GLASS), lightBlocking=0)


def pot(x, y, z, r, h):
    m = b.mesh().cylinder((x, y, z), r, h, STEEL)
    b.add(m.cylinder((x, y, z + h), r + .6, 1, METAL).cylinder((x, y, z + h + 1), 1.2, 2, BLACK, sides=6))


def picture(size, background, border, lines):
    """Draw a sign. lines: (text, x, y, letter height, colour, anchor)"""
    im = Image.new("RGB", size, background)
    d = ImageDraw.Draw(im)
    d.rectangle((6, 6, size[0] - 7, size[1] - 7), outline=border, width=6)
    for text, x, y, h, colour, anchor in lines:
        d.text((x, y), text, font=ImageFont.load_default(h), fill=colour, anchor=anchor)
    return im


def sign(name, title, below, pos, facing):
    im = picture((640, 320), "#2f5d73", "#f4efdc", [(title, 320, 135, 100, "#f4efdc", "mm"), (below, 320, 240, 42, "#c9dbe0", "mm")])
    b.decal(b.texture(f"staff_canteen/{name}", im, decal=True), pos, facing, 36, 18)


# ------------------------------------------------------------------ prefabs: origin on the ceiling or floor
def strip_light(tint, hum):
    with b.prefab() as p:                           # the ceiling fixture of the bunks; skin 1 looks lit
        b.prop("models/nita/ph_resortmadness/light1_off.mdl", (0, 0, -3), skin=1)
        b.point_light((0, 0, -26), 300, 100, tint)
        if hum:
            b.sound("ambient/electrical/fluorescent_lights_001.wav", (0, 0, -8), 150, .15)
    return p


strip_cool, strip_warm = strip_light("#d6e6ec", hum=True), strip_light("#ffeccf", hum=False)
with b.prefab() as chandelier:
    b.prop("models/props/backrooms/lhouse_chandelier.mdl", (0, 0, 0))
    b.point_light((0, 0, -46), 260, 100, "#ffdca8")

# Half-Life furniture is small next to the ares models, hence the scales
TABLE, CHAIR = "props/cs_militia/wood_table", "props_interiors/furniture_chair01a"
with b.prefab() as dining:
    put(TABLE, 0, 0, scale=1.15)
    for x, y, face, turn in ((-21, -27, "north", 6), (22, -29, "north", -4), (-22, 28, "south", -7), (20, 31, "south", 9)):
        put(CHAIR, x, y, face=face, turn=turn, scale=1.12)

# ------------------------------------------------------------------ corridor: owns the walls to all rooms
single, double = b.opening("hospital_single"), b.opening("hospital_double")      # (width, height) to cut
with b.group():
    b.room((0, 0, 0), (840, 128, H), WALL, CARPET, CEIL,
           doors=[("west", 64, *double), ("north", 128, *double), ("north", 648, *single), ("south", 640, *single)],
           windows=[("north", 320, 192, 52, 50), ("south", 760, 96, 48, 50)])
    window(224, 416, 128, 50, 102, posts=1)
    window(712, 808, -T, 50, 98, posts=0)
    for x in (110, 330, 540, 750):
        b.place(strip_cool, (x, 64, H))
    # wooden portal between the public end and the staff end
    m = b.mesh().box((500, 0, 0), (512, 8, 116), WOOD, skip=("bottom",)).box((500, 120, 0), (512, 128, 116), WOOD, skip=("bottom",))
    b.add(m.box((500, 0, 116), (512, 128, H), WOOD, skip=("top",)))

    for x in (160, 290):
        put("props_judgement/bench_001", x, 14, face="north")
    put(PLANT, 225, 20, turn=40)
    put("partment/misc/trash_can", 380, 14)
    hang("props_interiors/corkboardverticle01", 430, .3, 74, "north")
    put(PLANT, 818, 24, turn=200)
    put("props_office/waterdispencer", 830, 96, face="west")
    b.decal("decals/offpaintingl", (840, 60, 74), "west", 56, 56)
    b.decal("decals/civilgamers/rp_site65/scp_poster_3", (225, 0, 90), "north", 48, 48)
    b.decal("decals/signs/caution_ansi_smoking2", (62, 128, 74), "south", 24, 48)
    b.decal("decals/vent_009", (470, 128, 114), "south", 40, 20)
    b.decal("decals/vent_009", (100, 0, 114), "north", 40, 20)
    sign("canteen", "CANTEEN", "Open 06:00 - 22:00", (201, 128, 78), "south")
    sign("kitchen", "KITCHEN", "Catering staff only", (590, 128, 78), "south")
    sign("manager", "MANAGER", "Catering office", (590, 0, 78), "north")

# ------------------------------------------------------------------ doors and their controls
PAD = "models/props_citizen_tech/firetrap_buttonpad.mdl"        # a plain push button; its back is 3.5 behind its origin
with b.group():
    # Entrance: any keycard (clearance 0). The inner scanner hangs on the side wall, clear of the open leaf.
    b.doorway("hospital_double", (-T / 2, 64, 0), wall="y", name="entry_door", opens_to="east")
    b.scanner((-T, 125, 50), (0, 180, 0), door="entry_door", auto_close=5, clearance=0, style=1)
    b.scanner((62, 0, 50), (0, 90, 0), door="entry_door", auto_close=5, clearance=0, style=1)
    # Canteen: open to everyone. A button on each side opens both leaves together and closes them again.
    b.doorway("hospital_double", (128, 128 + T / 2, 0), wall="x", name="canteen_door", opens_to="north")
    cycle = b.door_cycle("canteen_door", 5, (128, 132, 116))
    for y, yaw in ((128 - 3.5, 270), (136 + 3.5, 90)):
        b.button((202, y, 50), (0, yaw, 0), model=PAD, outputs=[out(cycle, "Trigger")])
    # Staff doors: clearance 1 for the kitchen, 2 for the manager; any card lets you out again.
    b.doorway("hospital_single", (648, 128 + T / 2, 0), wall="x", name="kitchen_door", opens_to="north", skin=1)
    b.scanner((698, 128, 50), (0, 270, 0), door="kitchen_door", auto_close=5, clearance=1, style=1)
    b.scanner((698, 136, 50), (0, 90, 0), door="kitchen_door", auto_close=5, clearance=0, style=1)
    b.doorway("hospital_single", (640, -T / 2, 0), wall="x", name="manager_door", opens_to="south")
    b.scanner((690, 0, 50), (0, 90, 0), door="manager_door", auto_close=5, clearance=2, style=1)
    b.scanner((690, -T, 50), (0, 270, 0), door="manager_door", auto_close=5, clearance=0, style=1)

# ------------------------------------------------------------------ canteen
Y0, Y1 = 232, 488                                   # the serving hatch and the counter in it
with b.group():
    b.room((0, 136, 0), (576, 584, H), WALL, PARQUET, CEIL, sides="nwe",
           windows=[("east", (Y0 + Y1) / 2, Y1 - Y0, 92, 0)])
    trim((576, Y0, 0), (584, Y1, 92), sill=False)
    # tiled queue lane in front of the counter, with a metal strip where it meets the wood
    m = b.mesh().rect((464, 136, .5), (576, 584, .5), TILE, (0, 0, 1))
    b.add(m.rect((460, 136, .5), (464, 584, .5), METAL, (0, 0, 1)), collisions=False)
    # wooden panelling with a rail on the north and west walls, over the blue band
    m = b.mesh().box((0, 582, 0), (576, 584, 50), WOOD, skip=("north", "bottom")).box((0, 136, 0), (2, 582, 50), WOOD, skip=("west", "bottom"))
    m.box((0, 580, 50), (576, 584, 53), WOOD, skip=("north",)).box((0, 136, 50), (4, 580, 53), WOOD, skip=("west",))
    for x in (174, 314, 454):                       # ceiling beams
        m.box((x, 136, 118), (x + 12, 582, H), WOOD, skip=("top", "north", "south"))
    b.add(m)

    # six tables, each with a cup, a drink and perhaps a burger: (x, y, yaw, cup skin, drink, burger)
    z = top(TABLE, 1.15)
    for x, y, yaw, skin, drink, burger in ((238, 222, 3, 0, COLA, False), (238, 352, -2, 3, WATER, True), (238, 482, 0, 1, COLA, False),
                                           (404, 222, 178, 4, WATER, True), (404, 352, 2, 5, COLA, False), (404, 482, 181, 2, WATER, True)):
        b.place(dining, (x, y, 0), (0, yaw, 0))
        side = 1 if skin % 2 else -1                # which end of the table is in use
        put(CUP, x + side * 22, y - 7, z, turn=skin * 50, skin=skin, scale=.5)
        put(drink, x + side * 10, y + 5, z, scale=.8)
        if burger:
            put(BURGER, x - side * 20, y + 7, z, turn=skin * 30, scale=1.2)
    for x, y in ((238, 222), (238, 352), (238, 482), (404, 222), (404, 352), (404, 482), (92, 250), (92, 494)):
        b.place(chandelier, (x, y, H), (0, 20, 0))

    # lounge corner; the rug is .8 thick
    box((6, 424, 0), (166, 572, .8), {"top": RUG, "side": BLACK}, collisions=False)
    put("props/starwars/chairs/couch01", 21, 494, .8, "east")
    put("embassy/embassy_sofa_chair", 134, 464, .8, "west", turn=-10)
    put("embassy/embassy_sofa_chair", 134, 526, .8, "west", turn=8)
    low = "props/athenaresearch/coffeetable_01"
    put(low, 74, 494, .8, turn=90, scale=.8)
    z = .8 + top(low, .8)
    put("props_office/books_3", 72, 512, z, turn=20, scale=.8)
    put(CUP, 78, 484, z, skin=5, scale=.5)
    put("ares/ashtray", 66, 474, z, turn=70, scale=.6)
    put("props_interiors/furniture_lamp01a", 18, 556, .8)
    b.point_light((26, 548, 76), 160, 60, "#ffcf94")
    put("props/cs_office/bookshelf1", 84, 573, face="south")
    put("props/cs_office/bookshelf2", 138, 573, face="south")
    put(PLANT, 24, 428, .8, turn=70)
    hang(PAINTING, 0, 494, 88, "east", scale=.6)

    # west wall by the entrance, north wall
    put("props/de_train/locker_bench_new", 12, 320)
    b.add(b.mesh().rect((.5, 292, 62), (.5, 348, 118), "customats/315_poster", (1, 0, 0), fit=True), collisions=False)
    hang(CLOCK, 0, 236, 96, "east")
    hang("props_campus/tv_01", 320, 584, 84, "south")

    # coffee corner under the corridor window
    z = top(DRAWERS)
    for x in (296, 344):
        put(DRAWERS, x, 151, face="north")
    put("props_biotec/coffeemachine", 344, 151, z, "north")
    for k, (x, y) in enumerate(((282, 156), (289, 149), (296, 157), (303, 150))):
        put(("griim/foodpack/coffee_large", "griim/foodpack/coffee_small")[k % 2], x, y, z, turn=k * 70)
    put(PLANT, 244, 156, turn=130)
    b.decal("decals/plugsocket01", (394, 136, 24), "north", 6, 12)

    # queue lane
    put("props/de_nuke/hr_nuke/nuke_vending_machine/nuke_snack_machine", 559, 176, .5, "west")
    b.sound("scapes/3d/vendingmachinehum_loop.wav", (555, 176, 50), 160, .15)
    put("elan/rooms/props/trash_bin", 566, 512, .5, "west")
    put("props/aresinternational/watercooler", 565, 548, .5, "west")
    b.decal("decals/signs/notice_vert_washhands", (576, 512, 78), "west", 20, 40)
    for y in (250, 470):
        b.place(strip_warm, (518, y, H), (0, 90, 0))

    # menu boards over the hatch, first one on the left for someone facing east
    cream, gold = "#f3ecd8", "#e8b75a"
    for k, (name, head, rows) in enumerate((
            ("menu_mains", "TODAY", [("Beef burger", "4.50"), ("Veggie burger", "4.00"), ("Soup + bread", "3.00")]),
            ("menu_drinks", "DRINKS", [("Coffee", "1.00"), ("Tea", "0.80"), ("Cola", "1.50")]),
            ("menu_night", "NIGHT SHIFT", [("Toastie", "2.50"), ("Porridge", "1.80"), ("Refill", "FREE")]))):
        lines = [(head, 384, 54, 58, gold, "mm")]
        for j, (food, price) in enumerate(rows):
            lines += [(food, 50, 126 + j * 60, 50, cream, "lm"), (price, 718, 126 + j * 60, 50, cream, "rm")]
        board = b.texture(f"staff_canteen/{name}", picture((768, 300), "#20262a", gold, lines))
        y = 442 - 82 * k
        box((573, y - 39, 95.5), (576, y + 39, 125.5), {"west": board, "default": WOOD}, skip=("east",), fit=True)

# ------------------------------------------------------------------ counter in the hatch
with b.group():
    box((560, Y0, 0), (600, Y1, 5), BLACK, skip=("bottom", "top"))
    box((556, Y0, 5), (604, Y1, 40), {"west": WOOD, "default": STEEL}, skip=("top",))
    box((550, Y0, 40), (612, Y1, 43), METAL)
    m = b.mesh()                                    # rail to slide trays along, on brackets
    for x in (539, 545):
        m.beam((x, Y0, 36), (x, Y1, 36), 2, PLASTIC)
    for y in range(Y0 + 16, Y1, 56):
        m.beam((538, y, 34), (556, y, 34), 2, PLASTIC)
    b.add(m)
    g0, g1 = Y0 + 8, Y1 - 72                        # sneeze guard: glass on three stands
    b.add(b.mesh().box((561, g0, 48), (562, g1, 66), GLASS).box((561, g0, 66), (582, g1, 67), GLASS), lightBlocking=0)
    m = b.mesh()
    for y in (g0 + 1, (g0 + g1) / 2, g1 - 1):
        m.beam((563, y, 43), (563, y, 66), 2, PLASTIC).beam((564, y, 65), (582, y, 65), 2, PLASTIC)
    b.add(m)
    # trays behind the glass, four of a kind on each
    for k, (y, item) in enumerate(((262, BURGER), (292, BURGER), (330, BURGER), (360, COLA), (390, WATER))):
        box((566, y - 12, 43), (584, y + 12, 44), PLASTIC, skip=("bottom",))
        for j, (dx, dy) in enumerate(((-4, -6), (-4, 5), (4, -5), (4, 6))):
            put(item, 575 + dx, y + dy, 44, turn=31 * j + 17 * k)
    # till: the cashier stands on the kitchen side
    put("props/de_nuke/hr_nuke/nuke_office_desk/nuke_office_desk_monitor", 586, 452, 43, "east", turn=-8)
    put("elan/rooms/props/keyboard", 603, 451, 43, "east", turn=-8, scale=.7)
    for k in range(5):
        put("griim/foodpack/coffee_small", 560 + (k % 2) * 6, 468 + 6 * (k // 2), 43, turn=60 * k)

# ------------------------------------------------------------------ kitchen
with b.group():
    b.room((584, 136, 0), (840, 584, H), WALL, KITCHEN_TILE, KITCHEN_CEIL, sides="ne")
    for y in (215, 360, 505):
        b.place(strip_cool, (706, y, H), (0, 90, 0))
    box((838, 190, 0), (840, 540, 96), STEEL, skip=("east", "bottom"))      # splashback; things on this wall stand at x = 838

    # Range. The packs have no cooker, so it is built from boxes and cylinders.
    y0, y1 = 310, 406
    m = b.mesh().box((802, y0 + 2, 0), (838, y1 - 2, 4), BLACK, skip=("bottom", "top"))
    m.box((798, y0, 4), (838, y1, 38), {"west": METAL, "default": STEEL}, skip=("east", "top"))
    m.box((796, y0, 38), (838, y1, 40), BLACK).box((834, y0, 40), (838, y1, 50), STEEL)
    for y in (y0 + 25, y1 - 25):                    # two ovens with handle and knobs
        m.box((796.5, y - 19, 8), (798, y + 19, 29), BLACK).beam((795, y - 17, 31), (795, y + 17, 31), 2, PLASTIC)
        for dy in (-14, 14):
            m.cylinder((797, y + dy, 33.5), 1.8, 3, PLASTIC, sides=8)
    b.add(m)
    m = b.mesh()
    for y in (y0 + 14, y0 + 37, y1 - 37, y1 - 14):  # hot plates
        m.cylinder((807, y, 40), 7, 1, METAL, sides=12).cylinder((826, y, 40), 7, 1, METAL, sides=12)
    b.add(m)
    pot(807, y0 + 14, 41, 7, 9)
    pot(826, y1 - 37, 41, 8, 12)

    # Hood: a rim, three sloped faces (each joins an edge of the rim to one of the duct) and the duct
    x0, x1, y0, y1, z0, z1 = 792, 838, y0 - 4, y1 + 4, 87, 100
    m = b.mesh().box((x0, y0, z0 - 5), (x1, y1, z0), {"bottom": BLACK, "default": METAL}, skip=("top", "east"))
    rim, duct = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)], [(x1, y0 + 26), (816, y0 + 26), (816, y1 - 26), (x1, y1 - 26)]
    for k, facing in enumerate(((0, -1, 1), (-1, 0, 1), (0, 1, 1))):
        m.face([(*rim[k], z0), (*rim[k + 1], z0), (*duct[k + 1], z1), (*duct[k], z1)], METAL, facing)
    m.box((816, y0 + 26, z1), (x1, y1 - 26, H), METAL, skip=("top", "bottom", "east"))
    m.pipe((830, y1 - 26, 116), (830, 584, 116), 4, METAL)                  # from the duct to the north wall
    b.add(m)
    b.point_light((806, 358, 74), 110, 60, "#fff0d8")

    # east wall, from south to north
    put("props_junk/mop01", 826, 144, turn=10)
    put("props_junk/mopbucket01", 814, 164, turn=30)
    put("props_downtown/downtown_lab_tray01", 780, 212, turn=8)
    hang("props/de_nuke/hr_nuke/nuke_sink/nuke_sink", 838, 240, 34, "west")
    b.decal("decals/signs/notice_vert_washhands", (838, 240, 76), "west", 20, 40)
    z = top(KITCHEN_TABLE)
    put(KITCHEN_TABLE, 824, 470, skin=1)
    put("props_biotec/lab_appliance_05", 824, 484, z, "west")               # passes for a microwave
    put("griim/foodpack/coffee_large", 815, 446, z)

    # south wall: clean pots
    put(KITCHEN_TABLE, 750, 151, turn=90, skin=1)
    for x, r, h in ((722, 8, 11), (741, 6, 7), (757, 7, 13), (777, 9, 6)):
        pot(x, 151, z, r, h)
    hang("props/cs_office/offcorkboarda", 776, 136, 84, "north")
    b.decal("decals/signs/caution_ansi_smoking2", (728, 136, 84), "north", 24, 48)

    # prep table in the middle
    prep = "chernobylitepropspack/sm_preptable_03a"
    z = b.surfaces(f"models/{prep}.mdl")[-2]        # the highest surface, [-1], is only the raised rim
    put(prep, 706, 360)
    box((694, 330, z), (716, 362, z + 1.2), PARQUET, skip=("bottom",))      # chopping board
    for k, (x, y) in enumerate(((700, 338), (709, 340), (703, 350), (712, 354))):
        put(BURGER, x, y, z + 1.2, turn=k * 40)
    pot(702, 386, z, 8, 6)

    # north wall: fridge and freezer (built here, like the range), shelves
    for x in (592, 634):
        m = b.mesh().box((x + 1, 554, 0), (x + 39, 584, 4), BLACK, skip=("bottom", "top"))
        m.box((x, 552, 4), (x + 40, 584, 86), {"south": STEEL, "default": PLASTIC}, skip=("north",))
        m.box((x + 1, 551, 58), (x + 39, 552, 59), BLACK)                   # gap between the two doors
        b.add(m.beam((x + 6, 550, 34), (x + 6, 550, 54), 2, METAL).beam((x + 6, 550, 63), (x + 6, 550, 78), 2, METAL))
    put("props_interiors/trashcankitchen01", 608, 496)
    hang(CLOCK, 612, 584, 104, "south")
    rack = "props/misc/metalshelf2b"
    put(rack, 722, 571, turn=90)
    low, middle, high, highest = b.surfaces(f"models/{rack}.mdl")
    for x, z, turn in ((702, low, 95), (742, low, 83), (704, highest, 88)):
        put("ares/filebox_a", x, 571, z, turn=turn)
    for k in range(8):
        put((COLA, WATER)[k // 4], 692 + 8 * k, 569 + 3 * (k % 2), middle, turn=50 * k)
    for x, r, h in ((698, 8, 9), (718, 6, 6), (736, 7, 10)):
        pot(x, 571, high, r, h)
    put("props_furniture/embassy_office_shelves_i", 802, 568, face="south")

# ------------------------------------------------------------------ manager's office
with b.group():
    b.room((584, -264, 0), (840, -8, H), WALL, CARPET, CEIL, sides="sew")
    b.place(strip_warm, (712, -130, H))
    box((672, -224, 0), (834, -56, .8), {"top": RUG, "side": BLACK}, collisions=False)
    # The desk stands against the east wall, which leaves 90 units to walk around its west end
    desk = "ares/desk_a"
    z = .8 + top(desk)
    put(desk, 772, -136, .8, "south")
    put("ares/chair_e", 768, -186, .8, "north", turn=12)
    put("ares/chair_d", 742, -82, .8, "south", turn=8)
    put("ares/chair_d", 800, -82, .8, "south", turn=-10)
    put("props_office/closed_laptop", 768, -146, z, "south")
    put("props_interior/ambassador_bankerslamp", 820, -138, z, "south")
    b.point_light((818, -146, z + 24), 150, 60, "#ffcf94")
    put("ares/book_a_stack", 722, -130, z, "south")
    put("props_lab/clipboard", 742, -148, z, "south", turn=15)
    put(CUP, 794, -148, z, skin=1, scale=.5)
    put("props/cs_office/trash_can", 824, -176, .8, turn=20)
    # south wall, then west wall
    put("props_map_structures/lawfirm/furniture/filing_cabinet-2_group1", 650, -248, face="north")
    put("props_furniture/ambassador_house_furniture_bookshelf_2", 752, -245, face="north")
    put(PLANT, 814, -243, turn=10)
    hang(CLOCK, 584, -60, 96, "east")
    b.decal("decals/vent_009", (650, -264, 114), "north", 40, 20)
    put(DRAWERS, 598, -160, face="east")
    put("illusion/eftcontainers/catfigurine", 600, -174, top(DRAWERS), "east", turn=20)
    put("props_books/book_stack-1", 600, -152, top(DRAWERS), "east", turn=5)
    hang(PAINTING, 584, -160, 88, "east", scale=.5, skin=1)
    b.decal("decals/offwhtbrda", (840, -90, 80), "west", 89.6, 44.8)

if __name__ == "__main__":
    b.save(HERE + "/../builds")
