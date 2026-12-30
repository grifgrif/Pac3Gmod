#!/usr/bin/env python3
"""Turn a Y-up OBJ into a content pack (.gma) and scenes (.vscene.dat) for the mesh editor.

  python3 build.py teapot/teapot.obj --name teapot --width 32 --out teapot/

Needs: pip install numpy scipy pillow srctools
"""
import argparse, hashlib, io, math, os, re, zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull
from srctools.vtf import VTF, ImageFormats

import gma, srcmodel, vscene
from check_phy import check as check_phy


def load_obj(path):
    v, vt, vn, seen, out, tris = [], [], [], {}, [], []
    for line in open(path):
        w = line.split()
        if not w:
            continue
        if w[0] in ("v", "vt", "vn"):
            {"v": v, "vt": vt, "vn": vn}[w[0]].append([float(x) for x in w[1:3 if w[0] == "vt" else 4]])
        elif w[0] == "f":
            ids = []
            for c in w[1:]:
                parts = c.split("/")
                if len(parts) != 3 or not all(parts):
                    raise SystemExit("every face corner needs v/vt/vn; re-export the OBJ with UVs and normals")
                key = tuple(int(x) - 1 if int(x) > 0 else int(x) + len(a) for x, a in zip(parts, (v, vt, vn)))
                if key not in seen:
                    seen[key] = len(out)
                    out.append(v[key[0]] + vt[key[1]] + vn[key[2]])
                ids.append(seen[key])
            tris += [(ids[0], ids[k], ids[k + 1]) for k in range(1, len(ids) - 1)]
    a = np.array(out)
    zup = lambda m: np.stack([m[:, 0], -m[:, 2], m[:, 1]], 1)
    return zup(a[:, :3]), a[:, 3:5] * [1, -1] + [0, 1], zup(a[:, 5:]), np.array(tris)


def texture():
    """Glazed checker: makes the UVs, and any mistake in them, easy to see."""
    im = Image.new("RGB", (512, 512), (226, 232, 238))
    d = ImageDraw.Draw(im)
    for y in range(8):
        for x in range(8):
            if (x + y) % 2:
                d.rectangle((x * 64, y * 64, x * 64 + 63, y * 64 + 63), fill=(38, 112, 168))
    d.rectangle((0, 0, 511, 9), fill=(232, 142, 48))
    vtf = VTF(512, 512, version=(7, 2), fmt=ImageFormats.DXT1)
    vtf.get().copy_from(im.convert("RGBA").tobytes())
    vtf.compute_mipmaps()
    f = io.BytesIO()
    vtf.save(f)
    # srctools leaves DXT1 mips below 4x4 black and drops the 1x1 one. Mips are stored smallest
    # first after the 80-byte header and 128-byte thumbnail: reuse the 4x4 block for both.
    b = bytearray(f.getvalue())
    if b[56] != 9 or len(b) != 174976:
        raise SystemExit("srctools changed its VTF output; check the small mips by hand")
    b[56] = 10
    b[208:216] = b[216:224] * 2
    return bytes(b)


def hull_of(pos, directions=160, weld=0.012, flat=0.012):
    """A light convex hull: the extreme points along evenly spread directions. Points closer than
    `weld` of the size are merged, and the lowest `flat` of the height is levelled so it stands."""
    size = np.ptp(pos, axis=0)
    pos = pos.copy()
    low = pos[:, 2] < pos[:, 2].min() + flat * size[2]
    pos[low, 2] = pos[:, 2].min()
    k = np.arange(directions) + .5
    z, th = 1 - 2 * k / directions, math.pi * (1 + 5 ** .5) * k
    r = np.sqrt(1 - z * z)
    dirs = np.vstack([np.stack([r * np.cos(th), r * np.sin(th), z], 1), np.eye(3), -np.eye(3)])
    ring = np.stack([np.cos(th), np.sin(th)], 1)[:24]
    base = pos[low][np.argmax(pos[low][:, :2] @ ring.T, 0)]
    cand = np.vstack([pos[np.argmax(pos @ dirs[-6:].T, 0)], base, pos[np.argmax(pos @ dirs.T, 0)]])
    pts = []
    for p in cand:                       # the six extremes come first, so bounds stay exact
        if all(np.linalg.norm(p - q) > weld * size.max() for q in pts):
            pts.append(p)
    pts = np.array(pts)
    h = ConvexHull(pts)
    keep = {old: new for new, old in enumerate(h.vertices)}
    P, tris = pts[h.vertices], []
    for s, eq in zip(h.simplices, h.equations):
        a, b, c = (keep[i] for i in s)
        tris.append((a, b, c) if np.cross(P[b] - P[a], P[c] - P[a]) @ eq[:3] > 0 else (a, c, b))
    return P, tris


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obj")
    ap.add_argument("--name", required=True)
    ap.add_argument("--width", type=float, default=32.0, help="longest horizontal side, in Source units")
    ap.add_argument("--mass", type=float, default=5)
    ap.add_argument("--surfaceprop", default="metal")
    ap.add_argument("--settings-from", help="copy the lighting/spawn settings of this .vscene.dat")
    ap.add_argument("--out", required=True)
    o = ap.parse_args()
    name = o.name.lower()
    if not re.fullmatch(r"[a-z0-9_-]{1,29}", name):
        raise SystemExit("--name: use 1 to 29 letters, digits, - or _")
    settings = vscene.loads(open(o.settings_from, "rb").read()).settings if o.settings_from else b"[]"

    pos, uv, nrm, tris = load_obj(o.obj)
    size = np.ptp(pos[:, :2], axis=0).max()
    pos = (pos - [*(pos[:, :2].min(0) + pos[:, :2].max(0)) / 2, pos[:, 2].min()]) * o.width / size
    length = np.linalg.norm(nrm, axis=1, keepdims=True)
    if not (length > 1e-6).all():
        raise SystemExit("the OBJ has zero-length normals; recalculate them and export again")
    nrm /= length
    area = np.linalg.norm(np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]]), axis=1)
    tris = tris[area > 1e-7]
    if len(pos) > 65535 or len(tris) * 3 > 65535 * 2:
        raise SystemExit("mesh too big for one strip group; decimate it first")
    tan = srcmodel.tangents(pos, nrm, uv, tris)
    if not all(np.isfinite(x).all() for x in (pos, nrm, uv, tan)):
        raise SystemExit("the OBJ contains invalid numbers")
    mins, maxs = (np.float32(x).tolist() for x in (pos.min(0), pos.max(0)))

    chk = zlib.crc32(pos.astype("<f4").tobytes() + tris.astype("<u4").tobytes()) & 0x7FFFFFFF
    base, tex = f"models/{name}/{name}", f"models/{name}/{name}"
    files = {
        base + ".mdl": srcmodel.mdl(chk, f"{name}\\{name}.mdl", mins, maxs, len(pos), name,
                                    f"models\\{name}\\", o.surfaceprop, o.mass),
        base + ".vvd": srcmodel.vvd(chk, pos, nrm, uv, tan),
        # Source wants clockwise triangles, OBJ is counter-clockwise
        base + ".dx90.vtx": srcmodel.vtx(chk, np.arange(len(pos)), tris[:, ::-1].ravel()),
        base + ".phy": srcmodel.phy(chk, *hull_of(pos), name, o.mass, o.surfaceprop),
        f"materials/{tex}.vtf": texture(),
        f"materials/{tex}.vmt": (f'"VertexLitGeneric"\n{{\n\t"$basetexture" "{tex}"\n\t"$model" 1\n'
                                 '\t"$phong" "1"\n\t"$phongexponent" "30"\n\t"$phongboost" "1"\n'
                                 '\t"$phongfresnelranges" "[0.2 0.6 1]"\n}\n').encode(),
    }
    st = check_phy(files[base + ".phy"])
    if not st["outward"] == st["pierce_hits"] == st["tris"] or st["closed"] != st["edges"] or st["convex_err"] > .01:
        raise SystemExit(f"collision hull failed its check: {st}")

    os.makedirs(o.out, exist_ok=True)

    def save(fn, data):
        open(os.path.join(o.out, fn), "wb").write(data)
        print(f"{fn}: {len(data)} bytes")
    save(name + ".gma", gma.write(files, "CNLIB GMA", "mesh editor import"))

    def scene(sname, ents, eye, target):
        d = np.subtract(target, eye)
        cam = (*eye, math.degrees(math.atan2(-d[2], math.hypot(d[0], d[1]))), math.degrees(math.atan2(d[1], d[0])), 0)
        light = hashlib.sha256(vscene.compact(ents)).hexdigest()
        save(sname + ".vscene.dat", vscene.dumps(vscene.Scene(
            sname, vscene.content_block(files), light_hash=light, camera=cam, settings=settings, entities=vscene.compact(ents))))
    P = lambda *a, **k: vscene.prop(base + ".mdl", mins, maxs, *a, **k)
    w = o.width
    scene(name, {"100001": P((0, 0, 0), targetname=name)}, (-1.6 * w, -1.6 * w, 1.4 * w), (0, 0, maxs[2] / 2))
    scene(name + "-tools", {
        "100001": P((0, 0, 0), targetname=name + "_origin"),
        "100002": P((0, 2 * w, 0), (0, 90, 0), name + "_yaw90"),
        "100003": P((0, -2 * w, 0), (0, -45, 0), name + "_yaw-45"),
        "100004": P((2 * w, 0, w), (30, 0, 0), name + "_pitch30"),
        "100005": P((2 * w, 2 * w, w), (0, 0, 180), name + "_upside_down"),
    }, (-3 * w, -2 * w, 3 * w), (w, w / 2, w / 3))


if __name__ == "__main__":
    main()
