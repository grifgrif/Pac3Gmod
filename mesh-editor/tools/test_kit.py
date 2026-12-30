#!/usr/bin/env python3
"""Checks the builder without needing any pack. Run: python test_kit.py"""
import json, os, tempfile
import numpy as np
from PIL import Image
import gma, vscene
from kit import CLIP, DEV, Build, out
from preview import rotation


def normal(g, f):
    P = [np.array(g.verts[i - 1]) for i in f.verts]
    n = -sum(np.cross(P[k] - P[0], P[k + 1] - P[0]) for k in range(1, len(P) - 1))
    return n / np.linalg.norm(n), P


b = Build("kit_test")
m = b.mesh().box((0, 0, 0), (64, 32, 16), DEV).cylinder((200, 0, 0), 20, 50, DEV)
m.stairs((400, 0, 0), "east", 96, 64, 8, DEV)
m.wall((0, 300, 0), (100, 400, 0), 128, DEV, openings=[(30, 48, 104), (90, 40, 30, 50)])
b.add(m)
g = b.meshes[-1][1]
# solid shapes are closed and face outwards: the signed volume is what it should be
vol = sum(normal(g, f)[1][0] @ -np.cross(p, q) for f in g.faces for P in [normal(g, f)[1]]
          for p, q in [(P[k] - P[0], P[k + 1] - P[0]) for k in range(1, len(P) - 1)]) / 6
want = 64 * 32 * 16 + 8 * 400 * np.sin(2 * np.pi / 16) * 50 + 96 * 12 * 8 * sum(range(1, 9))
# (a wall has no underside, so it only adds up when it stands at z = 0)
want += 8 * (100 * 2 ** .5 * 128 - 48 * 104 - 40 * 30)
assert abs(vol - want) < 1, (vol, want)
for f in g.faces:
    n, P = normal(g, f)
    U, V = np.array(f.axis_u), np.array(f.axis_v)
    assert np.allclose(np.cross(U, n), V, atol=1e-6)
    R = rotation(f.angle)
    assert np.allclose(R[:, 0], U, atol=1e-6) and np.allclose(R[:, 2], V, atol=1e-6), (n, f.angle)
# same angles as the editor writes (measured on real scenes)
real = {(0, 0, 1): (0, 180, 90), (0, 0, -1): (0, 0, -90), (0, 1, 0): (0, 0, 0), (-1, 0, 0): (0, 90, 0), (1, 0, 0): (0, -90, 0)}
for f in g.faces:
    k = tuple(int(x) for x in np.round(normal(g, f)[0], 6)) if abs(normal(g, f)[0]).max() > .99999 else None
    if k in real:
        assert np.allclose(rotation(f.angle), rotation(real[k]), atol=1e-6), (k, f.angle)

# bars and pipes face outwards at any slope
for a, c in (((0, 0, 0), (100, 0, 0)), ((0, 0, 0), (0, 0, 90)), ((5, 5, 5), (50, 80, -30))):
    k = b.mesh().beam(a, c, 4, DEV, height=6)
    k.pipe(np.add(a, 500), np.add(c, 500), 5, DEV)
    G = k.geometry(lambda m: "metal")
    for f in G.faces:
        n, P = normal(G, f)
        P = np.array(P)
        axis = (np.array(a) + c) / 2 + (500 if P.min() > 400 else 0)
        assert n @ (P.mean(0) - axis) > 0
# rooms that share a wall never cover the same place twice
c = Build("two_rooms")
c.room((0, 0, 0), (100, 100, 128), DEV, DEV, DEV, doors=[("east", 50, 48, 128)])
c.room((108, 0, 0), (208, 100, 128), CLIP, CLIP, CLIP, sides="nse")
from check_build import World, flicker
from assets import Store
s = c.save(tempfile.mkdtemp())
w = World(s, Store([]))
w.faces = [(P, n, m.replace("toolsclip", "other"), x) for P, n, m, x in w.faces]
assert not flicker(w), flicker(w)

# run the airlock and the timed door with a random player; assume 4 s for a door to close
import heapq, random
def simulate(b, calls, close=4):
    ents = [dict(e) for e in b.entities.values()]
    by, on = {}, {}
    for i, e in enumerate(ents):
        by.setdefault(e.get("st_targetname"), []).append(i)
        on[i] = e.get("st_start_enabled", True)
    doors = {e["st_targetname"]: (e.get("st_start_open", False), -99) for e in ents if e["key"] == "prop_door"}
    q, k, log = [(t, n, "Trigger", target) for n, (t, target) in enumerate(calls)], len(calls), []
    heapq.heapify(q)
    while q:
        t, _, inp, target = heapq.heappop(q)
        if target in doors:
            doors[target] = (inp == "SetDoorOpen", t)
            log.append((t, sorted(d for d, (o, since) in doors.items() if o or t - since < close)))
            continue
        for i in by.get(target, []):
            if inp in ("Enable", "Disable"):
                on[i] = inp == "Enable"
            elif on[i]:
                for o in ents[i]["outputs"]:
                    k += 1
                    heapq.heappush(q, (t + o.get("delay", 0), k, o["input"], o["target"]))
    return log, doors
for start in (None, "a", "b"):
    c = Build("lock")
    for d in "ab":
        c.door("models/x.mdl", (0, 0, 0), name=d)
    t = c.airlock("lock", "a", "b", start_open=start)
    rng = random.Random(1)
    for _ in range(200):
        calls, at = [], 0
        for _ in range(12):
            at += rng.random() * 9
            calls.append((at, t))
        log, _ = simulate(c, calls)
        assert all(len(o) < 2 for _, o in log), log
        assert {"a", "b"} == {d for _, o in log for d in o}
c = Build("cycle")
c.door("models/x.mdl", (0, 0, 0), name="a")
n = c.door_cycle("a", 5)
log, d = simulate(c, [(0, n), (4, n), (7, n)])
assert [t for t, _ in log] == [0, 5, 7, 12] and not d["a"][0], log
wide = b.texture("kit_test/wide", Image.new("RGB", (900, 200), (9, 99, 200)))
v = b.store.read(f"materials/{wide}.vtf")
assert (v[16:20], v[56], len(v)) == (b"\0\4\0\1", 11, 208 + sum(max(1, (1024 >> k) + 3 >> 2) * max(1, (256 >> k) + 3 >> 2) * 8 for k in range(11)))

# a framed window: nothing in one plane with the wall, frame and pane inside the opening's edge
c = Build("frame")
c.room((0, 0, 0), (200, 200, 128), DEV, DEV, DEV, windows=[("south", 100, 80, 40, 44)])
c.window((100, -4, 0), "x", 80, 40, 44, CLIP, "x/frame")
w = World(c.save(tempfile.mkdtemp(), allow_missing=True), Store([]))
assert not flicker(w), flicker(w)
assert any(m == "x/frame" for _, _, m, _ in w.faces)

b.room((0, 0, 500), (256, 256, 628), DEV, DEV, DEV, doors=[("south", 128, 48, 104)], windows=[("east", 128, 64, 48, 40)])
sign = b.texture("kit_test/sign", Image.new("RGBA", (64, 64), (255, 0, 0, 128)), decal=True)
with b.prefab() as p:
    b.point_light((0, 0, -10))
b.place(p, (128, 128, 628))
with b.group():
    b.decal(sign, (128, 0, 560), "north")
b.relay("r", (0, 0, 0), [out("r", "Disable")])
with tempfile.TemporaryDirectory() as d:
    b.save(d)
    path = os.path.join(d, "kit_test.vscene.dat")
    s, problems = vscene.check(path, os.path.join(d, "kit_test.gma"))
    assert not problems, problems
    assert len(gma.read(open(os.path.join(d, "kit_test.gma"), "rb").read())) == 2
    before = open(path, "rb").read()
    c = Build.load(path)
    c.store.extra = b.store.extra
    c.save(d)
    after = vscene.loads(open(path, "rb").read())
    old = vscene.loads(before)
    assert (after.meshes, after.groups, json.loads(after.entities)) == (old.meshes, old.groups, json.loads(old.entities))
print("kit OK")
