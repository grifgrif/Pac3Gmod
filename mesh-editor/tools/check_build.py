#!/usr/bin/env python3
"""Looks for mistakes in a finished scene that are easy to miss in pictures.

  python check_build.py builds/x.vscene.dat --packs packs --walk 192,30,0 --to office=500,100,0 lab=60,400,0

Always: flickering surfaces, scanners and signs off their wall, props and buttons that touch nothing, props
sunk into floors and walls or into each other, doors that hit something, indoor places no light reaches.
With --walk: which points a player can walk to from there (all doors open); without --to it lists the largest
roofed areas that cannot be reached. Judge each line yourself: some things are sunk on purpose.
It cannot see: props facing the wrong way, signs behind furniture, missing or one-sided faces, stretched
textures, narrow passages, open sliding doors showing through a thin wall, or faults in your logic. Look at pictures for those.
"""
import argparse, collections, itertools, math, os, re

import numpy as np

import assets, vscene
from preview import DEFAULT_MODELS, SCANNERS, Roof, lamps, placements, rotation


def clip(poly, other):
    """Overlap of two convex polygons, both counter-clockwise."""
    for a, b in zip(other, np.roll(other, -1, 0)):
        e, out = b - a, []
        side = lambda p: e[0] * (p[1] - a[1]) - e[1] * (p[0] - a[0])
        for p, q in zip(poly, poly[1:] + poly[:1]):
            s, t = side(p), side(q)
            if s >= 0:
                out.append(p)
            if s * t < 0:
                out.append(p + (q - p) * s / (s - t))
        poly = out
        if len(poly) < 3:
            return []
    return poly


def area(p):
    p = np.asarray(p)
    return abs((p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1)).sum()) / 2 if len(p) > 2 else 0


class World:
    def __init__(self, s, store):
        self.faces, self.ents, self.missing = [], [], set()         # faces: (points, normal, material, solid)
        self.items = placements(s)
        for it, R, t in self.items:
            if isinstance(it, vscene.Mesh):
                g = vscene.unpack_mesh(it.blob)
                V = np.array(g.verts) @ R.T + t
                for f in g.faces:
                    P = V[np.array(f.verts) - 1]
                    n = -sum(np.cross(P[k] - P[0], P[k + 1] - P[0]) for k in range(1, len(P) - 1))
                    if np.linalg.norm(n) > 1e-3:
                        self.faces.append((P, n / np.linalg.norm(n), g.materials[f.slot - 1][0], b"collisions" in it.data))
            else:
                M, p = R @ rotation(it["Angles"]), R @ np.array(it["Pos"]) + t
                m = assets.norm(it.get("st_model") or SCANNERS.get(it.get("st_scanner_type"), "") or DEFAULT_MODELS.get(it["key"], ""))
                V = T = None
                if m in store:
                    parts = store.model_mesh(m)
                    V = np.vstack([q for _, q, _, _ in parts]) * it.get("Scale", 1)
                    k, T = 0, []
                    for _, q, _, tri in parts:
                        T.append(tri + k)
                        k += len(q)
                    T = np.vstack(T)
                    V = V @ M.T + p
                elif m:
                    self.missing.add(m)
                self.ents.append((it, M, p, V, T))
        self.lamps = lamps(s, self.items)


def label(e, p):
    name = e.get("st_model") or e.get("st_material") or e.get("st_targetname") or ""
    return f"{e['key']} {name.split('/')[-1]} at ({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f})"


def flicker(w):
    planes = collections.defaultdict(list)
    for P, n, mat, _ in w.faces:
        if "nodraw" in mat or "toolsclip" in mat:
            continue
        d = float(P[0] @ n)
        planes[tuple(np.round(n, 2) + 0.)].append((round(d, 2), P, n, mat))
    out = []
    for fs in planes.values():
        fs.sort(key=lambda f: f[0])
        for i, (d, P, n, mat) in enumerate(fs):
            u = np.cross(n, (0, 0, 1)) if abs(n[2]) < .9 else np.array([1., 0, 0])
            u /= np.linalg.norm(u)
            v = np.cross(n, u)
            two = lambda q: np.stack([q @ u, q @ v], 1)[::-1]
            for d2, Q, _, mat2 in fs[i + 1:]:
                if d2 - d > .05:
                    break
                if mat2 == mat or (P.min(0) > Q.max(0) - .1).any() and (P.max(0) - P.min(0) > .1)[P.min(0) > Q.max(0) - .1].any():
                    continue
                o = clip(list(two(P)), two(Q))
                if area(o) > 16:
                    c = np.mean(o, 0)
                    q = u * c[0] + v * c[1] + n * d
                    out.append((area(o), f"flicker: {mat} and {mat2} share {area(o):.0f} square units around ({q[0]:.0f}, {q[1]:.0f}, {q[2]:.0f})"))
    return [t for _, t in sorted(out, reverse=True)]


def inside(P, n, p):
    e = np.roll(P, -1, 0) - P
    return (np.cross(e, p - P) @ -n > -1e-3).all()


def mounted(w):
    out = []
    for e, M, p, V, T in w.ents:
        if e["key"] not in ("vkeycard_scanner", "decal"):
            continue
        f = M[:, 0] * (-1 if e["key"] == "decal" else 1)
        best = min((abs((p - P[0]) @ n) for P, n, _, _ in w.faces if n @ f > .8 and inside(P, n, p)), default=None)
        if e["key"] == "decal" and best is None and V is None and any(
                x["key"] == "prop" and Q is not None and (p > Q.min(0) - 4).all() and (p < Q.max(0) + 4).all() for x, _, _, Q, _ in w.ents):
            continue
        if best is None or best > 3:
            out.append(f"mounting: {label(e, p)}: " + (f"{best:.0f} units off its surface" if best and best < 40 else "no wall or floor behind it that faces the same way"))
    return out


def sunk(w):
    out = []
    for e, M, p, V, T in w.ents:
        if e["key"] != "prop" or V is None or re.search("frame|pipe|vent|duct|wire|cable|fence|tower|beam|light|lamp", e["st_model"]):
            continue
        lo, hi = V.min(0), V.max(0)
        c = (lo + hi) / 2
        for P, n, mat, _ in w.faces:
            if n[2] > .99 and lo[2] + 1.5 < P[0, 2] < c[2] and inside(P, n, np.array([c[0], c[1], P[0, 2]])):
                out.append(f"sunk: {label(e, p)} goes {P[0, 2] - lo[2]:.1f} into the surface at z = {P[0, 2]:.0f}")
                break
            if abs(n[2]) < .01 and (c - P[0]) @ n > 0 and inside(P, n, c - n * ((c - P[0]) @ n)):
                deep = -((V - P[0]) @ n).min()
                if 3 < deep < 60:
                    out.append(f"sunk: {label(e, p)} goes {deep:.0f} into the wall ({mat})")
                    break
    return out


def boxes(w):
    if not hasattr(w, "_boxes"):
        w._boxes = [(e, M, p, V, T, V.min(0), V.max(0)) for e, M, p, V, T in w.ents if V is not None]
        w._flo = np.array([P.min(0) for P, *_ in w.faces]).reshape(-1, 3)
        w._fhi = np.array([P.max(0) for P, *_ in w.faces]).reshape(-1, 3)
    return w._boxes


def near_faces(w, lo, hi):
    boxes(w)
    for k in np.flatnonzero(((w._flo < hi) & (w._fhi > lo)).all(1)):
        yield w.faces[k]


def surface_points(V, T, step=3.0):
    """Points all over a model's surface, about `step` apart."""
    a, b, c = (V[T[:, k]] for k in range(3))
    L = np.maximum(np.linalg.norm(b - a, axis=1), np.maximum(np.linalg.norm(c - a, axis=1), np.linalg.norm(c - b, axis=1)))
    m, out = np.clip(np.ceil(L / step), 1, 60).astype(int), [V[np.unique(T)]]
    for n in np.unique(m[m > 1]):
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        q = i + j <= n
        u, v, k = i[q] / n, j[q] / n, m == n
        out.append((a[k, None] + (b - a)[k, None] * u[:, None] + (c - a)[k, None] * v[:, None]).reshape(-1, 3))
    return np.vstack(out)


def floating(w):
    out, B = [], boxes(w)
    for k, (e, M, p, V, T, lo, hi) in enumerate(B):
        if e["key"] not in ("prop", "button"):
            continue
        a, b = lo - 2.5, hi + 2.5
        c, r = (a + b) / 2, (b - a) / 2
        if any(abs((c - P[0]) @ n) <= abs(n) @ r for P, n, _, _ in near_faces(w, a, b)):
            continue
        if not any(j != k and (x[5] < b).all() and (x[6] > a).all() for j, x in enumerate(B)):
            out.append(f"floating: {label(e, p)} touches nothing")
    return out


def overlaps(w):
    """Large props standing inside each other, and props that a wall or pillar runs through."""
    from scipy.spatial import cKDTree
    skip = "frame|pipe|vent|duct|wire|cable|fence|tower|beam|light|lamp|chair|curtain"
    B, out, trees = [x for x in boxes(w) if x[0]["key"] == "prop" and not re.search(skip, x[0]["st_model"])], [], {}

    def points(k):
        if k not in trees:
            X = surface_points(B[k][3], B[k][4])
            trees[k] = X, cKDTree(X)
        return trees[k]
    big = [k for k, x in enumerate(B) if (x[6] - x[5])[2] > 24 and max((x[6] - x[5])[:2]) > 16]
    for i, j in itertools.combinations(big, 2):
        lo, hi = np.maximum(B[i][5], B[j][5]) + 1, np.minimum(B[i][6], B[j][6]) - 1
        if ((hi - lo)[:2] < .5).any() or hi[2] - lo[2] < 12:
            continue
        X, Y = points(i)[0], points(j)[1]
        X = X[((X > lo) & (X < hi)).all(1)]
        if len(X) and (Y.query(X, distance_upper_bound=1)[0] < 1).sum() > 6:
            out.append(f"overlap: {label(B[i][0], B[i][2])} and {label(B[j][0], B[j][2])} stand inside each other")
    for e, M, p, V, T, lo, hi in B:
        for P, n, mat, _ in near_faces(w, lo, hi):
            if abs(n[2]) > .01 or "tools" in mat or "nodraw" in mat:
                continue
            d = (V - P[0]) @ n
            c = ((lo + hi) / 2 - P[0]) @ n
            if d.min() > -3 or d.max() < 3 or c > 0:        # c > 0 is what sunk() looks at
                continue
            E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
            E = E[d[E[:, 0]] * d[E[:, 1]] < 0]
            a, b = V[E[:, 0]], V[E[:, 1]]
            q = a + (b - a) * (d[E[:, 0]] / (d[E[:, 0]] - d[E[:, 1]]))[:, None]
            if sum(inside(P, n, x) for x in q[:200]) > 5:
                out.append(f"sunk: {label(e, p)} sticks through a wall or block ({mat})")
                break
    return out


def door_poses(e, M, p, V, steps):
    nums = lambda k: np.array([float(x) for x in re.findall(r"-?[\d.]+(?:e-?\d+)?", e.get(k) or "0 0 0")])
    L = (V - p) @ M
    for t in steps:
        yield L @ rotation(nums("st_move_angle") * t).T @ M.T + p + M @ nums("st_move_vector") * t


def doors(w):
    from scipy.spatial import cKDTree
    out, trees = [], {}
    for e, M, p, V, T in w.ents:
        if e["key"] != "prop_door" or V is None:
            continue
        X, hits = surface_points(V, T, 4), {}
        X = X[X[:, 2] > V[:, 2].min() + 3]
        poses = list(door_poses(e, M, p, X, (0, .25, .5, .75, 1)))
        swept = np.vstack(poses[1:])
        lo, hi = swept.min(0), swept.max(0)
        for k, (x, _, q, U, UT, a, b) in enumerate(boxes(w)):
            if x["key"] not in ("prop", "vkeycard_scanner", "button") or re.search("frame", x.get("st_model", "")) or (a > hi).any() or (b < lo).any():
                continue
            if k not in trees:
                trees[k] = cKDTree(surface_points(U, UT))
            c = swept[((swept > a - 1) & (swept < b + 1)).all(1)]
            if len(c) and (trees[k].query(c, distance_upper_bound=1.5)[0] < 1.5).sum() > 3:
                hits[label(x, q)] = 1
        if re.search("[1-9]", e.get("st_move_angle") or ""):            # sliding doors go into walls on purpose
            far = np.linalg.norm((X - p)[:, :2], axis=1) > 14
            for P, n, mat, _ in near_faces(w, lo, hi):
                if abs(n[2]) > .5 or "nodraw" in mat:
                    continue
                for A, C in zip(poses, poses[1:]):
                    da, dc = (A[far] - P[0]) @ n, (C[far] - P[0]) @ n
                    k = (da > 0) & (dc < -1.5)
                    cross = A[far][k] + (C - A)[far][k] * (da[k] / (da[k] - dc[k]))[:, None]
                    if sum(inside(P, n, x) for x in cross[:300]) > 5:
                        hits[f"a wall or block ({mat}) near ({cross[0][0]:.0f}, {cross[0][1]:.0f}, {cross[0][2]:.0f})"] = 1
                        break
        out += [f"door: {label(e, p)} hits {h} when it opens" for h in sorted(hits)]
    return out


def dark(w, step=48):
    bad, total = [], 0
    roof = Roof([P for P, n, m, _ in w.faces if "tools" not in m and n[2] < -.3])       # faces that look down
    for P, n, mat, _ in w.faces:
        if n[2] < .9:
            continue
        lo, hi = P.min(0), P.max(0)
        for x, y in itertools.product(np.arange(lo[0] + 16, hi[0], step), np.arange(lo[1] + 16, hi[1], step)):
            q = np.array([x, y, P[0, 2]])
            if not inside(P, n, q) or not roof.covered(q[None])[0]:
                continue
            total += 1
            q = q + (0, 0, 32)
            if not any(np.linalg.norm(q - L[0]) < L[3] and (L[1] is None or (q - L[0]) @ L[1] > L[2] * np.linalg.norm(q - L[0])) for L in w.lamps):
                bad.append(q)
    spots = []
    for q in bad:
        for s in spots:
            if np.linalg.norm(s[0] - q) < 200:
                s[1] += 1
                break
        else:
            spots.append([q, 1])
    spots.sort(key=lambda s: -s[1])
    if not bad:
        return []
    return [f"light: {100 * len(bad) / total:.0f}% of the surfaces under a roof are out of reach of every light (light leaks through walls here)"] + [
        f"light: dark around ({q[0]:.0f}, {q[1]:.0f}, {q[2] - 32:.0f}), about {k * step * step // 144} square feet" for q, k in spots[:8] if k > 2]


def walk(w, start, targets, cell=4, climb=18):
    """Flood fill of a 28 x 28 x 72 player over everything solid, doors taken away."""
    pts = []

    def sample(a, b, c, n):
        m = int(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / (cell * .7)) + 1
        i, j = np.meshgrid(np.arange(m + 1), np.arange(m + 1))
        k = i + j <= m
        u, v = i[k, None] / m, j[k, None] / m
        pts.append((a + (b - a) * u + (c - a) * v - n * .5).astype("f4"))
    for P, n, mat, solid in w.faces:
        if solid:
            for k in range(1, len(P) - 1):
                sample(P[0], P[k], P[k + 1], n)
    for e, M, p, V, T in w.ents:
        if V is None or e["key"] == "prop_door":
            continue
        lo, hi = V.min(0), V.max(0)
        for a, b, c in V[T]:
            n = -np.cross(b - a, c - a)
            L = np.linalg.norm(n)
            if L > 1e-6:
                sample(a, b, c, n / L)
    X = np.vstack(pts)
    lo = np.floor(X.min(0) / cell) * cell - 32
    N = np.ceil((X.max(0) - lo) / cell).astype(int) + [8, 8, 28]
    if N.prod() > 3e8:
        if cell < 16:
            return walk(w, start, targets, cell * 2, climb)
        raise SystemExit("scene too large for the walk test")
    G = np.zeros(N, bool)
    G[tuple(((X - lo) / cell).astype(int).T)] = True
    r = max(int(14 / cell), 1)
    for ax in (0, 1):                                       # widen everything by half a player
        A = np.cumsum(np.pad(G, [(r + 1, r) if k == ax else (0, 0) for k in range(3)]), ax, dtype="i4")
        G = np.take(A, range(2 * r + 1, A.shape[ax]), ax) - np.take(A, range(A.shape[ax] - 2 * r - 1), ax) > 0
    h = int(72 / cell)
    C = np.cumsum(np.pad(G, [(0, 0), (0, 0), (1, h)]), 2, dtype="i4")
    free = C[:, :, h:-1] - C[:, :, :-h - 1] == 0           # nothing from this height to 72 above it
    stand = free.copy()
    stand[:, :, 1:] &= G[:, :, :-1]
    stand[:, :, 0] = False
    up, down = int(climb / cell + .25), int(160 / cell)

    def nearest(q):
        i = ((np.array(q) - lo) / cell).astype(int)
        if (i < 0).any() or (i >= N).any():
            return None
        S = np.argwhere(stand[max(i[0] - 6, 0):i[0] + 7, max(i[1] - 6, 0):i[1] + 7, max(i[2] - 5, 0):i[2] + 6])
        if not len(S):
            return None
        S = S + np.maximum(i - [6, 6, 5], 0)
        return tuple(S[np.abs(S - i).sum(1).argmin()])
    s = nearest(start)
    ground = lambda q: any(n[2] > .7 and inside(P, n, np.array([q[0], q[1], P[0, 2] - ((np.array(q)[:2] - P[0, :2]) @ n[:2]) / n[2]]))
                           and abs(P[:, 2].mean() - q[2]) < 40 for P, n, _, _ in w.faces)
    if s is None:
        return [f"walk: {'a player does not fit' if ground(start) else 'there is no floor'} at the start {start}; start just inside the entrance"]
    seen = np.zeros_like(stand)
    seen[s] = True
    todo = collections.deque([s])
    heights = [[None] * N[1] for _ in range(N[0])]
    while todo:
        x, y, z = todo.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, y + dy
            if not (0 <= a < N[0] and 0 <= b < N[1]):
                continue
            if heights[a][b] is None:
                heights[a][b] = np.flatnonzero(stand[a, b])
            for k in heights[a][b][::-1]:
                if k <= z + up:
                    if k >= z - down and not seen[a, b, k] and (k >= z or free[a, b, min(z, N[2] - 1)]):
                        seen[a, b, k] = True
                        todo.append((a, b, k))
                    break
    out = []
    if targets:
        for name, q in targets.items():
            t = nearest(q)
            ok = t is not None and seen[t]
            out.append(f"walk: {name} {'can be reached' if ok else 'CANNOT be reached' if t else 'has no room for a player' if ground(q) else 'has no floor'}")
        return out
    rest = stand & ~seen
    todo, spots = [tuple(q) for q in np.argwhere(rest)[::7]], []
    near = int(32 / cell)
    for q in todo:
        x, y, z = q
        if seen[max(x - near, 0):x + near + 1, max(y - near, 0):y + near + 1, max(z - int(64 / cell), 0):max(z - int(18 / cell), 0)].any():
            continue                                        # the top of furniture that stands on reached floor
        p = np.array(q) * cell + lo
        for g in spots:
            if abs(g[0] - p)[:2].max() < 160 and abs(g[0][2] - p[2]) < 24:
                g[1] += 7 * cell * cell
                break
        else:
            spots.append([p, 7 * cell * cell])
    roof = Roof([P for P, n, _, _ in w.faces if n[2] < -.3])
    covered = lambda p: roof.covered(p[None] + (0, 0, 40))[0]
    spots = sorted((g for g in spots if covered(g[0])), key=lambda g: -g[1])
    return [f"walk: reached {seen.any(2).sum() * cell * cell / 144:.0f} square feet"] + [
        f"walk: not reached: around ({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f}), {a / 144:.0f} square feet" for p, a in spots[:10] if a > 2500]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene")
    ap.add_argument("--packs", nargs="*", default=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packs")])
    ap.add_argument("--walk", metavar="X,Y,Z")
    ap.add_argument("--to", nargs="*", default=[], metavar="NAME=X,Y,Z")
    a = ap.parse_args(argv)
    own = re.sub(r"\.vscene\.dat$", ".gma", a.scene)
    store = assets.Store(([own] if own != a.scene and os.path.exists(own) else []) + a.packs)
    s, problems = vscene.check(a.scene, own if own != a.scene and os.path.exists(own) else None)
    w = World(s, store)
    lines = ["file: " + p for p in problems] + [f"file: {m} is not in the packs, so it was not checked" for m in sorted(w.missing)]
    lines += flicker(w) + mounted(w) + floating(w) + sunk(w) + overlaps(w) + doors(w) + dark(w)
    if a.walk:
        num = lambda t: tuple(float(x) for x in t.split(","))
        lines += walk(w, num(a.walk), {k: num(v) for k, v in (t.split("=") for t in a.to)})
    print("\n".join(lines) or "nothing found")


if __name__ == "__main__":
    main()
