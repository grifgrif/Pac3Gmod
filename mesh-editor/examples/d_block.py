#!/usr/bin/env python3
"""D-Block: two-floor Class-D cell block. 8 cells, catwalk, showers, guard room, intake airlock.
x = east, y = north. Hall 0..704 x 0..352, 272 high; upper floor at z = 144.
Ground: intake (south) -> hall -> cells 1-4 (north), showers (east).  Upper: catwalk -> cells 5-8, guard room."""
import math, os, random, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from kit import Build, out

R = random.Random(65)
NP = np.random.default_rng(65)
GUARD, STAFF = 2, 0             # keycard clearance: to get at prisoners / to leave the guard room


# ---------------------------------------------------------------- drawn textures
def noise(w, h, cells, seed=0):
    """Tileable soft noise 0..1."""
    g = np.random.default_rng(seed).random((cells, cells))
    g = np.pad(g, 2, mode="wrap")
    im = Image.fromarray((g * 255).astype("u1")).resize((w * (cells + 4) // cells, h * (cells + 4) // cells), Image.BICUBIC)
    ox, oy = 2 * w // cells, 2 * h // cells
    return np.asarray(im.crop((ox, oy, ox + w, oy + h)), float) / 255


def grime(im, amount=.35, colour=(58, 46, 30), seed=1, rising=0):
    a = np.asarray(im.convert("RGB"), float)
    h, w = a.shape[:2]
    n = (noise(w, h, 4, seed) * .5 + noise(w, h, 16, seed + 1) * .3 + noise(w, h, 64, seed + 2) * .2)
    m = np.clip((n - .42) * 3, 0, 1) * amount
    if rising:
        m = np.clip(m + rising * np.linspace(0, 1, h)[:, None] ** 5 * (.4 + n), 0, .9)
    a = a * (1 - m[..., None]) + np.array(colour) * m[..., None]
    a += (noise(w, h, 128, seed + 3)[..., None] - .5) * 14
    return Image.fromarray(np.clip(a, 0, 255).astype("u1"))


def tiles():
    im = Image.new("RGB", (512, 512), (104, 100, 88))
    d = ImageDraw.Draw(im)
    for y in range(16):
        for x in range(16):
            v = R.randint(-9, 9)
            c = (74 + v, 106 + v, 100 + v) if y == 6 else (186 + v, 188 + v, 172 + v)
            if R.random() < .012:
                c = (120, 112, 98)                                      # tile fallen off
            d.rectangle((x * 32 + 1, y * 32 + 1, x * 32 + 30, y * 32 + 30), fill=c)
    return grime(im, .5, (84, 74, 48), 5, rising=.75)


def paint(base, seed, wear=.62):
    """Old paint, chipped to the concrete."""
    im = grime(Image.new("RGB", (512, 512), base), .45, (50, 40, 32), seed)
    a, n = np.asarray(im, float), noise(512, 512, 8, seed + 9) * .5 + noise(512, 512, 40, seed + 8) * .5
    a[n > wear] = np.array((112, 110, 102)) + (noise(512, 512, 90, 3)[n > wear][:, None] - .5) * 30
    return Image.fromarray(np.clip(a, 0, 255).astype("u1"))


def mattress():
    im = Image.new("RGB", (512, 512), (150, 148, 136))
    d = ImageDraw.Draw(im)
    for x in range(0, 512, 32):
        d.rectangle((x, 0, x + 7, 511), fill=(92, 104, 122))
    return grime(im, .75, (92, 72, 40), 21)


def font(n):
    return ImageFont.load_default(n)


def sticker(w, h, draw, worn=.35, seed=1):
    """Transparent picture; draw(d) paints it, then it is worn off in spots."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw(ImageDraw.Draw(im))
    a = np.asarray(im).copy()
    n = noise(w, h, 32, seed) * .6 + noise(w, h, 90, seed + 1) * .4
    a[..., 3] = (a[..., 3] * np.where(n < worn, .25, 1)).astype("u1")
    return Image.fromarray(a)


def text(s, size, colour, w, h, plate=None, sub=None, worn=.35, seed=1):
    def f(d):
        if plate:
            d.rounded_rectangle((4, 4, w - 5, h - 5), 14, fill=plate, outline=colour, width=6)
        y = h * (.36 if sub else .5)
        d.text((w / 2, y), s, font=font(size), fill=colour, anchor="mm", stroke_width=max(2, size // 28), stroke_fill=colour)
        if sub:
            d.text((w / 2, h * .76), sub, font=font(size * 5 // 12), fill=colour, anchor="mm", stroke_width=1, stroke_fill=colour)
    return sticker(w, h, f, worn, seed)


def blot(colour, seed, strength=.8, streak=False):
    n = noise(512, 512, 6, seed) * .55 + noise(512, 512, 24, seed + 1) * .45
    y, x = np.mgrid[0:512, 0:512] / 255.5 - 1
    if streak:                                                          # runs down a wall
        col = noise(512, 512, 24, seed)[0][None, :] * .6 + noise(512, 512, 60, seed + 4)[0][None, :] * .4
        fall = 1 - (y + 1) / 2
        m = np.clip((col + fall * .55 - .72) * 3, 0, 1) * np.clip((1 - abs(x)) * 3, 0, 1) * np.clip((1 + y) * 12, 0, 1) * np.clip((1 - y) * 2, 0, 1)
    else:
        m = np.clip((n * .9 + .42 - np.hypot(x, y) * .92 - .1) * 1.15, 0, 1)
    m = np.clip(m * strength * (.55 + noise(512, 512, 48, seed + 2) * .7), 0, 1)
    a = np.zeros((512, 512, 4), "u1")
    a[..., :3], a[..., 3] = colour, m * 255
    return Image.fromarray(a)


def tally(d):
    for r in range(4):
        for g in range(6 if r < 3 else 3):
            x0, y0 = 20 + g * 80, 60 + r * 105
            for k in range(4):
                x = x0 + k * 13 + R.randint(-2, 2)
                d.line((x, y0 + R.randint(-5, 5), x + R.randint(-4, 4), y0 + 66 + R.randint(-6, 6)), fill=(214, 210, 198, 230), width=4)
            d.line((x0 - 8, y0 + 56, x0 + 52, y0 + 12), fill=(214, 210, 198, 230), width=4)


def scrawl(lines, colour):
    def f(d):
        for k, s in enumerate(lines):
            x = 20 + R.randint(0, 30)
            for ch in s:
                d.text((x, 70 + k * 110 + R.randint(-9, 9)), ch, font=font(R.randint(78, 96)), fill=colour, stroke_width=3, stroke_fill=colour)
                x += d.textlength(ch, font=font(88)) + 5
    return f


def heights(d):
    d.rectangle((0, 0, 511, 1023), fill=(206, 204, 192, 255))
    for k in range(13):                                                 # 24 to 84 inches: 5 in = 85 px
        y = 1010 - k * 82
        d.rectangle((0, y, 511, y + (7 if k % 2 == 0 else 2)), fill=(28, 28, 30, 255))
        d.text((12, y - 4), str(24 + k * 5), font=font(46), fill=(28, 28, 30, 255), anchor="lb")


def panel():
    im = grime(Image.new("RGB", (1024, 256), (74, 80, 78)), .5, (30, 26, 22), 40)
    d = ImageDraw.Draw(im)
    w = 1024 / 10
    for k, s in enumerate([str(i) for i in range(1, 9)] + ["ALL", "ALL"]):
        x, col = w * (k + .5), (226, 220, 196) if k < 8 else (240, 190, 70) if k == 8 else (226, 90, 66)
        d.rectangle((x - w / 2 + 5, 8, x + w / 2 - 5, 248), outline=(24, 26, 26), width=4)
        d.text((x, 40), s, font=font(52 if k < 8 else 40), fill=col, anchor="mm", stroke_width=2, stroke_fill=col)
        d.text((x, 84), "CELL" if k < 8 else "OPEN" if k == 8 else "LOCK", font=font(26), fill=col, anchor="mm")
    return im


# ---------------------------------------------------------------- own models: barred door, two console buttons
def obj_boxes(path, boxes):
    """Boxes (lo, hi) in Source axes -> Y-up OBJ."""
    v, vt, vn, f = [], [], [], []
    for lo, hi in boxes:
        lo, hi = np.array(lo, float), np.array(hi, float)
        for ax in range(3):
            for s in (0, 1):
                a, c = [(1, 2), (2, 0), (0, 1)][ax]
                pts = []
                for i, j in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    p = lo.copy()
                    p[ax], p[a], p[c] = (hi if s else lo)[ax], (hi if i else lo)[a], (hi if j else lo)[c]
                    pts.append(p)
                if not s:
                    pts.reverse()
                n = np.zeros(3)
                n[ax] = 1 if s else -1
                b0 = len(v)
                for p in pts:
                    v.append((p[0], p[2], -p[1]))
                    u = (p[0] + p[1], p[2]) if ax < 2 else (p[0], p[1])
                    vt.append((u[0] / 64, u[1] / 64))
                    vn.append((n[0], n[2], -n[1]))
                f.append([b0 + k + 1 for k in range(4)])
    with open(path, "w") as h:
        for t, rows in (("v", v), ("vt", vt), ("vn", vn)):
            h.writelines(t + " " + " ".join("%.4f" % x for x in r) + "\n" for r in rows)
        h.writelines("f " + " ".join(f"{i}/{i}/{i}" for i in r) + "\n" for r in f)


tmp = tempfile.TemporaryDirectory()


def model(name, boxes, image):
    base = os.path.join(tmp.name, name)
    obj_boxes(base + ".obj", boxes)
    image.save(base + ".png")
    width = max(max(b[1][a] for b in boxes) - min(b[0][a] for b in boxes) for a in (0, 1))
    subprocess.run([sys.executable, HERE + "/../tools/import_obj.py", base + ".obj", "--name", name, "--width", str(width),
                    "--texture", base + ".png", "--out", tmp.name], check=True, stdout=subprocess.DEVNULL)
    return f"models/{name}/{name}.mdl"


STEEL = paint((86, 92, 92), 50, .72)
bars = [((x - .8, -.8, 3), (x + .8, .8, 100)) for x in np.linspace(-22.5, 22.5, 6)]
bars += [((-30, -1.5, 0), (-27, 1.5, 103)), ((27, -1.5, 0), (30, 1.5, 103))]
bars += [((-27, -1.5, z), (27, 1.5, z + 3)) for z in (0, 100)] + [((-27, -1.5, 66), (27, 1.5, 68))]
bars += [((14, -1.7, 40), (27, 1.7, 56))]                               # lock box
CELL_DOOR = model("dblock_celldoor", bars, STEEL)
cap = lambda c: grime(Image.new("RGB", (256, 256), c), .4, (30, 20, 15), 60)
BTN = [((-4, -4, 0), (4, 4, 1.5)), ((-3, -3, 1.5), (3, 3, 4))]
BTN_CELL, BTN_OPEN, BTN_LOCK = (model("dblock_btn_" + n, BTN, cap(c)) for n, c in
                                (("cell", (196, 188, 160)), ("open", (70, 150, 66)), ("lock", (176, 44, 34))))

b = Build("d_block", packs=[HERE + "/../packs", tmp.name])
T = lambda n, im, sp="concrete", decal=False: b.texture("d_block/" + n, im, sp, decal)
TILE, ORANGE, MATTRESS, PANEL = T("tile", tiles(), "tile"), T("orange", paint((158, 84, 34), 30)), T("mattress", mattress(), "carpet"), T("panel", panel(), "metal")
CELLPAINT, FRAME = T("cellpaint", paint((126, 132, 116), 70, .7)), T("steel", STEEL, "metal")
ST = lambda n, im: T(n, im, decal=True)
STAIN, STAIN2 = ST("stain", blot((34, 27, 20), 80)), ST("stain2", blot((52, 34, 18), 90, .7))
WET, RUST = ST("wet", blot((20, 24, 24), 100, .75)), ST("rust", blot((86, 44, 18), 110, .95, True))
SOOT, BLOOD = ST("soot", blot((22, 20, 18), 120, .8, True)), ST("blood", blot((74, 12, 8), 130, .85))
TALLY = ST("tally", sticker(512, 512, tally, .2))
GRAF = [ST(f"graf{k}", sticker(512, 512, scrawl(s, c), .3, 7 + k)) for k, (s, c) in enumerate([
    (["30 DAYS", "MY ASS"], (30, 28, 28, 235)), (["DONT", "BLINK"], (120, 22, 16, 235)),
    (["D-9341", "WAS HERE"], (226, 222, 206, 220)), (["NO", "ONE", "LEAVES"], (34, 40, 66, 235))])]
BIG_D = ST("big_d", text("D", 560, (222, 214, 190, 235), 512, 512, worn=.42))
PLATE = (38, 42, 44, 255)
SIGN = {n: ST("sign_" + n, text(s, z, (232, 226, 206, 255), 1024, 256, PLATE, sub, .22, 5)) for n, s, z, sub in (
    ("block", "CELL BLOCK D", 104, "CLASS-D PERSONNEL ONLY BEYOND THIS POINT"), ("showers", "SHOWERS", 108, "10 MINUTES - NO EXCEPTIONS"),
    ("guard", "GUARD STATION", 104, "SECURITY PERSONNEL ONLY"), ("exit", "INTAKE", 108, "ONE DOOR OPENS AT A TIME"),
    ("wet", "WET FLOOR", 108, "NO RUNNING - NO FIGHTING"))}
NUM = [ST(f"num{k}", text(f"D-0{k}", 170, (226, 218, 196, 240), 512, 256, worn=.36, seed=k)) for k in range(1, 9)]
HEIGHTS = ST("heights", sticker(512, 1024, heights, .2))

HALLWALL, HALLFLOOR, CEIL = "concrete/concrete_crossfire_bunker", "concrete/c3a2e_cfloor", "cs_havana/concrete01"
PLAIN, DECK, TRIM = "climb/concrete/concrete_brushed01", "rp_undercity/rp_undercity_metal_floor_11", "ph_resortmadness/metaltrim01_sg"
STRIPES, GREY, WIRE = "bshift/bs_prototype/bs_proto_stripes_yel_lmp", "ares/grey_metal", "glass/unbreakable_glass_a_01"
UP, PITCH = 144, 176
cellx = lambda k: 8 + PITCH * (k % 4)                                   # inner west edge of cell k (0 to 7)
M = "models/"


def put(model, x, y, z=0, yaw=0, **kw):
    return b.prop(M + model + ".mdl", (x, y, z), (0, yaw, 0), on_floor=True, center=True, **kw)


def face(model, x, y, z, to, **kw):
    return b.prop(M + model + ".mdl", (x, y, z), face=to, on_floor=True, center=True, **kw)


def floor_decal(mat, x, y, z=0, size=64, turn=0):
    b.decal(mat, (x, y, z), "up", size, size, turn=turn)


# ---------------------------------------------------------------- hall shell
with b.group():
    b.room((0, 0, 0), (704, 352, 272), HALLWALL, None, None, outside=PLAIN, thickness=16, sides="sw", edge=PLAIN,
           doors=[("south", 416, *b.opening("bunker_double"))])
    b.add(b.mesh().box((-16, -16, -16), (720, 368, 0), {"top": HALLFLOOR, "default": PLAIN}))
    b.add(b.mesh().box((-16, -16, 272), (720, 368, 288), {"bottom": CEIL, "default": PLAIN}))
    # north wall = the cell fronts, one stretch per floor
    cuts = [(704 - (cellx(k) + 140), 120, 104) for k in range(4)]
    for z in (0, UP):
        b.add(b.mesh().wall((704, 352, z), (0, 352, z), UP if not z else 128, HALLWALL, back=CELLPAINT, edge=PLAIN,
                            thickness=16, openings=cuts, extend=(0, 16)))
    # east wall: showers behind it below, guard room above
    b.add(b.mesh().wall((704, 0, 0), (704, 352, 0), UP, HALLWALL, back=TILE, edge=PLAIN, thickness=16,
                        openings=[(272, 64, 104)], extend=16))
    gw, gh = b.opening("hcz")
    b.add(b.mesh().wall((704, 0, UP), (704, 352, UP), 128, HALLWALL, back="agency/plaster/urban_plasterwall_05g", edge=PLAIN,
                        thickness=16, openings=[(24, 192, 60, 44), (312 - gw / 2, gw, gh)], extend=16))
    # painted band with a dark skirting, all round the hall
    m = b.mesh()
    def band(a, c, n, z0, z1, mat):
        a, c = np.array(a, float), np.array(c, float)
        o = np.array(n, float) * .5
        m.rect((*(a + o[:2]), z0), (*(c + o[:2]), z1), mat, n)
    for z0, z1, mat in ((0, 6, "door/metaltrim01_sg"), (48, 62, ORANGE)):
        band((0, 0), (371, 0), (0, 1, 0), z0, z1, mat)
        band((461, 0), (704, 0), (0, 1, 0), z0, z1, mat)
        band((0, 0), (0, 352), (1, 0, 0), z0, z1, mat)
        band((704, 0), (704, 271), (-1, 0, 0), z0, z1, mat)
        band((704, 337), (704, 352), (-1, 0, 0), z0, z1, mat)
        for z in (0, UP):
            xs = [0] + [x for k in range(4) for x in (cellx(k) + 19, cellx(k) + 141)] + [704]
            for x0, x1 in zip(xs[::2], xs[1::2]):
                band((x0, 352), (x1, 352), (0, -1, 0), z + z0, z + z1, mat)
    b.add(m, collisions=False)
    # warning line in front of the lower cells
    b.add(b.mesh().box((88, 316, 0), (704, 322, .5), {"top": STRIPES}, scale=.5), collisions=False)
    # pilasters and roof beams
    m = b.mesh()
    for x in (176, 304, 528, 640):
        m.box((x - 10, 0, 0), (x + 10, 10, 272), PLAIN, skip=("south", "top", "bottom"))
    for x in (176, 352, 528):
        m.box((x - 8, 0, 252), (x + 8, 352, 272), PLAIN, skip=("top", "north"))
    b.add(m)

# ---------------------------------------------------------------- catwalk and stairs
with b.group():
    m = b.mesh().box((0, 240, 136), (704, 352, 144), {"top": DECK, "bottom": GREY, "south": TRIM}, scale=.84)
    b.add(m)
    m = b.mesh()
    for x in (176, 352, 528, 692):
        m.box((x - 6, 242, 0), (x + 6, 254, 136), FRAME, skip=("top", "bottom"), scale=.5)
        m.box((x - 9, 239, 0), (x + 9, 257, 3), GREY, skip=("bottom",))
        m.box((x - 5, 254, 126), (x + 5, 352, 136), FRAME, skip=("top", "north", "south"), scale=.5)
        m.beam((x, 256, 100), (x, 284, 130), 4, FRAME)
    b.add(m)
    b.add(b.mesh().railing([(80, 243, UP), (704, 243, UP)], FRAME, post=78))
    b.add(b.mesh().box((82, 242, UP), (704, 244, UP + 5), FRAME))       # kick plate
    m = b.mesh()
    for k in range(12):
        z1, y = 12 * (k + 1), 72 + 14 * k
        m.box((0, y, max(0, z1 - 30)), (76, y + 14, z1), {"top": DECK, "south": TRIM, "default": PLAIN},
              skip=("west",) + (("bottom",) if z1 <= 30 else ()), scale=.6)
    b.add(m)
    b.add(b.mesh().railing([(74, 75, 6), (74, 243, UP)], FRAME, post=60))

# ---------------------------------------------------------------- one cell, placed eight times; origin = inner SW corner
with b.prefab() as cell:
    b.room((0, 0, 0), (160, 144, 128), CELLPAINT, "concrete/blacktop_ext_01", "cod/bo1/interrogation_room/rus_art_metal_panel_c",
           outside=PLAIN, sides="new", wall_kw={"scale": 1})
    m = b.mesh()                                                        # fixed bars; the door slides in front of them
    for x in np.linspace(21, 80, 8):
        m.beam((x, -4, 0), (x, -4, 104), 1.6 if x < 80 else 3, FRAME)
    for z in (1.5, 67, 102.5):
        m.beam((20, -4, z), (81, -4, z), 2.5, FRAME)
    b.add(m)
    m = b.mesh()                                                        # bunk bed
    for x in (3, 37):
        for y in (60, 140):
            m.beam((x, y, 0), (x, y, 82), 2.5, FRAME)
    for z in (18, 60):
        m.box((2, 60, z), (38, 140, z + 3), FRAME)
        m.box((4, 62, z + 3), (36, 138, z + 8), MATTRESS, skip=("bottom",), scale=.6)
    m.beam((3, 60, 81), (37, 60, 81), 2, FRAME)
    m.beam((3, 140, 81), (37, 140, 81), 2, FRAME)
    for z in (32, 46):
        m.beam((3, 60, z), (37, 60, z), 2, FRAME)
    m.beam((37, 80, 74), (37, 140, 74), 2, FRAME)
    b.add(m)
    m = b.mesh()                                                        # steel toilet with sink on top
    m.box((128, 124, 0), (156, 144, 38), GREY, skip=("bottom", "north"))
    m.box((130, 126, 38), (154, 129, 42), GREY).box((130, 141, 38), (154, 144, 50), GREY)
    m.box((130, 129, 38), (132, 141, 42), GREY).box((152, 129, 38), (154, 141, 42), GREY)
    m.pipe((142, 142, 46), (142, 134, 46), 1, GREY, sides=6)
    m.cylinder((142, 114, 0), 8, 13, GREY, sides=12).cylinder((142, 112, 13), 10, 3, GREY, sides=12)
    m.cylinder((142, 112, 16), 7, .5, "black", sides=12)
    b.add(m)
    b.add(b.mesh().box((136, 34, 29), (160, 82, 31), GREY).beam((158, 40, 12), (140, 40, 29), 2, FRAME)
          .beam((158, 76, 12), (140, 76, 29), 2, FRAME).cylinder((122, 58, 0), 3, 17, FRAME, sides=8).cylinder((122, 58, 17), 9, 2, GREY, sides=12))
    b.prop(M + "props_orion/unique/fluorescent_light_02.mdl", (80, 144, 128), (0, 0, 180))
    b.decal(RUST, (142, 144, 46), "south", 40, 60)
    b.decal(STAIN2, (120, 100, 0), "up", 80, 80)
    b.decal(SOOT, (80, 144, 90), "south", 90, 64)
    b.decal("decals/decalmetalgrate025a", (104, 122, 0), "up", 14, 14)

lit = [("#f3ebc8", 85), ("#e8e4c0", 60), ("#f3ebc8", 75), ("#d8c890", 45), ("#e8e4c0", 70), ("#d2dfe8", 80), ("#c8a070", 32), ("#f3ebc8", 75)]
for k in range(8):
    x, z = cellx(k), UP * (k // 4)
    with b.group():
        b.place(cell, (x, 368, z))
        b.point_light((x + 80, 440, z + 104), 240, round(lit[k][1] * 1.5), lit[k][0])
        b.door(CELL_DOOR, (x + 110, 357, z + .5), (0, 0, 0), (-58, 0, 0), name=f"cell_{k + 1}",
               sounds={"open": "doors/door_chainlink_move1.wav", "opened": "doors/door_chainlink_close2.wav",
                       "close": "doors/door_chainlink_move1.wav", "closed": "doors/door_chainlink_close2.wav"},
               st_loop_open_sound=True, st_loop_close_sound=True)
        px = x + 164 if k % 4 < 3 else x + 154
        b.scanner((px, 352, z + 48), (0, 270, 0), door=f"cell_{k + 1}", clearance=GUARD)
        b.decal(NUM[k], (x + 80, 352, z + 116), "south", 44, 22)

# what each prisoner left behind
def P(k, dx, dy, dz=0):
    return cellx(k) + dx, 368 + dy, UP * (k // 4) + dz
BUNK, DESK = (26, 68), 31
with b.group():
    for k in range(8):                                                  # pillows and blankets
        m = b.mesh()
        for i, z in enumerate(BUNK):
            x, y, z = P(k, 0, 0, z)
            t = R.uniform(-3, 3)
            if (k, i) not in ((3, 1), (6, 0)):
                m.prism([(x + 9 + t, y + 122), (x + 31 + t, y + 124), (x + 30 + t, y + 136), (x + 8 + t, y + 134)], z, z + 4, CELLPAINT)
            if (k + i) % 3:
                e = R.randint(20, 44)
                m.box((x + 3.5, y + 61.5, z - 4), (x + 36.5, y + 61.5 + e, z + 1.2), "carpet/bs_office_carpet_blu" if k % 2 else "unioncity3/floors/carpets/bizcarpet1b", skip=("bottom",), scale=.5)
        b.add(m, collisions=False)
    b.decal(TALLY, (P(0, 160, 0)[0], P(0, 0, 58)[1], 66), "west", 48, 48)
    b.decal(TALLY, (P(6, 160, 0)[0], P(6, 0, 62)[1], UP + 70), "west", 60, 60)
    b.decal(GRAF[0], (P(1, 160, 0)[0], P(1, 0, 58)[1], 70), "west", 56, 56)
    b.decal(GRAF[1], (P(3, 84, 0)[0], 512, 62), "south", 64, 64)
    b.decal(GRAF[2], (P(5, 160, 0)[0], P(5, 0, 58)[1], UP + 68), "west", 52, 52)
    b.decal(GRAF[3], (P(6, 84, 0)[0], 512, UP + 62), "south", 60, 60)
    b.decal("decals/offpaintingl", (P(4, 160, 0)[0], P(4, 0, 58)[1], UP + 66), "west", 28, 28)
    b.decal("decals/civilgamers/rp_site65/scp_poster_3", (P(2, 160, 0)[0], P(2, 0, 58)[1], 70), "west", 44, 44)
    b.decal(BLOOD, (*P(3, 84, 62)[:2], 0), "up", 74, 74)
    b.decal(BLOOD, (*P(6, 60, 40)[:2], UP), "up", 44, 44, turn=70)
    for k, mdl, dx, dy, dz, yaw, kw in [
            (0, "props_office/books_3", 146, 46, DESK, 10, {}), (0, "foodnhouseholditems/cola", 150, 72, DESK, 0, {}),
            (0, "ares/filebox_a", 18, 40, 0, 8, {"skin": 1}), (0, "griim/foodpack/coffee_small", 52, 66, 0, 0, {}),
            (1, "ares/book_a", 148, 60, DESK, 84, {"scale": .7}), (1, "ares/ashtray", 146, 42, DESK, 0, {"scale": .7}),
            (1, "props/cs_office/trash_can", 146, 18, 0, 90, {}), (1, "foodnhouseholditems/cola", 60, 90, 0, 0, {}),
            (2, "foodnhouseholditems/mcdburger", 147, 56, DESK, 0, {}), (2, "griim/foodpack/coffee_large", 150, 70, DESK, 0, {}),
            (2, "props/backrooms/class_trashcan", 16, 34, 0, 40, {}), (2, "props_office/books_3", 20, 84, BUNK[0], 60, {"skin": 1}),
            (3, "props/cs_office/water_bottle", 150, 44, DESK, 0, {}), (3, "medicmod/bandage/bandage", 92, 80, 0, 30, {}),
            (3, "medicmod/bandage/bandage", 60, 50, 0, 110, {}),
            (4, "ares/book_a_stack", 150, 50, DESK, 0, {"scale": .7}), (4, "props/backrooms/lhouse_figure", 148, 74, DESK, 0, {}),
            (4, "ares/book_a_open", 20, 90, BUNK[0], 80, {"scale": .6}), (4, "ares/filebox_a", 18, 36, 0, 95, {}),
            (5, "illusion/eftcontainers/catfigurine", 150, 46, DESK, 180, {"scale": .6}), (5, "griim/foodpack/coffee_small", 146, 70, DESK, 0, {}),
            (5, "props/cs_office/trash_can", 146, 16, 0, 80, {}), (5, "ares/book_a", 20, 96, BUNK[1], 20, {"scale": .7, "skin": 3}),
            (6, "foodnhouseholditems/cola", 148, 50, DESK, 0, {}), (6, "foodnhouseholditems/cola", 62, 112, 0, 0, {}),
            (6, "props/cs_office/water_bottle", 54, 118, 0, 0, {}), (6, "props/backrooms/class_trashcan", 18, 34, 0, 0, {}),
            (7, "props/backrooms/lhouse_figure", 148, 66, DESK, 160, {}), (7, "ares/book_a_open", 146, 46, DESK, 85, {"scale": .55, "skin": 2}),
            (7, "ares/filebox_a", 16, 40, 0, 4, {"skin": 2})]:
        put(mdl, *P(k, dx, dy, dz), yaw=yaw, **kw)

# ---------------------------------------------------------------- showers, ground floor east
with b.group():
    b.room((720, 0, 0), (976, 352, 128), TILE, "floor/subwaytile01_ivy", "plaster/ceiling_popcorn02", outside=PLAIN, edge=PLAIN, sides="nse")
    b.add(b.mesh().wall((808, 204, 0), (976, 204, 0), 128, TILE, thickness=8))
    b.add(b.mesh().box((720, 196, 0), (808, 204, 4), TILE, skip=("bottom",)))
    m, t = b.mesh(), b.mesh()
    t.pipe((720, 5, 112), (971, 5, 112), 2, FRAME).pipe((971, 5, 112), (971, 190, 112), 2, FRAME)
    t.pipe((971, 5, 112), (971, 5, 128), 2, FRAME)
    for x, y, dx, dy in ((764, 0, 0, 1), (840, 0, 0, 1), (916, 0, 0, 1), (976, 76, -1, 0), (976, 148, -1, 0)):
        q = lambda d, z: (x + dx * d, y + dy * d, z)
        t.pipe(q(5, 112), q(5, 44), 1.2, FRAME, sides=6)
        t.pipe(q(5, 100), q(20, 96), 1.2, FRAME, sides=6)
        t.cylinder(q(20, 90), 4.5, 5, GREY, sides=10)
        t.box(tuple(np.minimum(q(3, 40), q(8, 48)) - (3 * abs(dy), 3 * abs(dx), 0)), tuple(np.maximum(q(3, 40), q(8, 48)) + (3 * abs(dy), 3 * abs(dx), 0)), CELLPAINT)
        b.decal(RUST, (x, y, 24) if dy else (x, y, 24), "north" if dy else "west", 36, 44)
        b.decal("decals/decalmetalgrate020a", (*q(30, 0)[:2], 0), "up", 14, 14)
        floor_decal(WET, *q(34, 0)[:2], size=74, turn=x)
    for x in (802, 878):
        m.box((x - 2, 0, 0), (x + 2, 44, 72), TILE, skip=("south", "bottom"))
    b.add(m)
    b.add(t)
    face("props/de_nuke/hr_nuke/nuke_locker/nuke_lockers_row", 770, 340, 0, "south")
    face("props/de_nuke/hr_nuke/nuke_locker/nuke_lockers_row", 836, 340, 0, "south")
    put("props/de_train/lockerbench", 806, 286, 0, 90)
    b.prop(M + "props/de_nuke/hr_nuke/nuke_sink/nuke_sink.mdl", (976, 290, 32.5), face="west")
    b.prop(M + "props_junk/mop01.mdl", (962, 214, 24), (0, 0, 0))
    put("props_junk/mopbucket01", 940, 224, 0, 200)
    put("partment/misc/trash_can", 962, 338)
    put("props_downtown/downtown_lab_tray01", 900, 332, 0, 88)
    b.decal(SIGN["wet"], (850, 204, 80), "north", 56, 14)
    b.decal(GRAF[1], (720, 90, 80), "east", 52, 52)
    put("props/de_train/lockerbench", 732, 100, 0, 0, scale=.8)
    b.decal("decals/signs/notice_vert_washhands", (976, 336, 72), "west", 20, 40)
    b.decal("decals/vent_009", (890, 352, 114), "south", 48, 24)
    b.decal(SOOT, (890, 352, 78), "south", 60, 56)
    b.decal(SOOT, (900, 196, 96), "south", 120, 60)
    b.decal(STAIN2, (920, 300, 0), "up", 90, 90)
    b.decal(STAIN, (764, 250, 0), "up", 110, 110)
    b.decal("decals/decalmetalgrate025a", (850, 110, 0), "up", 24, 24)
    floor_decal(WET, 850, 110, size=120)
    LAMP2 = M + "nita/ph_resortmadness/light1_off.mdl"
    for x, y, br in ((840, 100, 75), (840, 270, 85)):
        b.prop(LAMP2, (x, y, 128 - b.size(LAMP2)[1][2]), skin=1)
        b.point_light((x, y, 112), 260, br, "#c8dcd4")

# ---------------------------------------------------------------- guard room, upper floor east
with b.group():
    GW = "agency/plaster/urban_plasterwall_05g"
    b.room((720, 0, UP), (976, 352, 272), GW, "judgement/floor/floor_tiles001", "campus/plaster/ceiling_tile01", outside=PLAIN, edge=PLAIN, sides="nse")
    b.add(b.mesh().box((711, 25, UP + 45), (713, 215, UP + 103), WIRE), lightBlocking=0)
    m = b.mesh()
    for y in (24, 87, 150, 213):
        m.box((708, y, UP + 44), (716, y + 3, UP + 104), FRAME, skip=("top", "bottom"))
    b.add(m)
    m = b.mesh()                                                        # console under the window
    y0, y1, F, B, z0 = 24, 216, 758, 728, UP
    m.face([(F, y0, z0), (F, y1, z0), (F, y1, z0 + 28), (F, y0, z0 + 28)], FRAME, (1, 0, 0))
    m.face([(F, y0, z0 + 28), (F, y1, z0 + 28), (B, y1, z0 + 43), (B, y0, z0 + 43)], PANEL, (.45, 0, .9), fit=True)
    m.face([(B, y0, z0 + 43), (B, y1, z0 + 43), (720, y1, z0 + 43), (720, y0, z0 + 43)], GREY, (0, 0, 1))
    for y, f in ((y0, -1), (y1, 1)):
        m.face([(F, y, z0), (F, y, z0 + 28), (B, y, z0 + 43), (720, y, z0 + 43), (720, y, z0)], FRAME, (0, f, 0))
    b.add(m)
    tilt = math.degrees(math.atan2(15, 30))
    everyone = [f"cell_{k}" for k in range(1, 9)]
    for i in range(10):
        s = .30                                                         # how far up the slope
        mdl, outs = (BTN_CELL, [out(everyone[i], "ToggleDoor")]) if i < 8 else \
            (BTN_OPEN, [out(c, "SetDoorOpen") for c in everyone]) if i == 8 else (BTN_LOCK, [out(c, "SetDoorClosed") for c in everyone])
        b.button((F - 30 * s, y0 + 19.2 * (i + .5), z0 + 28 + 15 * s), (tilt, 0, 0), outputs=outs, model=mdl, name=f"console_{i + 1}")
    b.doorway("hcz", (712, 312, UP), wall="y", name="guard_door")
    b.add(b.mesh().box((704, 368, UP), (720, 400, 272), PLAIN))         # room for the north half to slide into
    b.scanner((704, 258, UP + 48), (0, 180, 0), door="guard_door", auto_close=5, clearance=GUARD)
    b.scanner((720, 254, UP + 48), (0, 0, 0), door="guard_door", auto_close=5, clearance=STAFF)
    face("ares/chair_e", 790, 84, UP, "west")
    face("props/de_nuke/hr_nuke/nuke_office_chair/nuke_office_chair", 800, 168, UP, "west")
    # camera desk on the south wall
    face("props_interiors/desk_metal", 880, 20, UP, "north", scale=1.15)
    top = UP + b.surfaces(M + "props_interiors/desk_metal.mdl", 1.15)[-1]
    CRT = "cod/bo1/interrogation_room/p_int_monitor_b_ui3d"
    for dx, dz in ((-28, 0), (-5, 0), (-16, 16)):
        face(CRT, 880 + dx, 15, top + dz, "north")
    face("elan/rooms/props/keyboard", 868, 32, top, "north")
    put("catcraze777/animal_crossing/furniture_acnh/coffeecup", 905, 28, top, 30, scale=.6)
    put("props_lab/clipboard", 912, 12, top, 70)
    face("ares/chair_b", 876, 66, UP, "south")
    face("props_lab/servers", 960, 100, UP, "west")
    face("props/de_nuke/hr_nuke/nuke_file_cabinet/nuke_file_cabinet_opened", 962, 183, UP, "west")
    face("props/cs_office/file_cabinet1_group", 961, 246, UP, "west")
    put("props_office/books_3", 960, 232, UP + 63, 20, skin=2)
    put("ares/filebox_a", 960, 258, UP + 63, 80)
    face("props/starwars/chairs/couch01", 866, 334, UP, "south")
    put("props/athenaresearch/coffeetable_01", 866, 282, UP, 2, scale=.8)
    top2 = UP + b.surfaces(M + "props/athenaresearch/coffeetable_01.mdl", .8)[-1]
    for mdl, x, y, yaw in (("foodnhouseholditems/mcdburger", 850, 284, 0), ("griim/foodpack/coffee_large", 862, 276, 40),
                           ("foodnhouseholditems/cola", 886, 288, 0), ("griim/foodpack/coffee_small", 880, 274, 0)):
        put(mdl, x, y, top2, yaw)
    face("props/aresinternational/watercooler", 934, 338, UP, "south")
    put("props/cs_office/trash_can", 800, 340, UP, 4)
    b.prop(M + "props_interiors/medicalcabinet02.mdl", (976, 296, UP + 60), face="west", scale=.8)
    b.prop(M + "props/cs_office/offcorkboarda.mdl", (806, 351, UP + 72), face="south")
    b.prop(M + "props/de_nuke/clock.mdl", (975.5, 200 + 90, UP + 104), face="west")
    b.decal("decals/offwhtbrda", (800, 0, UP + 74), "north", 88, 44)
    b.decal("decals/signs/notice_vert_smoking", (930, 0, UP + 72), "north", 20, 40)
    b.decal(STAIN, (790, 240, UP), "up", 90, 90)
    b.decal(STAIN2, (850, 90, UP), "up", 70, 70)
    b.decal("decals/vent_residential_00", (940, 352, UP + 112), "south", 28, 28)
    for x, y, br in ((830, 100, 90), (850, 260, 70)):
        b.prop(LAMP2, (x, y, 272 - b.size(LAMP2)[1][2]), skin=1)
        b.point_light((x, y, 256), 270, br, "#f3ebc8")

# ---------------------------------------------------------------- intake airlock, south
with b.group():
    b.room((288, -208, 0), (544, -16, 128), "de_nuke/nukmetwalla", HALLFLOOR, "contagion/train/cont_trainceiling04", outside=PLAIN,
           sides="sew", edge=GREY, doors=[("south", 416, *b.opening("bunker_double"))])
    # own finish on this side of the hall wall
    b.add(b.mesh().rect((288, -16.5, 0), (371, -16.5, 128), "de_nuke/nukmetwalla", (0, -1, 0))
          .rect((461, -16.5, 0), (544, -16.5, 128), "de_nuke/nukmetwalla", (0, -1, 0))
          .rect((371, -16.5, 93), (461, -16.5, 128), "de_nuke/nukmetwalla", (0, -1, 0)), collisions=False)
    b.doorway("bunker_double", (416, -8, 0), wall="x", name="intake_inner")
    b.doorway("bunker_double", (416, -212, 0), wall="x", name="intake_outer")
    lock = b.airlock("intake", "intake_outer", "intake_inner", (416, -112, 116), delay=5, start_open="intake_outer")
    for x, y, yaw in ((484, 0, 90), (484, -16.5, 270), (484, -208, 90), (484, -216, 270)):
        b.scanner((x, y, 48), (0, yaw, 0), clearance=GUARD, outputs=[out(lock, "Trigger")])
    b.decal(HEIGHTS, (288, -160, 54), "east", 30, 60)                   # 24 to 84 inches above the floor
    b.add(b.mesh().box((288, -196, 0), (324, -124, .5), {"top": STRIPES}, scale=.6), collisions=False)
    face("props_furniture/embassy_office_shelves_d", 526, -100, 0, "west")
    put("props/de_train/lockerbench", 300, -84, 0, 0, scale=.8)
    put("ares/filebox_a", 512, -40, 0, 75)
    put("ares/filebox_a", 514, -42, 16, 92, skin=1)
    put("props_interiors/trashcankitchen01", 528, -186)
    b.prop(M + "props_wasteland/controlroom_monitor001a.mdl", (312, -40, 104), (0, 315, 0))
    b.add(b.mesh().beam((312, -16, 110), (312, -38, 110), 4, FRAME))        # its bracket
    b.decal("decals/signs/danger_vert_watchyourhands", (346, -16.5, 74), "south", 20, 40)
    b.decal(STAIN, (416, -110, 0), "up", 130, 130)
    b.decal(RUST, (544, -170, 90), "west", 44, 60)
    b.prop(LAMP2, (416, -112, 128 - b.size(LAMP2)[1][2]), skin=1)
    b.point_light((416, -112, 110), 280, 85, "#d2dfe8")

# ---------------------------------------------------------------- hall: furniture, pipes, signs, dirt, light
with b.group():
    TABLE = M + "surgeon/metaltable.mdl"
    tt = b.surfaces(TABLE, .85)[-1]
    for x, y, yaw in ((200, 112, 3), (300, 118, -2), (590, 112, 1)):
        put("surgeon/metaltable", x, y, 0, yaw, scale=.85)
        for s in (-32, 32):
            put("props/de_train/lockerbench", x + s, y + R.randint(-5, 5), 0, yaw + R.uniform(-3, 3), scale=.75)
    for mdl, x, y, yaw in (("foodnhouseholditems/mcdburger", 196, 88, 0), ("griim/foodpack/coffee_small", 210, 96, 0), ("foodnhouseholditems/cola", 204, 134, 0),
                           ("foodnhouseholditems/cola", 306, 100, 0), ("ares/ashtray", 298, 126, 20), ("griim/foodpack/coffee_large", 582, 90, 0),
                           ("props_office/books_3", 594, 128, 30), ("chernobylitepropspack/sm_utilitiestray_01c", 598, 100, 70)):
        put(mdl, x, y, tt, yaw)
    put("ares/chair_c", 470, 214, 0, 200)
    put("props_interiors/trashcan01", 654, 24)
    put("props/backrooms/class_trashcan", 682, 26, 0, 50)
    put("props/cs_office/water_bottle", 676, 48, 0, 0)
    put("props/cs_office/water_bottle", 262, 200, 0, 0)
    put("griim/foodpack/coffee_small", 372, 206, 0, 0)
    # under the stairs: cleaning corner
    put("props_junk/mopbucket02", 30, 214, 0, 70)
    put("props_junk/warehouse_pallet04", 40, 282, 0, 88, scale=.9)
    put("props_junk/trafficcone001a", 72, 268)
    b.prop(M + "props/threshold/misc_fusebox5.mdl", (596, 5, 170), face="north")
    b.prop(M + "props/cs_office/offcorkboarda.mdl", (240, 1, 84), face="north", scale=1.3)
    m = b.mesh()                                                        # pipes high on the south and west walls, air duct over the hall
    m.pipe((0, 16, 236), (704, 16, 236), 5, FRAME).pipe((0, 28, 226), (704, 28, 226), 2.5, ORANGE)
    m.pipe((8, 60, 0), (8, 60, 272), 4, FRAME).pipe((120, 16, 236), (120, 16, 0), 3, FRAME)
    b.add(m)
    m = b.mesh().box((0, 196, 228), (704, 228, 252), "contagion/metal/metaldoor001", skip=("east", "west"), scale=.8)
    for x in range(88, 704, 88):
        m.box((x - 2, 194, 226), (x + 2, 230, 253), GREY)
    b.add(m)
    for x in (264, 440, 616):
        b.decal("decals/vent_009", (x, 196, 240), "south", 36, 18)
    b.decal(BIG_D, (92, 0, 150), "north", 110, 110)
    b.decal(SIGN["exit"], (416, 0, 108), "north", 72, 18)
    b.decal(SIGN["block"], (416, -16.5, 108), "south", 88, 22)
    b.decal(SIGN["showers"], (704, 304, 116), "west", 72, 18)
    b.decal(SIGN["guard"], (704, 234, UP + 114), "west", 72, 18)
    b.decal("decals/signs/notice_vert_smoking", (508, 0, 78), "north", 20, 40)
    b.decal(GRAF[3], (0, 300, 78), "east", 56, 56)
    b.decal(GRAF[2], (341, 0, 84), "north", 48, 48)
    for x, z, w, h in ((40, 190, 60, 130), (250, 175, 80, 110), (350, 160, 60, 110), (560, 175, 70, 110), (676, 190, 50, 120)):
        b.decal(SOOT if w > 60 else RUST, (x, 0, z), "north", w, h)
    b.decal(SOOT, (0, 130, 210), "east", 110, 110)
    b.decal(SOOT, (704, 120, 100), "west", 160, 76)
    b.decal(RUST, (704, 60, 70), "west", 50, 90)
    for k in range(4):                                                  # dirt running from the cell sills
        b.decal(SOOT, (cellx(k) + 160 if k < 3 else 690, 352, UP + 20), "south", 36, 40)
        b.decal(STAIN, (cellx(k) + 108, 330, 0), "up", 90, 90, turn=k * 77)
        b.decal(STAIN2, (cellx(k) + 100, 310, UP), "up", 80, 80, turn=k * 50)
    for x, y, s, mat in ((210, 60, 110, STAIN2), (320, 180, 130, STAIN), (416, 60, 150, STAIN), (600, 180, 140, STAIN), (640, 60, 100, STAIN2), (500, 130, 90, BLOOD), (30, 60, 100, STAIN), (120, 180, 90, WET)):
        floor_decal(mat, x, y, size=s, turn=x)
    b.decal("decals/decalmetalgrate025a", (416, 170, 0), "up", 32, 32)
    PEND = M + "ares/light_c.mdl"
    for x, br in ((264, 130), (440, 130), (610, 110)):
        b.prop(PEND, (x, 110, 264), scale=.8)
        b.point_light((x, 110, 214), 520, br, "#f3e3b0")
    TUBE = M + "cod4/bc/bc_militarytentceilinglight_on.mdl"
    for x in (88, 264, 440, 610):                                       # under the catwalk
        b.prop(TUBE, (x, 296, 136 - b.size(TUBE)[1][2]))
        b.point_light((x, 296, 112), 210, 60 if x != 264 else 25, "#cfdcc8")
    for x in (180, 520):                                                # above the catwalk
        b.prop(TUBE, (x, 296, 272 - b.size(TUBE)[1][2]))
        b.point_light((x, 296, 250), 280, 60, "#f3ebc8")
    for x, y, z in ((416, 12, 122), (694, 312, UP + 121)):
        b.point_light((x, y, z), 110, 55, "#ff3a20")                     # red glow over the locked doors
    b.sound("ambient/electrical/fluorescent_lights_001.wav", (264, 296, 120), 260, .15)
    b.sound("ambient/electrical/fluorescent_lights_001.wav", (440, 110, 210), 400, .12)

if __name__ == "__main__":
    b.save(HERE + "/../builds")
