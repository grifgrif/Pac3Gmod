"""Build scenes for the VWar Mesh Scene Editor from Python. Guide: ../CLAUDE.md

    from kit import Build
    b = Build("my_room", packs=["../packs"])
    b.room((0, 0, 0), (512, 384, 144), wall="...", floor="...", ceiling="...",
           doors=[("south", 256, 56, 108)])
    b.point_light((256, 192, 120), radius=400, brightness=100)
    b.save("../builds")
"""
import json, math, os, random

import numpy as np

import assets, gma, vscene
from vscene import GROUP, INSTANCE, PREFAB, Face, Geometry, Group, Mesh, Scene

NODRAW = "vwar/mesh_editor/materials/nodraw"
CLIP = "vwar/mesh_editor/materials/toolsclip"
DEV = "vwar/dev/reflectivity_30_model"

# models the editor uses when the entity does not name one
SCANNERS = {"vkeycard_scanner_scp1": "models/props/keycard_scanner_half_fd1.mdl",
            "vkeycard_scanner_scp2": "models/props/keycard_scanner_half_nowire_fd1.mdl",
            "vkeycard_scanner_scp3": "models/props/keycard_scanner_fd1.mdl"}
DEFAULT_MODELS = {"vkeycard_scanner": "models/props_citizen_tech/firetrap_buttonpad.mdl",
                  "button": "models/props_combine/combinebutton.mdl",
                  "interactable": "models/props_lab/reciever01b.mdl",
                  "prop_door": "models/props_lab/blastdoor001c.mdl",
                  "elevator": "models/hunter/plates/plate2x2.mdl"}
def _sounds(base, *names, loop=False):
    s = {k: base + n + ".wav" for k, n in zip(("open", "opened", "close", "closed"), names)}
    return {**s, "loop_open": True, "loop_close": True} if loop else s     # loop: until the door stops


_BUNKER = {"open": "civilnetworks/world/trash_compactor/inner_door_pneumatic_open.wav", "opened": "bms_objects/doors/amdouble_closed.wav",
           "close": "civilnetworks/world/trash_compactor/inner_door_pneumatic_open.wav", "closed": "bms_objects/doors/amdouble_opened.wav"}
_GLASS = _sounds("bshift/scripted_xen/bs_xen_survey_slidingdoor_", "open", "opened", "close", "closed")
_FDN = _sounds("ttt_foundation/doors/door_", "open2", "stop2", "close2", "stop1", loop=True)
_BLAST = _sounds("threshold/blastdoor_", "loop_cl", "start_cl", "loop_cl", "end_op", loop=True)
# Complete door sets, measured on working builds. Parts are (model, position, yaw, slide, swing) with x
# along the wall, y through it, and the origin in the middle of the opening on the floor.
DOORWAYS = {
    "hospital_single": ((52, 106), {}, [
        ("ares/door_a_l", (-24, -2.1, 0), 0, None, 90), ("ares/door_frame_a", (24, -4, 0), 0, None, None)]),
    "hospital_double": ((100, 106), {}, [
        ("ares/door_a_l", (-48, -2.1, 0), 0, None, 90), ("ares/door_a_r", (48, -2.1, 0), 0, None, -90),
        ("ares/door_frame_b", (48, -4, 0), 0, None, None)]),
    "steel_single": ((68, 114), {}, [
        ("props/de_nuke/hr_nuke/metal_door_001/metal_door_002b_lock", (-30, 0, 0), 90, None, 95),
        ("props/de_nuke/hr_nuke/metal_door_001/metal_door_frame_001_8", (0, 0, 0), 90, None, None)]),
    "bunker_double": ((88, 92), _BUNKER, [
        ("boreas/bunker/metaldoor01", (20, 0, 0), 90, (0, -36, 0), None),
        ("boreas/bunker/metaldoor01", (-20, 0, 0), 270, (0, -36, 0), None),
        ("boreas/bunker/metaldoor01_frame_double", (0, 0, 0), 90, None, None)]),
    "glass_double": ((60, 112), _GLASS, [
        ("props_office/sliding_door", (0, 0, 0), 90, (0, -28, 0), None),
        ("props_office/sliding_door", (0, 0, 0), 270, (0, -28, 0), None)]),
    "lcz": ((62, 108), _FDN, [
        ("foundation/doors/lcz_door", (1, -2, 54.5), 0, (-60, 0, 0), None),
        ("foundation/doors/lcz_door", (-1, 2, 54.5), 180, (-60, 0, 0), None)]),
    "hcz": ((64, 108), _FDN, [
        ("foundation/doors/hcz_door_01", (3.5, 0, 54.5), 0, (50, 0, 0), None),
        ("foundation/doors/hcz_door_02", (-12, 0, 54.5), 0, (-50, 0, 0), None),
        ("foundation/doors/door_frame_hcz", (0, 0, 52.5), 90, None, None)]),
    "blast": ((188, 132), _BLAST, [("props_judgement/scp_blastdoor", (0, 0, 0), 0, (0, 0, 130), None)]),
}
FACES = {"east": 0, "north": 90, "west": 180, "south": 270}
DEFAULT_SOUNDS = {"prop_door": ("doors/door1_move.wav", "doors/door_metal_medium_open1.wav"),
                  "button": ("buttons/button8.wav", "buttons/button9.wav"),
                  "elevator": ("plats/elevator_move_loop1.wav",)}
ENTITY_KEYS = set("""button deal_damage decal elevator entity_mutator environment_light environment_volume
explosion interactable landmark lever logic_relay logic_timer onboarding_controller painted_grass
player_reference point_light portal power_monitor prop prop_door push push_trigger screen_shake
skybox_volume sound_emitter sound_volume spawn_point spot_light sprite stopwatch teleport
terrain_height_modifier terrain_hole text_screen trigger vai_npc_ammo_crate vai_npc_conversation
vai_npc_path_node vai_npc_spawner vai_npc_spot vehicle_path_node vkeycard_scanner water_volume""".split())


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def color(c):
    """'#ffddaa' or (r, g, b)"""
    if isinstance(c, str):
        c = [int(c.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4)]
    return {"r": int(c[0]), "g": int(c[1]), "b": int(c[2]), "a": 255}


def out(target, input, event=None, delay=None, **values):
    """One output: when `event` fires here, send `input` to the entity named `target`."""
    o = {"target": target, "input": input, "event": event}
    if delay:
        o["delay"] = delay
    if values:
        o["inputValues"] = values
    return o


def rects(w, h, holes):
    """Split the rectangle 0..w x 0..h minus holes (x0, y0, x1, y1) into rectangles."""
    xs = sorted({0, w, *(min(max(x, 0), w) for a in holes for x in (a[0], a[2]))})
    res = []
    for x0, x1 in zip(xs, xs[1:]):
        cuts = sorted((max(a[1], 0), min(a[3], h)) for a in holes if a[0] < x1 - 1e-6 and a[2] > x0 + 1e-6)
        y = 0
        for c0, c1 in cuts + [(h, h)]:
            if c0 - y > 1e-6:
                prev = next((r for r in res if r[2] == x0 and r[1] == y and r[3] == c0), None)
                if prev:                            # widen the neighbour instead of adding a sliver
                    res.remove(prev)
                    res.append((prev[0], y, x1, c0))
                else:
                    res.append((x0, y, x1, c0))
            y = max(y, c1)
    return res


class MeshBuilder:
    """Collects faces, then b.add(mesh). Points are in world units (inches)."""

    def __init__(self):
        self.verts, self.faces, self.mats, self.key = [], [], [], {}

    def _v(self, p):
        k = tuple(np.round(p, 3))
        if k not in self.key:
            self.key[k] = len(self.verts)
            self.verts.append(tuple(float(x) for x in p))
        return self.key[k] + 1

    def face(self, points, mat, facing, scale=1.0, shift=(0, 0), fit=False, rotate=0, smooth=0):
        """A flat convex polygon visible from the side `facing` points to.
        scale 1 repeats the texture every 128 units, 2 every 256. fit=True stretches one copy over the
        face. rotate turns the texture, in degrees. smooth is a smoothing group, 1 to 24."""
        P = np.asarray(points, float)
        n = sum(np.cross(P[k] - P[0], P[k + 1] - P[0]) for k in range(1, len(P) - 1))
        if np.linalg.norm(n) < 1e-6:
            raise ValueError(f"face has no area: {points}")
        n = unit(n)
        if abs((P - P[0]) @ n).max() > .5:
            raise ValueError(f"face is not flat: {points}")
        if n @ np.asarray(facing, float) > 0:           # stored clockwise from the visible side
            P = P[::-1]
        else:
            n = -n
        U = np.array([-1., 0, 0]) if n[2] > .999 else np.array([1., 0, 0]) if n[2] < -.999 else unit(np.cross(n, (0, 0, 1)))
        V = np.cross(U, n)
        if rotate:
            a = math.radians(rotate)
            U, V = U * math.cos(a) + V * math.sin(a), V * math.cos(a) - U * math.sin(a)
        sx, sy = scale if np.ndim(scale) else (scale, scale)
        du, dv = -(P @ U), P @ V
        if fit:
            sx, sy = np.ptp(du) / 128, np.ptp(dv) / 128
            shift = (-du.min() / sx, -dv.min() / sy)
        uvs = [(a / (128 * sx) + shift[0] / 128, c / (128 * sy) + shift[1] / 128) for a, c in zip(du, dv)]
        # angle whose forward is U and up is V
        pitch = math.degrees(math.asin(max(-1, min(1, -U[2]))))
        yaw = math.degrees(math.atan2(U[1], U[0]))
        left = np.cross(V, U)
        roll = math.degrees(math.atan2(left[2], V[2]))
        if mat not in self.mats:
            self.mats.append(mat)
        self.faces.append((Face([self._v(p) for p in P], self.mats.index(mat) + 1, uvs, (pitch, yaw, roll),
                                tuple(U), tuple(V), tuple(shift) if any(shift) else None,
                                (sx, sy) if (sx, sy) != (1, 1) else None), smooth))
        return self

    def rect(self, lo, hi, mat, facing, **kw):
        """Axis-aligned rectangle: lo and hi agree on exactly one axis."""
        lo, hi = np.minimum(lo, hi).astype(float), np.maximum(lo, hi).astype(float)
        flat = [k for k in range(3) if hi[k] - lo[k] < 1e-9]
        if len(flat) != 1:
            raise ValueError(f"rect needs exactly one flat axis: {lo} {hi}")
        a, b = [k for k in range(3) if k != flat[0]]
        pts = []
        for x, y in ((lo, lo), (hi, lo), (hi, hi), (lo, hi)):
            p = lo.copy()
            p[a], p[b] = x[a], y[b]
            pts.append(p)
        return self.face(pts, mat, facing, **kw)

    def box(self, lo, hi, mat, inside=False, skip=(), **kw):
        """Solid box, or with inside=True a hollow one seen from within. `mat` is a material or a dict
        with any of: top bottom north south east west side default. `skip` leaves faces out."""
        lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
        for name, axis, up in (("east", 0, 1), ("west", 0, 0), ("north", 1, 1), ("south", 1, 0), ("top", 2, 1), ("bottom", 2, 0)):
            m = mat
            if isinstance(mat, dict):
                m = mat.get(name) or (mat.get("side") if axis < 2 else None) or mat.get("default")
            if name in skip or not m:
                continue
            a, c = np.array(lo, float), np.array(hi, float)
            a[axis] = c[axis] = (hi if up else lo)[axis]
            f = np.zeros(3)
            f[axis] = (1 if up else -1) * (-1 if inside else 1)
            self.rect(a, c, m, f, **kw)
        return self

    def wall(self, start, end, height, mat, back=None, edge=None, thickness=8, openings=(), extend=0, caps=True, **kw):
        """Vertical wall whose front face runs start -> end with the front on the LEFT of that direction;
        thickness goes to the right. openings: (offset from start, width, height[, bottom]). edge is the
        material inside openings and on top (the ends get `back`): pass a plain one if `mat` has painted bands. extend makes the
        back longer than the front, (at start, at end), for outside corners.
        Unless you pass shift, the bottom edge of the texture sits on the floor."""
        s, e = np.asarray(start, float), np.asarray(end, float)
        L = math.hypot(*(e - s)[:2])
        d, up = np.append((e - s)[:2] / L, 0), np.array([0, 0, 1.])
        front = np.array([-d[1], d[0], 0])
        back, edge = back or mat, edge or mat
        holes = [(o[0], o[3] if len(o) > 3 else 0, o[0] + o[1], (o[3] if len(o) > 3 else 0) + o[2]) for o in openings]
        for h in holes:
            if h[0] < 0 or h[2] > L + 1e-6 or h[3] > height + 1e-6:
                raise ValueError(f"opening {h} does not fit in a wall {L:g} long and {height:g} high")
        sy = kw.get("scale", 1)
        kw.setdefault("shift", (0, (-s[2] / (sy[1] if np.ndim(sy) else sy)) % 128))
        q = lambda x, z, t: s + d * x + up * z - front * t
        e0, e1 = extend if np.ndim(extend) else (extend, extend)
        T, x0, x1 = thickness, -e0, L + e1
        for a, b0, c, b1 in rects(L, height, holes):
            self.face([q(a, b0, 0), q(c, b0, 0), q(c, b1, 0), q(a, b1, 0)], mat, front, **kw)
        if T <= 0:
            return self
        for a, b0, c, b1 in rects(x1 - x0, height, [(h[0] - x0, h[1], h[2] - x0, h[3]) for h in holes]):
            a, c = a + x0, c + x0
            self.face([q(a, b0, T), q(c, b0, T), q(c, b1, T), q(a, b1, T)], back, -front, **kw)
        for a, _, c, _ in rects(x1 - x0, 1, [(h[0] - x0, 0, h[2] - x0, 1) for h in holes if h[3] > height - 1e-6]):
            self.face([q(a + x0, height, 0), q(c + x0, height, 0), q(c + x0, height, T), q(a + x0, height, T)], edge, up, **kw)
        if caps:
            for x, f in ((x0, -d), (x1, d)):
                self.face([q(x, 0, 0), q(x, height, 0), q(x, height, T), q(x, 0, T)], back, f, **kw)
        for a, b0, c, b1 in holes:
            for x, f in ((a, d), (c, -d)):
                self.face([q(x, b0, 0), q(x, b1, 0), q(x, b1, T), q(x, b0, T)], edge, f, **kw)
            if b1 < height - 1e-6:
                self.face([q(a, b1, 0), q(c, b1, 0), q(c, b1, T), q(a, b1, T)], edge, -up, **kw)
            if b0 > 1e-6:
                self.face([q(a, b0, 0), q(c, b0, 0), q(c, b0, T), q(a, b0, T)], edge, up, **kw)
        return self

    def prism(self, polygon, z0, z1, mat, top=None, bottom=None, smooth=0, **kw):
        """Extrude a convex 2D outline (list of x, y) from z0 to z1: columns, plinths, pipes."""
        P = np.asarray(polygon, float)
        mid = P.mean(0)
        for a, b in zip(P, np.roll(P, -1, 0)):
            f = np.append((a + b) / 2 - mid, 0)
            self.face([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], mat, f, smooth=smooth, **kw)
        self.face([(*p, z1) for p in P], top or mat, (0, 0, 1), **kw)
        if bottom != "":
            self.face([(*p, z0) for p in P], bottom or mat, (0, 0, -1), **kw)
        return self

    def cylinder(self, center, radius, height, mat, sides=16, **kw):
        x, y, z = center
        ring = [(x + radius * math.cos(2 * math.pi * k / sides), y + radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
        return self.prism(ring, z, z + height, mat, smooth=1, **kw)

    def beam(self, a, b, width, mat, height=None, **kw):
        """Bar between two points at any slope: handrails, braces, girders, cables."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = unit(b - a)
        s = unit(np.cross(d, (0, 0, 1))) if abs(d[2]) < .999 else np.array([1., 0, 0])
        u = np.cross(s, d)
        s, u = s * width / 2, u * (height or width) / 2
        for f, g in ((s, u), (-s, u), (u, s), (-u, s)):
            self.face([a + f - g, b + f - g, b + f + g, a + f + g], mat, f, **kw)
        for p, f in ((a, -d), (b, d)):
            self.face([p - s - u, p + s - u, p + s + u, p - s + u], mat, f, **kw)
        return self

    def pipe(self, a, b, radius, mat, sides=8, **kw):
        """Round pipe between two points, without end caps."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = unit(b - a)
        s = unit(np.cross(d, (0, 0, 1))) if abs(d[2]) < .999 else np.array([1., 0, 0])
        u = np.cross(s, d)
        r = [(s * math.cos(t) + u * math.sin(t)) * radius for t in np.arange(sides) * 2 * math.pi / sides]
        for p, q in zip(r, r[1:] + r[:1]):
            self.face([a + p, b + p, b + q, a + q], mat, p + q, smooth=1, **kw)
        return self

    def trim(self, center, wall, width, height, mat, thickness=8, bottom=0, size=5, out=1.5, **kw):
        """Frame around an opening, for doors without one and for windows. center: middle of the opening at
        floor level, halfway through the wall; wall: 'x' or 'y' as in doorway. bottom: window sill height."""
        c, T, w, t = np.asarray(center, float), thickness / 2 + out, width / 2 - 1, bottom + height - 1
        parts = [(-w - size, bottom, -w, t), (w, bottom, w + size, t), (-w - size, t, w + size, t + size)]
        if bottom:
            parts.append((-w - size, bottom - size, w + size, bottom + 1))
            parts[:2] = [(a, bottom + 1, b, d) for a, _, b, d in parts[:2]]
        for a, z0, b, z1 in parts:
            lo, hi = ((a, -T), (b, T)) if wall == "x" else ((-T, a), (T, b))
            self.box(c + (*lo, z0), c + (*hi, z1), mat, **kw)
        return self

    def railing(self, points, mat, height=42, post=64, width=2):
        """Handrail with a middle bar and posts along a list of floor points; may slope."""
        up = np.array([0, 0, 1.])
        P = [np.asarray(p, float) for p in points]
        for a, b in zip(P, P[1:]):
            for h in (height, height / 2):
                self.beam(a + up * h, b + up * h, width, mat)
            n = max(1, math.ceil(np.linalg.norm(b - a) / post))
            for k in range(n + 1):
                p = a + (b - a) * k / n
                self.beam(p, p + up * (height - width / 2), width, mat)
        return self

    def stairs(self, start, direction, width, rise, steps, mat, run=12, **kw):
        """Solid stairs climbing from `start` (centre of the bottom edge) along 'north', 'east'...
        `rise` is the total height; keep rise / steps at 18 or less so players can walk up."""
        if rise / steps > 18:
            raise ValueError(f"steps are {rise / steps:.1f} high; players can only climb 18")
        d = np.array({"north": (0, 1, 0), "south": (0, -1, 0), "east": (1, 0, 0), "west": (-1, 0, 0)}[direction], float)
        w, up, s = np.array([-d[1], d[0], 0]) * width / 2, np.array([0, 0, 1.]), np.asarray(start, float)
        for k in range(steps):
            z0, z1, a, b = rise * k / steps, rise * (k + 1) / steps, s + d * run * k, s + d * run * (k + 1)
            self.face([a - w + up * z0, a + w + up * z0, a + w + up * z1, a - w + up * z1], mat, -d, **kw)
            self.face([a - w + up * z1, a + w + up * z1, b + w + up * z1, b - w + up * z1], mat, up, **kw)
            for v in (w, -w):
                self.face([a + v, b + v, b + v + up * z1, a + v + up * z1], mat, v, **kw)
        e = s + d * run * steps
        return self.face([e - w, e + w, e + w + up * rise, e - w + up * rise], mat, d, **kw)

    def geometry(self, surfaceprop):
        V = np.array(self.verts)
        return Geometry(tuple(V.mean(0)), self.verts, [f for f, _ in self.faces],
                        [(m, surfaceprop(m)) for m in self.mats],
                        [(k, 1 << (s - 1)) for k, (_, s) in enumerate(self.faces, 1) if s])


class Build:
    def __init__(self, name, packs=(), settings=None, seed=1):
        """packs: .gma files or folders to take models, textures and sounds from."""
        self.name, self.store = name, assets.Store(packs)
        self.settings, self.camera = settings or [], None
        self.groups, self.meshes, self.entities = [], [], {}
        self.current, self.used = 0, set()
        self.props = {}
        cat = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalog", "materials.json")
        if os.path.exists(cat):
            self.props = {k: v["surfaceprop"] for k, v in json.load(open(cat)).items() if v.get("surfaceprop")}
        fronts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fronts.json")
        self.fronts = {k: v["front"] for k, v in json.load(open(fronts)).items()} if os.path.exists(fronts) else {}
        self.rng = random.Random(f"{name}{seed}")

    def _id(self, top):
        while True:
            i = self.rng.randrange(1000, top)
            if i not in self.used:
                self.used.add(i)
                return i

    @classmethod
    def load(cls, path, packs=(), name=None):
        """Continue an existing scene. Everything in it is kept; add to it, then save()."""
        s = vscene.loads(open(path, "rb").read())
        b = cls(name or s.name, packs, json.loads(s.settings))
        b.camera, b.groups, b.entities = s.camera, s.groups, json.loads(s.entities) or {}
        b.meshes = [(m, vscene.unpack_mesh(m.blob)) for m in s.meshes]
        b.used = {m.id for m in s.meshes} | {g.id for g in s.groups} | {int(k) for k in b.entities}
        return b

    def texture(self, name, image, surfaceprop="concrete", decal=False):
        """Turn a PNG/JPG (path or PIL image) into a material called `name`, e.g. 'mybuild/warning_sign'.
        decal=True keeps transparency and is what b.decal() needs. Wide or tall pictures keep their detail:
        the long side is stored at 1024 when it is at least 1.5 times the short one."""
        from PIL import Image
        n = assets.norm(name)
        im = Image.open(image) if isinstance(image, (str, os.PathLike)) else image
        r = max(im.size) / min(im.size)
        a, c = (512, 512) if r < 1.5 else (1024, 512) if r < 2.9 else (1024, 256)
        size = (a, c) if im.width >= im.height else (c, a)
        self.store.add(f"materials/{n}.vtf", assets.make_vtf(im, decal, size))
        extra = '\t"$translucent" "1"\n\t"$decal" "1"\n\t"$decalscale" "0.25"\n' if decal else ""
        self.store.add(f"materials/{n}.vmt", f'"LightmappedGeneric"\n{{\n\t"$basetexture" "{n}"\n\t"$surfaceprop" "{surfaceprop}"\n{extra}}}\n'.encode())
        return n

    # ---- groups and prefabs ----
    def group(self, parent=0):
        """Use as `with b.group():` so the pieces move together in the editor."""
        return self._scope(Group(self._id(65535), parent or self.current, GROUP))

    def prefab(self):
        """`with b.prefab() as p:` build once around (0, 0, 0), then b.place(p, pos, angles)."""
        return self._scope(Group(self._id(65535), 0, PREFAB))

    def place(self, prefab, pos, angles=(0, 0, 0)):
        self.groups.append(Group(self._id(65535), self.current, INSTANCE, prefab, (*map(float, pos), *map(float, angles))))

    def _scope(self, g):
        build = self
        self.groups.append(g)

        class Scope:
            def __enter__(self):
                self.old, build.current = build.current, g.id
                return g.id

            def __exit__(self, *a):
                build.current = self.old
        return Scope()

    # ---- geometry ----
    def mesh(self):
        return MeshBuilder()

    def add(self, mesh, collisions=True, **data):
        """data goes to the mesh's own settings, e.g. lightBlocking=0.8, voiceMode='passthrough'."""
        if len(mesh.faces) > 400:
            raise ValueError(f"{len(mesh.faces)} faces in one mesh; split it (largest seen in real builds is 403)")
        if len(mesh.mats) > 250:
            raise ValueError("too many materials in one mesh")
        geo = mesh.geometry(self.surfaceprop)
        d = {"collisions": True, **data} if collisions else dict(data)
        self.meshes.append((Mesh(self._id(65535), vscene.compact(d or []), self.current, vscene.pack_mesh(geo)), geo))
        return self

    def surfaceprop(self, mat):
        m = assets.norm(mat)
        if m in self.props:
            return self.props[m]
        p = "materials/" + m + ".vmt"
        return (self.store.vmt(p).get("$surfaceprop") if p in self.store else None) or "concrete"

    def room(self, lo, hi, wall, floor, ceiling=None, outside=None, thickness=8, doors=(), windows=(), sides="nsew", edge=None, wall_kw=None, floor_kw=None, ceiling_kw=None, **kw):
        """Rectangular room. lo/hi are the INSIDE corners. Walls, floor and ceiling are separate meshes.
        doors: (side, centre, width, height); centre is the world x (north/south) or y (east/west).
        windows: (side, centre, width, height, bottom). Rooms that share a wall: leave that side out of
        `sides` in one of them, and leave `thickness` between their insides.
        edge: material inside the openings. scale, shift and so on apply to everything; wall_kw, floor_kw and
        ceiling_kw (dicts) override them for one part. Leave floor or ceiling None to make your own."""
        wall_kw, floor_kw, ceiling_kw = ({**kw, **(x or {})} for x in (wall_kw, floor_kw, ceiling_kw))
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        h, T = z1 - z0, thickness
        runs = {"south": ((x1, y0), (x0, y0)), "north": ((x0, y1), (x1, y1)),
                "west": ((x0, y0), (x0, y1)), "east": ((x1, y1), (x1, y0))}
        runs = {k: (b, a) for k, (a, b) in runs.items()}          # inside of the room on the left
        for o in (*doors, *windows):
            if o[0] not in runs or o[0][0] not in sides:
                raise ValueError(f"opening on missing side {o[0]!r}")
        m = self.mesh()
        for side, (a, b) in runs.items():
            if side[0] not in sides:
                continue
            ax = 0 if side in ("north", "south") else 1
            op = []
            for o in (*doors, *windows):
                if o[0] == side:
                    op.append((abs(o[1] - a[ax]) - o[2] / 2, *o[2:]))
            m.wall((*a, z0), (*b, z0), h, wall, back=outside or wall, edge=edge or wall, thickness=T,
                   openings=op,
                   extend=(T * ("w" in sides), T * ("e" in sides)) if side == "south" else
                          (T * ("e" in sides), T * ("w" in sides)) if side == "north" else 0,
                   caps=ax == 0 or not {"n", "s"} <= set(sides), **wall_kw)
        if m.faces:
            self.add(m)
        # floor and ceiling run under the walls this room owns, so rooms sharing a wall never overlap
        X0, X1 = x0 - T * ("w" in sides), x1 + T * ("e" in sides)
        Y0, Y1 = y0 - T * ("s" in sides), y1 + T * ("n" in sides)
        if floor:
            self.add(self.mesh().box((X0, Y0, z0 - T), (X1, Y1, z0), {"top": floor, "default": outside or floor}, **floor_kw))
        if ceiling:
            self.add(self.mesh().box((X0, Y0, z1), (X1, Y1, z1 + T), {"bottom": ceiling, "default": outside or ceiling}, **ceiling_kw))
        return self

    def window(self, center, wall, width, height, bottom, glass, frame, thickness=8, **kw):
        """Frame and pane for a window opening cut with windows=(side, centre, width, height, bottom)."""
        self.add(self.mesh().trim(center, wall, width, height, frame, thickness, bottom, **kw))
        c, h = np.asarray(center, float), np.array([width / 2 - 1, .5] if wall == "x" else [.5, width / 2 - 1])
        self.add(self.mesh().box((*(c[:2] - h), c[2] + bottom + 1), (*(c[:2] + h), c[2] + bottom + height - 1), glass,
                                 skip=("top", "bottom") + (("east", "west") if wall == "x" else ("north", "south"))), lightBlocking=0)

    # ---- entities ----
    def entity(self, key, pos, angles=(0, 0, 0), **fields):
        """Any entity. Fields are written as given; most start with st_ (see the guide's table)."""
        if key not in ENTITY_KEYS:
            raise ValueError(f"unknown entity {key!r}; known: {sorted(ENTITY_KEYS)}")
        e = {"key": key, "Pos": [float(x) for x in pos], "Angles": [float(x) for x in angles]}
        e.update({k: v for k, v in fields.items() if v is not None})
        if self.current:
            e["groupID"] = self.current
        model = self.model_of(e)
        if model and "Mins" not in e and model in self.store and key != "prop_door":
            i, s = self.store.model_info(model), e.get("Scale", 1)
            e["Mins"], e["Maxs"] = [x * s for x in i["hull_mins"]], [x * s for x in i["hull_maxs"]]
        self.entities[str(self._id(999999))] = e
        return e

    @staticmethod
    def model_of(e):
        return e.get("st_model") or (SCANNERS.get(e.get("st_scanner_type")) if e["key"] == "vkeycard_scanner" else None) or DEFAULT_MODELS.get(e["key"])

    def size(self, model):
        i = self.store.model_info(model)
        return np.array(i["mins"]), np.array(i["maxs"])

    def prop(self, model, pos, angles=(0, 0, 0), scale=None, skin=None, tint=None, name=None, on_floor=False, face=None, turn=0, center=False, **kw):
        """on_floor=True treats pos as the floor point and lifts the model so its bottom touches it.
        center=True puts the middle of the model over pos; many models have their origin at a corner.
        face='north' turns the model's front that way (fronts come from tools/fronts.json); turn adds
        degrees to the yaw. on_floor and center expect an upright model (no pitch or roll)."""
        if face:
            f = self.fronts.get(assets.norm(model))
            if f not in ("+x", "+y", "-x", "-y"):
                raise ValueError(f"{model} has no known front (tools/fronts.json); use angles and check in a preview")
            angles = (0, (FACES[face] - {"+x": 0, "+y": 90, "-x": 180, "-y": 270}[f]) % 360, 0)
        angles = (angles[0], angles[1] + turn, angles[2])
        if center:
            c, a = sum(self.size(model))[:2] / 2 * (scale or 1), math.radians(angles[1])
            pos = (pos[0] - c[0] * math.cos(a) + c[1] * math.sin(a), pos[1] - c[0] * math.sin(a) - c[1] * math.cos(a), pos[2])
        if on_floor:
            pos = (pos[0], pos[1], pos[2] - self.size(model)[0][2] * (scale or 1))
        return self.entity("prop", pos, angles, st_model=model, Scale=scale, st_scale=scale, st_skin=skin,
                           Color=color(tint) if tint else None, st_targetname=name, **kw)

    def door(self, model, pos, angles=(0, 0, 0), slide=(0, 0, 0), swing=None, name=None, sounds=None, usable=False, **kw):
        """slide: local (x, y, z) movement when open. swing: degrees around the model origin.
        sounds: dict with any of open opened close closed. usable lets players open it with E."""
        for k, v in (sounds or {}).items():
            kw[f"st_{k}_sound"] = v
        return self.entity("prop_door", pos, angles, st_model=model, st_targetname=name,
                           st_move_vector="[%g %g %g]" % tuple(slide),
                           st_move_angle="{0 %g 0}" % swing if swing else None, st_usable=usable or None, **kw)

    def surfaces(self, model, scale=1.0):
        """Heights above the model's bottom where things can stand: shelves, table top, but also rims and
        feet. For the one main surface use b.top(model)."""
        z0 = float(self.size(model)[0][2]) * scale
        return [round(z - z0, 1) for z in self.store.surfaces(model, scale)]

    def top(self, model, scale=1.0):
        """Height of a table's or desk's working surface: the highest large one, not its rim."""
        z0, levels = float(self.size(model)[0][2]) * scale, self.store.surfaces(model, scale)
        if not levels:
            raise ValueError(f"{model} has no flat top")
        return round(max(z for z, a in levels.items() if a >= max(levels.values()) / 2) - z0, 1)

    @staticmethod
    def opening(kind):
        """(width, height) of the wall opening for a door set from DOORWAYS."""
        return DOORWAYS[kind][0]

    def doorway(self, kind, center, wall, name=None, opens_to=None, sounds=None, usable=False, skin=None, **kw):
        """A complete door set, frame included, placed like the working builds do. center: middle of the
        opening at floor level, halfway through the wall. wall: 'x' runs east-west, 'y' north-south.
        Cut the opening with b.opening(kind). opens_to: side hinged doors swing to, 'north', 'east'..."""
        _, own, parts = DOORWAYS[kind]
        sides = {"x": ("north", "south"), "y": ("west", "east")}[wall]
        if opens_to and opens_to not in sides:
            raise ValueError(f"a door in a wall along {wall} opens to {sides[0]} or {sides[1]}")
        yaw, turn = (0 if wall == "x" else 90), (-1 if opens_to == sides[1] else 1)
        if sounds is None:
            have = all("sound/" + s in self.store for s in own.values() if s is not True)
            sounds = own if have else {}
        for model, p, y, slide, swing in parts:
            x, w = (p[0], p[1]) if wall == "x" else (-p[1], p[0])
            pos, model = (center[0] + x, center[1] + w, center[2] + p[2]), f"models/{model}.mdl"
            if slide or swing:
                self.door(model, pos, (0, (yaw + y) % 360, 0), slide or (0, 0, 0), swing and swing * turn, name,
                          sounds, usable, st_door_skin_override=skin, **kw)
            else:
                self.prop(model, pos, (0, (yaw + y) % 360, 0))

    def door_cycle(self, door, seconds=5, pos=(0, 0, 0)):
        """A relay that opens `door`, closes it after `seconds`, and ignores calls meanwhile. Returns its
        name: trigger it from any number of buttons with out(name, 'Trigger')."""
        n = f"{door}_cycle"
        self.relay(n, pos, [out(n, "Disable"), out(door, "SetDoorOpen"), out(door, "SetDoorClosed", delay=seconds),
                            out(n, "Enable", delay=seconds + 1)])
        return n

    def airlock(self, name, door_a, door_b, pos=(0, 0, 0), delay=5, start_open=None):
        """Two doors that are never open together, wired like the airlocks in biowing: every trigger closes
        the open door and opens the other `delay` seconds later. Returns the relay to trigger. Create the
        doors first. start_open: name of the door that starts open; otherwise the first use opens door_a.
        `delay` must be longer than the doors take to close: 5 is proven with bunker_double and st_move_speed unset."""
        if start_open:
            hit = [e for e in self.entities.values() if e["key"] == "prop_door" and e.get("st_targetname") == start_open]
            if start_open not in (door_a, door_b) or not hit:
                raise ValueError("start_open must be one of the two doors, created before the airlock")
            for e in hit:
                e["st_start_open"] = True
        toggle, to = f"{name}_toggle", {door_a: f"{name}_open_a", door_b: f"{name}_open_b"}
        first = door_b if start_open == door_a else door_a
        for k, (door, other) in enumerate(((door_a, door_b), (door_b, door_a))):
            self.relay(to[door], np.add(pos, (8 * k - 4, 16, 0)), [
                out(toggle, "Disable"), out(other, "SetDoorClosed"), out(door, "SetDoorOpen", delay=delay),
                out(to[door], "Disable", delay=delay), out(to[other], "Enable", delay=delay),
                out(toggle, "Enable", delay=delay + 1)], start_enabled=None if door == first else False)
        self.relay(toggle, pos, [out(to[door_a], "Trigger"), out(to[door_b], "Trigger")])
        return toggle

    def door_size(self, model):
        """(width, height) of the wall opening this door model fills."""
        lo, hi = self.size(model)
        return round(max((hi - lo)[:2]), 1), round(hi[2] - lo[2], 1)

    def fit_door(self, model, center, wall, open="slide", name=None, flip=False, **kw):
        """Door that fills an opening. center: middle of the opening at floor level, halfway through the
        wall. wall: 'x' if the wall runs east-west, 'y' if north-south. open: 'slide' (sideways into the
        wall), 'up', or 'swing' (only for models whose origin is at the hinge). flip mirrors it."""
        lo, hi = self.size(model)
        axis = 0 if hi[0] - lo[0] >= hi[1] - lo[1] else 1
        yaw = (0 if axis == "xy".index(wall) else 90) + (180 if flip else 0)
        mid = np.append((lo[:2] + hi[:2]) / 2, lo[2])
        a = math.radians(yaw)
        off = np.array([mid[0] * math.cos(a) - mid[1] * math.sin(a), mid[0] * math.sin(a) + mid[1] * math.cos(a), mid[2]])
        w, h = self.door_size(model)
        slide, swing = [0, 0, 0], None
        if open == "slide":
            slide[axis] = -(w - 4)
        elif open == "up":
            slide[2] = h - 4
        elif open == "swing":
            if abs(mid[axis]) < w / 4:
                raise ValueError(f"{model} has its origin in the middle, so it cannot swing; use 'slide'")
            swing = 90 if mid[axis] > 0 else -90
        else:
            raise ValueError("open must be slide, up or swing")
        return self.door(model, np.asarray(center, float) - off, (0, yaw, 0), slide, swing, name, **kw)

    def scanner(self, pos, angles, door=None, clearance=None, name=None, style=2, outputs=None, auto_close=None, **kw):
        """Keycard scanner. `door` toggles that door; with auto_close=seconds it opens and closes itself, and
        all scanners of that door ignore cards until it has closed (they share the name '<door>_scanner').
        The front of the scanner faces along `angles`. style 1, 2 or 3 picks the casing."""
        outs = [dict(o, event=o["event"] or "OnAccessGranted") for o in outputs or []]
        if door and auto_close:
            name, ev = name or f"{door}_scanner", "OnAccessGranted"
            outs += [out(door, "SetDoorOpen", ev), out(door, "SetDoorClosed", ev, auto_close),
                     out(name, "Disable", ev), out(name, "Enable", ev, auto_close + 1)]
        elif door:
            outs += [out(door, "ToggleDoor", "OnAccessGranted")]
        return self.entity("vkeycard_scanner", pos, angles, st_scanner_type=f"vkeycard_scanner_scp{style}",
                           st_clearance=clearance, st_targetname=name, outputs=outs or None, **kw)

    def button(self, pos, angles=(0, 0, 0), outputs=(), model=None, name=None, **kw):
        return self.entity("button", pos, angles, st_model=model, st_targetname=name,
                           outputs=[dict(o, event=o["event"] or "OnPressed") for o in outputs] or None, **kw)

    def relay(self, name, pos, outputs, start_enabled=None, **kw):
        return self.entity("logic_relay", pos, st_targetname=name, st_start_enabled=start_enabled,
                           outputs=[dict(o, event=o["event"] or "OnTrigger") for o in outputs], **kw)

    def point_light(self, pos, radius=300, brightness=100, tint="#ffffff", **kw):
        return self.entity("point_light", pos, st_radius=radius, st_brightness=brightness, st_color=color(tint), **kw)

    def spot_light(self, pos, angles=(90, 0, 0), radius=400, brightness=130, tint="#ffffff", inner=30, outer=60, **kw):
        """angles (90, 0, 0) points straight down. inner/outer are the penumbra angles."""
        return self.entity("spot_light", pos, angles, st_radius=radius, st_brightness=brightness, st_color=color(tint),
                           st_penumbra_start=inner, st_penumbra_end=outer, **kw)

    def decal(self, material, pos, facing, width=64, height=64, turn=0, **kw):
        """Sticker on a surface. facing: the way the picture looks out, e.g. 'north' on the south wall of
        a room, 'up' on a floor. Angles work too; they point INTO the surface, unlike a scanner's.
        On floors the top of the picture points east; turn=90 makes it north."""
        into = {"west": (0, 0, 0), "south": (0, 90, 0), "east": (0, 180, 0), "north": (0, 270, 0),
                "up": (90, 0, 0), "down": (-90, 0, 0)}
        ang = into[facing] if isinstance(facing, str) else facing
        if turn:
            ang = (ang[0], ang[1] + turn, ang[2]) if abs(ang[0]) == 90 else (ang[0], ang[1], ang[2] + turn)
        d = min(16, width / 4, height / 4)
        return self.entity("decal", pos, ang, st_material=material, st_width=width, st_height=height,
                           Mins=[-d, -width / 2, -height / 2], Maxs=[d, width / 2, height / 2], **kw)

    def sound(self, sound, pos, radius=300, volume=0.2, **kw):
        return self.entity("sound_emitter", pos, st_sound=sound, st_radius=radius, st_volume=volume, **kw)

    def trigger(self, name, center, size, outputs=(), key="trigger", **kw):
        return self.entity(key, center, st_targetname=name, st_bounds=[{
            "angle": "{0 0 0}", "size": "[%g %g %g]" % tuple(size), "pos": "[0 0 0]"}], outputs=list(outputs) or None, **kw)

    # ---- saving ----
    def files(self):
        """(files needed, files not found in any pack)"""
        need, missing = set(), set()
        for _, g in self.meshes:
            for m, _ in g.materials:
                need |= self.store.material_files(m, missing)
        for e in self.entities.values():
            m = self.model_of(e)
            if m:
                need |= self.store.model_files(m, missing)
            for k in ("st_material", "st_skysphere_texture"):
                if e.get(k):
                    need |= self.store.material_files(e[k], missing)
            snd = [v for k, v in e.items() if "sound" in k and isinstance(v, str) and v]
            for s in snd + ([] if snd else list(DEFAULT_SOUNDS.get(e["key"], ()))):
                p = "sound/" + assets.norm(s)
                (need if p in self.store else missing).add(p)
        return need, missing

    def save(self, folder, allow_missing=False):
        """Write <name>.gma and <name>.vscene.dat, check them, and report anything not in the packs."""
        need, missing = self.files()
        hard = sorted(m for m in missing if m.endswith((".mdl", ".vmt", ".png", ".wav", ".mp3")))
        used = {assets.norm(m) for _, g in self.meshes for m, _ in g.materials}
        used |= {assets.norm(e.get(k, "")) for e in self.entities.values() for k in ("st_material",)}
        fatal = [m for m in hard if m.endswith(".mdl") or m[10:].removesuffix(".vmt") in used or m.startswith("sound/")]
        if fatal and not allow_missing:
            hints = [f + "".join(f"\n      did you mean {m} ?" for m in self.store.close_matches(f)) for f in fatal]
            raise SystemExit("not in any pack:\n  " + "\n  ".join(hints) + "\nPick something from catalog/, add a pack that has it, "
                             "or save(allow_missing=True) if the server already has these files.")
        P = np.array([v for _, g in self.meshes for v in g.verts] + [e["Pos"] for e in self.entities.values()] or [(0, 0, 0)])
        cam = self.camera
        if cam is None:
            lo, hi = P.min(0), P.max(0)
            span = np.linalg.norm(hi - lo)
            cam = (lo[0] - span * .35, lo[1] - span * .35, hi[2] + span * .55, 40, 45, 0)
        scene = Scene(self.name, vscene.content_block(need), camera=tuple(cam), settings=vscene.compact(self.settings),
                      groups=self.groups, meshes=[m for m, _ in self.meshes], entities=vscene.compact(self.entities or []))
        import hashlib
        scene.light_hash = hashlib.sha256(scene.entities + b"".join(m.blob[1:65] for m in scene.meshes)).hexdigest()
        os.makedirs(folder, exist_ok=True)
        base = os.path.join(folder, self.name)
        with open(base + ".vscene.dat", "wb") as f:
            f.write(vscene.dumps(scene))
        pack = None
        if need:
            pack = base + ".gma"
            with open(pack, "wb") as f:
                f.write(gma.write({p: self.store.read(p) for p in need}, "CNLIB GMA", "mesh editor kit"))
        problems = vscene.check(base + ".vscene.dat", pack)[1]
        faces = sum(len(g.faces) for _, g in self.meshes)
        print(f"{base}.vscene.dat: {len(self.meshes)} meshes, {faces} faces, {len(self.entities)} entities")
        if pack:
            print(f"{pack}: {len(need)} files, {os.path.getsize(pack) / 1e6:.1f} MB")
        if pack and os.path.getsize(pack) > 40e6:
            cost = {}
            for m in {self.model_of(e) for e in self.entities.values()} - {None}:
                cost[m] = sum(len(self.store.read(p)) for p in self.store.model_files(m)) / 1e6
            for m in {m for _, g in self.meshes for m, _ in g.materials}:
                cost[m] = sum(len(self.store.read(p)) for p in self.store.material_files(m)) / 1e6
            big = sorted(cost.items(), key=lambda x: -x[1])[:6]
            print("biggest (shared files counted for each): " + ", ".join(f"{k.split('/')[-1]} {v:.0f} MB" for k, v in big))
        soft = sorted(set(hard) - set(fatal))
        if soft:
            print(f"note: {len(soft)} optional files (other skins, HDR cubemaps) are not in the packs")
        if fatal:
            print("NOT PACKED, the server must already have:\n  " + "\n  ".join(fatal))
        for p in problems:
            print("PROBLEM", p)
        return scene
