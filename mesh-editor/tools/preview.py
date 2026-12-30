#!/usr/bin/env python3
"""Draw a .vscene.dat to PNG so you can look at your work. Simple shading, not the game's lighting.

  python preview.py scene.vscene.dat --packs ../packs --view iso top 200,40,64,0,90 --cut 126 --out shots.png
  python preview.py --model props/office_chair.mdl elan/rooms/props/monitor.mdl --packs ../packs --out models.png

--view   any number of: iso, iso2 (opposite corner), top, cam (saved camera), or x,y,z,pitch,yaw to stand
         inside. Several views become one labelled picture, 640 wide each.
--size   WIDTHxHEIGHT of a single picture, or just the width.
--cut Z  hides everything above height Z. --open draws doors open. --box draws props as boxes (fast).
--light  rough lighting from the scene's lights: no shadows, so light leaks through walls. Without it
         everything is evenly lit, also rooms that will be black in the game. environment_light is
         drawn as an even glow on everything with open sky above it.
--model  draws models from their +x, +y, -x and -y side, then their other skins.
A .gma next to the scene is used automatically. Faces are one-sided like in the editor.
"""
import argparse, json, math, os, re, sys
from struct import error as struct_error

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):         # several views run side by side already
    os.environ.setdefault(_k, "1")

import numpy as np
from PIL import Image, ImageDraw

import assets, vscene
from kit import DEFAULT_MODELS, SCANNERS


def rotation(angles):
    p, y, r = (math.radians(a) for a in angles)
    cp, sp, cy, sy, cr, sr = math.cos(p), math.sin(p), math.cos(y), math.sin(y), math.cos(r), math.sin(r)
    return np.array([[cp * cy, sr * sp * cy - cr * sy, cr * sp * cy + sr * sy],
                     [cp * sy, sr * sp * sy + cr * cy, cr * sp * sy - sr * cy],
                     [-sp, sr * cp, cr * cp]])


def fallback(name):
    h = sum(ord(c) * (i + 7) for i, c in enumerate(name))
    c = .35 + .4 * np.array([(h * k % 97) / 97 for k in (3, 5, 7)])
    return np.concatenate([c, [1]])[None, None]


class Canvas:
    def __init__(self, w, h, eye, angles, fov=75, ortho=None):
        self.w, self.h, self.ortho = w, h, ortho
        self.eye, self.R = np.asarray(eye, float), rotation(angles)
        self.f = w / 2 / math.tan(math.radians(fov) / 2)
        self.rgb = np.full((h, w, 3), .11)
        self.z = np.full((h, w), np.inf)
        self.n = np.zeros((h, w, 3))

    def draw(self, P, UV, T, tex, two_sided=False, alpha=False, tint=1.0):
        """Triangles are clockwise from their visible side."""
        c = (P - self.eye) @ self.R             # forward, left, up
        T = np.asarray(T)
        if self.ortho:
            sx, sy, w = self.w / 2 - c[:, 1] * self.ortho, self.h / 2 - c[:, 2] * self.ortho, np.ones(len(P))
        else:
            T = T[(c[T, 0] > 1).any(1)]
            if (c[T, 0] <= 1).any():
                P, UV, T, c = self._clip(UV, T, c)
            w = 1 / np.maximum(c[:, 0], 1e-3)
            sx, sy = self.w / 2 - c[:, 1] * self.f * w, self.h / 2 - c[:, 2] * self.f * w
        if not len(T):
            return
        a, b, d = T.T
        area = (sx[b] - sx[a]) * (sy[d] - sy[a]) - (sx[d] - sx[a]) * (sy[b] - sy[a])
        lo_x, hi_x = np.minimum.reduce([sx[a], sx[b], sx[d]]), np.maximum.reduce([sx[a], sx[b], sx[d]])
        lo_y, hi_y = np.minimum.reduce([sy[a], sy[b], sy[d]]), np.maximum.reduce([sy[a], sy[b], sy[d]])
        ok = (abs(area) > 1e-6) & (hi_x > 0) & (lo_x < self.w) & (hi_y > 0) & (lo_y < self.h)
        ok &= two_sided | (area > 0)
        n = np.cross(c[b] - c[a], c[d] - c[a])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        world = n @ self.R.T
        away = (n[:, 0] if self.ortho else (n * c[a]).sum(1)) > 0
        shade = .45 + .35 * abs(n[:, 0]) + .12 * abs(world[:, 2]) + .08 * abs(world[:, 0])
        th, tw = tex.shape[:2]
        for t in np.flatnonzero(ok):
            i, j, k = T[t]
            x0, x1 = max(int(lo_x[t]), 0), min(int(hi_x[t]) + 1, self.w)
            y0, y1 = max(int(lo_y[t]), 0), min(int(hi_y[t]) + 1, self.h)
            X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
            u = ((sx[j] - X) * (sy[k] - Y) - (sx[k] - X) * (sy[j] - Y)) / area[t]
            v = ((sx[k] - X) * (sy[i] - Y) - (sx[i] - X) * (sy[k] - Y)) / area[t]
            q = 1 - u - v
            hit = (u >= -1e-6) & (v >= -1e-6) & (q >= -1e-6)
            if not hit.any():
                continue
            iw = u * w[i] + v * w[j] + q * w[k]
            z = u * c[i, 0] + v * c[j, 0] + q * c[k, 0] if self.ortho else 1 / np.maximum(iw, 1e-9)
            hit &= z < self.z[y0:y1, x0:x1]
            if not hit.any():
                continue
            uv = (u[..., None] * UV[i] * w[i] + v[..., None] * UV[j] * w[j] + q[..., None] * UV[k] * w[k]) / iw[..., None]
            mid = (UV[i] + UV[j] + UV[k]) / 3
            uv = np.nan_to_num(uv + (mid - uv) * 1e-4)       # stay off the seam of a repeating texture
            s = tex[(np.floor(uv[..., 1] * th).astype(int)) % th, (np.floor(uv[..., 0] * tw).astype(int)) % tw]
            col = np.clip(s[..., :3] * tint * shade[t] * 1.25, 0, 1)
            dst = self.rgb[y0:y1, x0:x1]
            if alpha == "blend":
                m = hit & (s[..., 3] > .05)
                o = np.maximum(s[..., 3:], .15)
                dst[m] = (col * o + dst * (1 - o))[m]
            else:
                m = hit & (s[..., 3] > .5) if alpha else hit
                dst[m] = col[m]
                self.z[y0:y1, x0:x1][m] = z[m]
                self.n[y0:y1, x0:x1][m] = -world[t] if away[t] else world[t]

    @staticmethod
    def _clip(UV, T, c):
        cs, us, ts, n = [c], [UV], [], len(c)
        for tri in T:
            if (c[tri, 0] > 1).all():
                ts.append(tri)
                continue
            poly = []
            for a, b in zip(tri, np.roll(tri, -1)):
                if c[a, 0] > 1:
                    poly.append((c[a], UV[a]))
                if (c[a, 0] > 1) != (c[b, 0] > 1):
                    t = (1 - c[a, 0]) / (c[b, 0] - c[a, 0])
                    poly.append((c[a] + t * (c[b] - c[a]), UV[a] + t * (UV[b] - UV[a])))
            cs.append(np.array([p[0] for p in poly]))
            us.append(np.array([p[1] for p in poly]))
            ts += [(n, n + k, n + k + 1) for k in range(1, len(poly) - 1)]
            n += len(poly)
        c = np.vstack(cs)
        return c, np.vstack(us), np.array(ts).reshape(-1, 3).astype(int), c

    def light(self, lamps, ambient=.05, sky=None):
        """lamps: [(position, direction or None, cos of outer angle, radius, brightness, rgb)]"""
        q = 3                                       # one light sample per 3 x 3 pixels is plenty
        X, Y = np.meshgrid(np.arange(0, self.w, q) + 1.5, np.arange(0, self.h, q) + 1.5)
        Z, N = self.z[::q, ::q], self.n[::q, ::q]
        ok = np.isfinite(Z)
        N, z, a, c = N[ok], Z[ok], (self.w / 2 - X[ok]), (self.h / 2 - Y[ok])
        k = 1 / self.ortho if self.ortho else z / self.f
        P = self.eye + np.stack([z, a * k, c * k], 1) @ self.R.T
        L = np.full((len(P), 3), float(ambient))
        for pos, way, cone, radius, power, rgb in lamps:
            d = pos - P
            if ((d ** 2).sum(1) > radius ** 2).all():
                continue
            r = np.maximum(np.linalg.norm(d, axis=1), 1)
            f = np.clip(1 - r / radius, 0, 1) ** 1.5 * power / 90 * (.35 + .65 * np.clip((d * N).sum(1) / r, 0, 1))
            if way is not None:
                f = f * np.clip((-(d @ way) / r - cone) / max(1 - cone, .01) * 3, 0, 1)
            L += f[:, None] * rgb
        if sky:
            roof, glow = sky
            L[~roof.covered(P + N * 24)] += glow
        full = np.ones(Z.shape + (3,))
        full[ok] = np.minimum(L, 1.6)
        self.rgb *= full.repeat(q, 0).repeat(q, 1)[:self.h, :self.w]

    def image(self):
        return Image.fromarray((np.clip(self.rgb, 0, 1) * 255).astype("u1"))


BOX = np.array([[0, 1, 3, 2], [5, 4, 6, 7], [4, 0, 2, 6], [1, 5, 7, 3], [4, 5, 1, 0], [2, 3, 7, 6]])


def box_mesh(lo, hi):
    P = np.array([[x, y, z] for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])], float)
    return P, np.zeros((8, 2)), np.vstack([BOX[:, [0, 1, 2]], BOX[:, [0, 2, 3]]])


def placements(s):
    """[(group id filter, world matrix)] expanding prefab instances."""
    by = {g.id: g for g in s.groups}
    out = []

    def inside_prefab(gid):
        while gid:
            if by[gid].kind == vscene.PREFAB:
                return gid
            gid = by[gid].parent
        return 0
    for item, gid in [(m, m.group) for m in s.meshes] + [(e, e.get("groupID", 0)) for e in (json.loads(s.entities) or {}).values()]:
        pre = inside_prefab(gid) if gid in by else 0
        if not pre:
            out.append((item, np.eye(3), np.zeros(3)))
        else:
            for g in s.groups:
                if g.kind == vscene.INSTANCE and g.prefab == pre:
                    out.append((item, rotation(g.transform[3:]), np.array(g.transform[:3])))
    return out


def render(s, store, view="iso", size=(1280, 720), cut=None, boxes=False, fov=75, tools=False, open_doors=False, light=False, ss=2, missing=None):
    items = placements(s)
    size = (size[0] * ss, size[1] * ss)
    pts = []
    for it, R, t in items:
        if isinstance(it, vscene.Mesh):
            pts.append(np.array(vscene.unpack_mesh(it.blob).verts) @ R.T + t)
        elif it["key"] in ("prop", "prop_door"):
            pts.append((R @ np.array(it["Pos"]) + t)[None])
    pts = np.vstack(pts) if pts else np.zeros((1, 3))
    lo, hi = pts.min(0) - 8, pts.max(0) + 8
    if cut is not None:
        hi[2] = min(hi[2], cut)
    mid = (lo + hi) / 2
    if view == "top":
        cv = Canvas(*size, (mid[0], mid[1], hi[2] + 500), (90, 90, 0),
                    ortho=min(size[0] / (hi[0] - lo[0]), size[1] / (hi[1] - lo[1])) * .95)
    elif view in ("iso", "iso2"):
        yaw = 45 if view == "iso" else 225
        R = rotation((40, yaw, 0))
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - mid
        c = corners @ R
        cv = Canvas(*size, mid - R[:, 0] * (np.ptp(c[:, 0]) + 100), (40, yaw, 0),
                    ortho=min(size[0] / np.ptp(c[:, 1]), size[1] / np.ptp(c[:, 2])) * .95)
    else:
        v = s.camera[:5] if view == "cam" else [float(x) for x in view.split(",")]
        cv = Canvas(*size, v[:3], (v[3], v[4], 0), fov=fov)
    tex, models, late = {}, {}, []

    def material(m, px=256):
        key = m if isinstance(m, str) else tuple(m)
        if key not in tex:
            t, kv = store.texture(m, px)
            mode = ("blend" if kv.get("$translucent") == "1" or "$alpha" in kv or "refract" in kv else
                    True if kv.get("$alphatest") == "1" else False)
            if t is None:
                name = m if isinstance(m, str) else (m or ["?"])[0]
                t = np.array([[[.6, .6, .6, 1]]]) if name.startswith("vwar/") else fallback(name)
            if t is None and not kv and missing is not None and "vwar/" not in str(key):
                missing.add(key if isinstance(key, str) else (key or ("a material with no name",))[0])
            tex[key] = t, mode
        return tex[key]
    for it, R, t in items:
        if isinstance(it, vscene.Mesh):
            g = vscene.unpack_mesh(it.blob)
            V = np.array(g.verts) @ R.T + t
            for f in g.faces:
                name = g.materials[f.slot - 1][0]
                if not tools and any(w in name for w in ("toolsclip", "nodraw")):
                    continue
                P = V[np.array(f.verts) - 1]
                if cut is not None and P[:, 2].mean() > cut:
                    continue
                tx, mode = material(name)
                # the editor's v axis points up, image rows go down
                job = (P, np.array(f.uvs) * [1, -1], [(0, k, k + 1) for k in range(1, len(P) - 1)], tx)
                late.append((job, mode)) if mode == "blend" else cv.draw(*job, alpha=mode)
            continue
        if it["key"] == "decal" and it.get("st_material"):
            w, h = it.get("st_width", 64) / 2, it.get("st_height", 64) / 2
            P = np.array([[-1, w, h], [-1, -w, h], [-1, -w, -h], [-1, w, -h]]) @ (R @ rotation(it["Angles"])).T + R @ np.array(it["Pos"]) + t
            if cut is None or P[:, 2].mean() < cut:
                late.append(((P, np.array([[0, 0], [1, 0], [1, 1], [0, 1.]]), [(0, 1, 2), (0, 2, 3)], material(it["st_material"])[0]), "decal"))
            continue
        model = assets.norm(it.get("st_model") or SCANNERS.get(it.get("st_scanner_type"), "") or DEFAULT_MODELS.get(it["key"], ""))
        if not model:
            continue
        M, pos = R @ rotation(it.get("Angles", (0, 0, 0))), R @ np.array(it["Pos"]) + t
        if cut is not None and pos[2] > cut:
            continue
        if open_doors and it["key"] == "prop_door":
            nums = lambda k: [float(x) for x in re.findall(r"-?[\d.]+(?:e-?\d+)?", it.get(k) or "0 0 0")]
            pos, M = pos + M @ np.array(nums("st_move_vector")), M @ rotation(nums("st_move_angle"))
        k = (model, it.get("st_door_skin_override", it.get("st_skin", 0)))
        if k not in models:
            try:
                models[k] = None if boxes else store.model_mesh(*k)
            except (KeyError, ValueError, struct_error):
                models[k] = None
        sc = it.get("Scale", 1)
        c = it.get("Color")
        tint = np.array([c["r"], c["g"], c["b"]]) / 255 if c else 1.0
        if models[k] is None:
            if missing is not None and model not in store:
                missing.add(model)
            lo_, hi_ = (store.model_info(model)[q] for q in ("mins", "maxs")) if model in store else (it.get("Mins", [-8] * 3), it.get("Maxs", [8] * 3))
            P, U, T = box_mesh(lo_, hi_)
            cv.draw(P * sc @ M.T + pos, U, T, fallback(model), two_sided=True)
            continue
        for mats, P, U, T in models[k]:
            tx, mode = material(tuple(mats), 128)
            job = (P * sc @ M.T + pos, U, T, tx)
            late.append((job, mode, tint)) if mode == "blend" else cv.draw(*job, alpha=mode, tint=tint)
    for job, mode, *tint in late:
        cv.draw(*job, alpha="blend", two_sided=mode == "decal", tint=tint[0] if tint else 1.0)
    if light:
        cv.light(lamps(s, items), sky=skylight(items))
    im = cv.image()
    if not np.isfinite(cv.z).any():
        print(f"warning: the picture for view {view} is empty; check --cut and the position")
    return im.resize((size[0] // ss, size[1] // ss), Image.BOX)


class Roof:
    """Height of the highest mesh face over every 8 x 8 square, to tell indoors from open sky."""
    def __init__(self, faces, cell=8):
        pts = []
        for P in faces:
            for k in range(1, len(P) - 1):
                a, b, c = P[0], P[k], P[k + 1]
                m = min(int(max(np.ptp(np.array([a, b, c])[:, :2], 0)) / (cell * .7)) + 1, 1500)
                i, j = np.meshgrid(np.arange(m + 1), np.arange(m + 1))
                q = i + j <= m
                pts.append(a + (b - a) * (i[q, None] / m) + (c - a) * (j[q, None] / m))
        X = np.vstack(pts) if pts else np.zeros((1, 3))
        self.cell, self.lo = cell, X[:, :2].min(0)
        ij = ((X[:, :2] - self.lo) / cell).astype(int)
        self.top = np.full(ij.max(0) + 1, -np.inf)
        np.maximum.at(self.top, tuple(ij.T), X[:, 2])

    def covered(self, P):
        ij = ((np.asarray(P)[:, :2] - self.lo) / self.cell).astype(int)
        ok = ((ij >= 0) & (ij < self.top.shape)).all(1)
        out = np.zeros(len(P), bool)
        out[ok] = self.top[tuple(ij[ok].T)] > np.asarray(P)[ok, 2] + 6
        return out


def skylight(items):
    env = [it for it, _, _ in items if not isinstance(it, vscene.Mesh) and it["key"] == "environment_light"]
    if not env:
        return None
    faces = []
    for it, R, t in items:
        if isinstance(it, vscene.Mesh):
            g = vscene.unpack_mesh(it.blob)
            V = np.array(g.verts) @ R.T + t
            faces += [V[np.array(f.verts) - 1] for f in g.faces if "tools" not in g.materials[f.slot - 1][0]]
    c = env[0].get("st_sun_color") or env[0].get("st_ambient_color") or {"r": 255, "g": 255, "b": 255}
    rgb = np.array([c["r"], c["g"], c["b"]], float)
    return Roof(faces), rgb / max(rgb.max(), 1) * .45


def lamps(s, items=None):
    """Lights in world space. Missing values are guesses: the editor does not save its defaults."""
    out = []
    for it, R, t in items or placements(s):
        if isinstance(it, vscene.Mesh) or it["key"] not in ("point_light", "spot_light"):
            continue
        c = it.get("st_color") or {"r": 255, "g": 255, "b": 255}
        spot = it["key"] == "spot_light"
        way = (R @ rotation(it["Angles"]))[:, 0] if spot else None
        out.append((R @ np.array(it["Pos"]) + t, way, math.cos(math.radians(min(it.get("st_penumbra_end", 60), 89))),
                    it.get("st_radius", 300), it.get("st_brightness", 100), np.array([c["r"], c["g"], c["b"]]) / 255))
    return out


def model_picture(store, model, yaw, skin=0, size=(300, 240)):
    """yaw 180 looks along -x, so it shows the +x side."""
    parts = store.model_mesh(model, skin)
    R = rotation((12, yaw, 0))
    P = np.vstack([P[np.unique(T)] for _, P, _, T in parts])
    c = P @ R
    mid = R @ ((c.max(0) + c.min(0)) / 2)
    cv = Canvas(size[0] * 2, size[1] * 2, mid - R[:, 0] * 5000, (12, yaw, 0),
                ortho=2 * .92 * min(size[0] / max(np.ptp(c[:, 1]), 1), size[1] / max(np.ptp(c[:, 2]), 1)))
    cv.rgb[:] = (.2, .22, .25)
    late = []
    for mats, P, U, T in parts:
        t, kv = store.texture(mats, 256)
        job = (P, U, T, fallback((mats or ["?"])[0]) if t is None else t)
        if kv.get("$translucent") == "1":
            late.append(job)
        else:
            cv.draw(*job, alpha=kv.get("$alphatest") == "1")
    for j in late:
        cv.draw(*j, alpha="blend")
    return cv.image().resize(size, Image.BOX)


def model_sheet(store, models, out):
    rows = []
    for m in models:
        m = assets.norm(m)
        m = m if m in store else "models/" + m
        if m not in store:
            raise SystemExit(f"{m} is not in the packs; close matches: {store.close_matches(m)}")
        i = store.model_info(m)
        row = [("from " + n, model_picture(store, m, y)) for n, y in (("+x", 180), ("+y", 270), ("-x", 0), ("-y", 90))]
        row += [(f"skin {k}", model_picture(store, m, 215, k)) for k in range(1, min(i["skins"], 7))]
        rows.append((f"{m}   mins {i['mins']}  maxs {i['maxs']}  skins {i['skins']}", row))
    im = Image.new("RGB", (300 * max(len(r) for _, r in rows), 262 * len(rows)), (24, 24, 24))
    d = ImageDraw.Draw(im)
    for y, (title, row) in enumerate(rows):
        d.text((6, 262 * y + 5), title, fill=(150, 210, 255))
        for x, (name, pic) in enumerate(row):
            im.paste(pic, (300 * x, 262 * y + 20))
            d.text((300 * x + 6, 262 * y + 24), name, fill=(255, 255, 120))
    im.save(out)


def sheet(pictures, columns=3, width=640):
    """[(label, image)] tiled into one image."""
    if len(pictures) == 1:
        return pictures[0][1]
    h = round(width * pictures[0][1].height / pictures[0][1].width)
    cols = min(columns, len(pictures))
    im = Image.new("RGB", (cols * width, -(-len(pictures) // cols) * h))
    d = ImageDraw.Draw(im)
    for k, (label, pic) in enumerate(pictures):
        x, y = k % cols * width, k // cols * h
        im.paste(pic.resize((width, h), Image.LANCZOS), (x, y))
        d.rectangle((x, y, x + 8 + 6 * len(label), y + 14), fill=(0, 0, 0))
        d.text((x + 4, y + 2), label, fill=(255, 255, 120))
    return im


def one_view(job):
    missing = set()
    return render(*job, missing=missing), missing


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", nargs="?")
    ap.add_argument("--packs", nargs="*", default=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packs")])
    ap.add_argument("--view", nargs="+", default=["iso"])
    ap.add_argument("--cut", type=float)
    ap.add_argument("--fov", type=float, default=75)
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--light", action="store_true")
    ap.add_argument("--box", action="store_true")
    ap.add_argument("--tools", action="store_true", help="also draw clip and nodraw faces")
    ap.add_argument("--size", default="1280x720", metavar="WIDTHxHEIGHT")
    ap.add_argument("--model", nargs="+")
    ap.add_argument("--out", default="preview.png")
    argv = [x for t in (sys.argv[1:] if argv is None else argv) for x in (("--view", t[7:]) if t.startswith("--view=") else (t,))]
    a = ap.parse_args(["=" + t if re.match(r"-[\d.]+,", t) else t for t in argv])       # views may start with a minus
    own = re.sub(r"\.vscene\.dat$", ".gma", a.scene or "")
    store = assets.Store(([own] if a.scene and own != a.scene and os.path.exists(own) else []) + a.packs)
    if a.model:
        model_sheet(store, a.model, a.out)
    else:
        if not a.scene:
            ap.error("give a scene, or --model")
        s, missing = vscene.loads(open(a.scene, "rb").read()), set()
        if not re.fullmatch(r"\d+(x\d+)?", a.size):
            ap.error("--size is WIDTHxHEIGHT, such as 1280x720")
        size = tuple(map(int, a.size.split("x"))) if "x" in a.size else (int(a.size), int(a.size) * 9 // 16)
        jobs = [(s, store, v.lstrip("="), size, a.cut, a.box, a.fov, a.tools, a.open, a.light) for v in a.view]
        if len(jobs) > 1:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(min(len(jobs), os.cpu_count() or 1, 6)) as ex:
                done = list(ex.map(one_view, jobs))
        else:
            done = [one_view(j) for j in jobs]
        sheet([(v.lstrip("="), pic) for v, (pic, _) in zip(a.view, done)]).save(a.out)
        missing = set().union(*(m for _, m in done))
        if missing:
            print("not in the packs, drawn as flat colours or boxes:\n  " + "\n  ".join(sorted(map(str, missing))[:20]))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
