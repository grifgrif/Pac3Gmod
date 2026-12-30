#!/usr/bin/env python3
"""Rebuild ../catalog from the packs and reference scenes: lists plus picture sheets.

  python make_catalog.py ../packs --scenes ../references --out ../catalog
"""
import argparse, collections, glob, json, os, struct

from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

import assets, vscene
from preview import Canvas, fallback, rotation

ap = argparse.ArgumentParser()
ap.add_argument("packs", nargs="+")
ap.add_argument("--scenes", default="../references")
ap.add_argument("--out", default="../catalog")
a = ap.parse_args()
os.makedirs(a.out + "/sheets", exist_ok=True)
st = assets.Store(a.packs)

props, faces, scales, used = {}, collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.Counter()
place, sounds_used, decals = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), {}
for f in sorted(glob.glob(a.scenes + "/**/*.vscene.dat", recursive=True)):
    s = vscene.loads(open(f, "rb").read())
    for m in s.meshes:
        g = vscene.unpack_mesh(m.blob)
        for mat, sp in g.materials:
            props.setdefault(assets.norm(mat), sp)
        for q in g.faces:
            mat = assets.norm(g.materials[q.slot - 1][0])
            P = [np.array(g.verts[i - 1]) for i in q.verts[:3]]
            n = -np.cross(P[1] - P[0], P[2] - P[0])
            n = n / max(np.linalg.norm(n), 1e-9)
            faces[mat]["floor" if n[2] > .7 else "ceiling" if n[2] < -.7 else "wall"] += 1
            scales[mat][round((q.scale or (1, 1))[1], 2)] += 1
    for e in (json.loads(s.entities) or {}).values():
        if e.get("st_model"):
            place[assets.norm(e["st_model"])][e["key"]] += 1
        if e["key"] == "decal" and e.get("st_material"):
            d = decals.setdefault(assets.norm(e["st_material"]), [])
            if "st_width" in e and "st_height" in e:
                d[:] = [round(e["st_width"], 1), round(e["st_height"], 1)]
        for k, v in e.items():
            if "sound" in k and isinstance(v, str) and v:
                sounds_used[assets.norm(v)][e["key"] + "." + k] += 1

models, model_mats = {}, set()
fronts = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fronts.json")))
for p in st:
    if p.endswith(".mdl"):
        models[p] = {**st.model_info(p), "pack": st.pack_of[p], "used_as": dict(place[p])}
        lo, hi = models[p]["mins"], models[p]["maxs"]
        del models[p]["hull_mins"], models[p]["hull_maxs"]
        note = fronts.get(p, {"front": "not looked at yet", "what": ""})
        models[p] = {"what": note["what"], "front": note["front"], **models[p], **({"skin_notes": note["skins"]} if "skins" in note else {})}
        models[p]["mb"] = round(sum(st.index[q][2] for q in st.model_files(p)) / 1e6, 1)
        off = [round((x + y) / 2, 1) for x, y in zip(lo[:2], hi[:2])]
        if max(map(abs, off)) > 4:
            models[p]["origin_off_centre_by"] = off
        models[p]["size"] = [round(y - x, 1) for x, y in zip(lo, hi)]
        model_mats |= {c for q in st.model_materials(p) for c in q}
materials = {}
for p in list(st) + ["materials/" + m + ".vmt" for m in props if m.startswith("vwar/")]:
    if not p.endswith(".vmt"):
        continue
    m = p[10:-4]
    if m in model_mats and m not in props and m not in decals:
        continue
    kv = st.vmt(p) if p in st else {}
    e = {"surfaceprop": props.get(m) or kv.get("$surfaceprop"), "pack": st.pack_of.get(p, "built into the editor"),
         "used_on": dict(faces[m]), "usual_scale": scales[m].most_common(1)[0][0] if scales[m] else None}
    if m in decals:
        e["decal"], e["decal_size"] = True, decals[m] or None
    tex = "materials/" + assets.norm(kv.get("$basetexture", "")).removesuffix(".vtf") + ".vtf"
    if tex in st:
        w, h = struct.unpack_from("<HH", st.read(tex), 16)
        e["pixels"], e["mb"] = [w, h], round(sum(st.index[q][2] for q in st.material_files(m)) / 1e6, 1)
    if kv.get("$translucent") == "1" or kv.get("$alphatest") == "1":
        e["see_through"] = True
    materials[m] = {k: v for k, v in e.items() if v not in (None, {})}
for m in decals:
    if m.endswith(".png") and "materials/" + m in st:
        materials[m] = {"decal_size": decals[m], "pack": st.pack_of["materials/" + m]}
sounds = {p[6:]: {"pack": st.pack_of[p], "used_as": dict(sounds_used[p[6:]])} for p in st if p.startswith("sound/")}


def dump(name, obj):
    with open(f"{a.out}/{name}.json", "w") as f:
        f.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(obj.items())) + "\n}\n")


dump("models", models)
dump("materials", materials)
dump("sounds", sounds)


def sheets(kind, items, draw, cols=6, rows=5, w=250, h=230):
    n = cols * rows
    jobs = [(kind, s // n + 1, items[s:s + n], draw, cols, rows, w, h) for s in range(0, len(items), n)]
    if os.name == "nt":                 # this script cannot be split into processes on Windows
        list(map(one_sheet, jobs))
        return
    with ProcessPoolExecutor(min(os.cpu_count() or 1, 6)) as ex:
        list(ex.map(one_sheet, jobs))


def one_sheet(job):
    kind, number, items, draw, cols, rows, w, h = job
    im = Image.new("RGB", (cols * w, rows * h), (24, 24, 24))
    d = ImageDraw.Draw(im)
    for k, name in enumerate(items):
        x, y = k % cols * w, k // cols * h
        im.paste(draw(name).resize((w - 10, h - 52)), (x + 5, y + 4))
        lines, rest = [], name
        while rest:
            lines.append(rest[:40])
            rest = rest[40:]
        size = models[name]["size"] if name in models else None
        for q, text in enumerate(lines[:3] + ([("%g x %g x %g, front %s" % (*size, models[name]["front"]))] if size and len(lines) < 4 else [])):
            d.text((x + 6, y + h - 47 + q * 11), text, fill=(150, 210, 255) if size and q == len(lines[:3]) else (235, 235, 235))
    im.save(f"{a.out}/sheets/{kind}_{number:02d}.jpg", quality=82)


def draw_model(p):
    i = models[p]
    lo, hi = np.array(i["mins"]), np.array(i["maxs"])
    ang = (22, {"+y": 235, "-x": 35, "-y": 55}.get(i["front"], 215), 0)       # seen from its front
    mid, R = (lo + hi) / 2, rotation(ang)
    try:
        parts = st.model_mesh(p)
    except Exception as e:
        print("cannot draw", p, repr(e))
        return Image.new("RGB", (240, 178))
    pts = np.vstack([P[np.unique(T)] for _, P, _, T in parts])
    c = (pts - mid) @ R
    ext = max(np.ptp(c[:, 1]) / 1.35, np.ptp(c[:, 2]), 1)
    off = (c.max(0) + c.min(0)) / 2
    cv = Canvas(480, 356, mid + R @ off - R[:, 0] * 5000, ang, ortho=356 / ext * .92)
    cv.rgb[:] = (.2, .22, .25)
    late = []
    for mats, P, U, T in parts:
        t, kv = st.texture(mats, 256)
        mode = "blend" if kv.get("$translucent") == "1" else kv.get("$alphatest") == "1"
        job = (P, U, T, fallback((mats or ["?"])[0]) if t is None else t)
        late.append(job) if mode == "blend" else cv.draw(*job, alpha=mode)
    for j in late:
        cv.draw(*j, alpha="blend")
    im = cv.image()
    d, o = ImageDraw.Draw(im), np.array([40, 300])       # red = +x, green = +y, blue = +z
    for ax, col in zip(np.eye(3), ((255, 80, 80), (90, 230, 90), (110, 160, 255))):
        q = ax @ R
        d.line([*o, *(o + [-q[1] * 36, -q[2] * 36])], fill=col, width=4)
    return im


def draw_material(m):
    t, _ = st.texture(m, 256)
    if t is None:
        return Image.new("RGB", (240, 178), (150, 150, 150) if "reflectivity" in m else (110, 40, 40))
    rgb = t[..., :3] * t[..., 3:] + .25 * (1 - t[..., 3:]) if materials[m].get("see_through") or m.endswith("png") else t[..., :3]
    im = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype("u1"))
    im.thumbnail((240, 178)) if max(im.size) > 178 else None
    bg = Image.new("RGB", (240, 178), (24, 24, 24))
    bg.paste(im, ((240 - im.width) // 2, (178 - im.height) // 2))
    return bg


for old in glob.glob(a.out + "/sheets/*.jpg"):
    os.remove(old)
sheets("models", sorted(models), draw_model)
sheets("materials", sorted(m for m in materials if not m.startswith("vwar/")), draw_material)
print(len(models), "models,", len(materials), "materials,", len(sounds), "sounds")
