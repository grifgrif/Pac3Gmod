"""Minimal Source model compiler: one bone, one mesh, one material, one LOD, one convex hull.

The layout copies what studiomdl produced for a real $staticprop model; test_vscene.py rebuilds
that model's .mdl/.vvd/.vtx byte for byte to prove it.
"""
import struct

import numpy as np

INCH = 0.0254


def mdl(checksum, name, mins, maxs, nverts, material, matdir, surfaceprop, mass,
        illum=None, hull=None, body=None):
    """`mins/maxs` are the render bounds; `hull` overrides the header bounds."""
    illum = illum if illum is not None else [(a + b) / 2 for a, b in zip(mins, maxs)]
    hull = hull or (mins, maxs)
    b = bytearray(1648)

    def put(off, fmt, *v):
        struct.pack_into("<" + fmt, b, off, *v)
    # string table: every record points here relative to its own start
    base, strs, at = 1648, bytearray(b"\0"), {}

    def add(key, s, pad=0):
        at[key] = base + len(strs)
        strs.extend(s.encode() + b"\0" * (1 + pad))
    add("name", name, 7)
    add("surface", surfaceprop)
    add("bone", "static_prop")
    add("hitboxset", "default")
    add("anim", "@idle")
    add("seq", "idle")
    add("body", body or material, 6)
    add("texture", material, 1)
    add("cdtexture", matdir)
    strs.extend(b"\0" * (-len(strs) % 4))

    # studiohdr_t
    put(0, "4sii", b"IDST", 48, checksum)
    raw = name.encode()
    if len(raw) > 63:
        raise ValueError("model name is longer than 63 bytes")
    b[12:12 + len(raw)] = raw
    put(76, "i", 1648 + len(strs))
    put(92, "3f", *illum)
    put(104, "6f", *hull[0], *hull[1])
    put(152, "i", 0x11)                                       # static prop, auto hitbox
    put(156, "10i", 1, 664, 0, 880, 1, 880, 1, 964, 1, 1076)  # bones ctl hitboxes anims seqs
    put(204, "7i", 1, 1576, 1, 1640, 1, 1, 1644)              # textures, dirs, skins
    put(232, "7i", 1, 1296, 0, 880, 0, 1296, 1296)            # bodyparts attachments nodes
    for off in (264, 272, 280, 288, 296, 304, 324, 388):      # empty tables
        put(off, "i", 1460)
    put(308, "ii", at["surface"], 1648)
    put(328, "fi", mass, 1)
    put(340, "iiii", 1576, 0, 1648, 0)
    put(356, "ii", 1576, 0)
    put(364, "i", 960)
    put(400, "i", 408)
    put(412, "i", 1648)
    # studiohdr2_t
    put(428, "i", at["name"] - 408)
    # mstudiobone_t @664
    put(664, "ii6i", at["bone"] - 664, *[-1] * 7)
    put(720, "f", 1.0)
    b[736:760] = bytes.fromhex("0001803b" * 3 + "6d114937" * 3)
    nz = -0.0
    put(760, "12f", 1, 0, nz, nz, 0, 1, 0, nz, 0, 0, 1, nz)
    put(824, "i", 0x500)
    put(840, "ii", at["surface"] - 664, 1)
    # hitbox set @880, box @892, bone-by-name table @960
    put(880, "iii", at["hitboxset"] - 880, 1, 12)
    put(900, "6fi", *mins, *maxs, 1648 - 892)
    # mstudioanimdesc_t @964
    put(964, "iifii", -964, at["anim"] - 964, 30.0, 0, 1)
    put(1020, "i", 108)
    b[1072] = 255
    # mstudioseqdesc_t @1076
    put(1076, "iiiiiii", -1076, at["seq"] - 1076, 1648 - 1076, 0, -1, 0, 0)
    put(1104, "i", 212)
    put(1108, "6f", *mins, *maxs)
    put(1132, "iiiiiii", 1, 216, 0, 1, 1, -1, -1)
    put(1180, "ff", 0.2, 0.2)
    put(1228, "ii", 212, 212)
    put(1244, "ii", 216, 220)
    put(1288, "f", 1.0)
    # bodypart @1296, model @1312, mesh @1460
    put(1296, "4i", at["body"] - 1296, 1, 1, 16)
    fname = (body or material).encode() + b".smd"
    b[1312:1312 + min(len(fname), 63)] = fname[:63]
    put(1384, "iii", 1, 148, nverts)
    put(1416, "i", 264)
    put(1460, "iiii", 0, -148, nverts, 0)
    put(1512, "8i", *[nverts] * 8)
    # texture @1576, texture dir @1640, skin table @1644
    put(1576, "i", at["texture"] - 1576)
    put(1640, "i", at["cdtexture"])
    return bytes(b) + bytes(strs)


def vvd(checksum, pos, nrm, uv, tan):
    n = len(pos)
    v = np.zeros(n, dtype=[("w", "<f4", 3), ("bone", "u1", 3), ("nb", "u1"),
                           ("p", "<f4", 3), ("n", "<f4", 3), ("t", "<f4", 2)])
    v["w"][:, 0], v["nb"], v["p"], v["n"], v["t"] = 1, 1, pos, nrm, uv
    head = struct.pack("<4s3i8i4i", b"IDSV", 4, checksum, 1, *[n] * 8, 0, 64, 64, 64 + 48 * n)
    return head + v.tobytes() + np.asarray(tan, "<f4").tobytes()


def vtx(checksum, order, idx):
    """`order` maps strip vertices to VVD vertices; `idx` is a triangle list into `order`."""
    nv, ni = len(order), len(idx)
    vert_end = 125 + 9 * nv
    idx_end = vert_end + 2 * ni
    out = struct.pack("<iiHHiiiiii", 7, 24, 53, 9, 3, checksum, 1, idx_end + 8, 1, 36)
    out += struct.pack("<iiii", 1, 8, 1, 8)                            # bodypart, model
    out += struct.pack("<iif", 1, 12, 0.0) + struct.pack("<iiB", 1, 9, 0)   # lod, mesh
    out += struct.pack("<6iB", nv, 52, ni, vert_end - 73, 1, 25, 2)    # strip group
    out += struct.pack("<iiiihBii", ni, 0, nv, 0, 0, 1, 0, idx_end - 98)    # strip
    v = np.zeros(nv, dtype=[("w", "u1", 3), ("nb", "u1"), ("id", "<u2"), ("b", "u1", 3)])
    v["w"], v["id"] = (0, 1, 2), order
    return out + v.tobytes() + np.asarray(idx, "<u2").tobytes() + bytes(16)


def phy(checksum, hull_pts, tris, name, mass, surfaceprop):
    """One solid made of one convex ledge. `hull_pts` in Source units, `tris` wound outward (CCW)."""
    P = np.asarray(hull_pts, float)
    P = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1) * INCH      # Source -> IVP axes, metres
    T = np.asarray(tris)
    if len(T) > 4095:
        raise ValueError("collision hull has more than 4095 triangles")
    edge = {}
    for t, tri in enumerate(T):
        for k in range(3):
            edge[tri[k], tri[(k + 1) % 3]] = (t, k)
    if len(edge) != 3 * len(T) or any((b, a) not in edge for a, b in edge):
        raise ValueError("collision hull is not a closed surface")
    # volume, centroid and inertia of the hull, by tetrahedra from the origin
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
    V = vol.sum()
    if V <= 0:
        raise ValueError("collision hull is inside out")
    com = ((a + b + c) / 4 * vol[:, None]).sum(0) / V
    q = [x - com for x in (a, b, c)]
    v2 = np.einsum("ij,ij->i", q[0], np.cross(q[1], q[2])) / 6
    s = q[0] + q[1] + q[2]
    sq = ((q[0] ** 2 + q[1] ** 2 + q[2] ** 2 + s ** 2) * v2[:, None]).sum(0) / 20 / V
    inertia = [sq[1] + sq[2], sq[0] + sq[2], sq[0] + sq[1]]

    nt, npt = len(T), len(P)
    led = struct.pack("<iiIhh", 16 + 16 * nt, 0, ((16 + 16 * nt + 16 * npt) // 16) << 8 | 4, nt, 0)
    cen = (a + b + c) / 3
    nrm = np.cross(b - a, c - a)
    for t in range(nt):
        w = [t | pierced(t, a, b, c, cen, nrm) << 12]
        for k in range(3):
            t2, k2 = edge[T[t][(k + 1) % 3], T[t][k]]
            w.append(int(T[t][k]) | ((4 * t2 + k2 - 4 * t - k) & 0x7FFF) << 16)
        led += struct.pack("<4I", *w)
    led += np.hstack([P, np.zeros((npt, 1))]).astype("<f4").tobytes()
    lo, hi = P.min(0), P.max(0)
    mid = (lo + hi) / 2
    rad = np.linalg.norm(P - mid, axis=1).max() * 1.0001
    box = [min(255, int((h - m) / rad * 250) + 1) for h, m in zip(hi, mid)]
    root = 48 + len(led)
    node = struct.pack("<ii4f4B", 0, 48 - root, *mid, rad, *box, 0)
    size = root + len(node)
    # silhouette area over bounding-box face area, along Source x, y, z
    sil = abs(nrm).sum(0) / 4
    ext = hi - lo
    drag = (sil / [ext[1] * ext[2], ext[0] * ext[2], ext[0] * ext[1]])[[0, 2, 1]]
    surf = struct.pack("<7fIi2i4s", *com, *inertia, np.linalg.norm(P - com, axis=1).max() * 1.0001,
                       size << 8 | 250, root, 0, 0, b"IVPS") + led + node
    solid = struct.pack("<4shhi3fi", b"VPHY", 0x100, 0, size, *drag, 0) + surf
    text = "solid {\n" + "".join(f'"{k}" "{v}"\n' for k, v in (
        ("index", 0), ("name", name), ("mass", f"{mass:f}"), ("surfaceprop", surfaceprop),
        ("damping", "0.000000"), ("rotdamping", "0.000000"), ("inertia", "1.000000"),
        ("volume", f"{V / INCH ** 3:f}"))) + "}\neditparams {\n" \
        f'"rootname" ""\n"totalmass" "{mass:f}"\n' "}\n"
    return struct.pack("<iiiii", 16, 0, 1, checksum, len(solid)) + solid + text.encode() + b"\0"


def pierced(t, a, b, c, cen, nrm):
    """Index of the triangle on the far side of the hull, straight behind triangle t."""
    d = -nrm[t]
    best = None
    for u in range(len(a)):
        den = nrm[u] @ d
        if u == t or den <= 1e-15:
            continue
        h = cen[t] + d * (nrm[u] @ (a[u] - cen[t]) / den)
        inside = min(np.cross(q - p, h - p) @ nrm[u] for p, q in ((a[u], b[u]), (b[u], c[u]), (c[u], a[u])))
        inside /= nrm[u] @ nrm[u]
        if best is None or inside > best[0]:
            best = (inside, u)
    return best[1]


def tangents(pos, nrm, uv, tris):
    T = np.zeros((len(pos), 3))
    B = np.zeros((len(pos), 3))
    i0, i1, i2 = np.asarray(tris).T
    e1, e2, d1, d2 = pos[i1] - pos[i0], pos[i2] - pos[i0], uv[i1] - uv[i0], uv[i2] - uv[i0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(abs(det) > 1e-12, 1 / np.where(abs(det) > 1e-12, det, 1), 0)[:, None]
    for i in (i0, i1, i2):
        np.add.at(T, i, (e1 * d2[:, 1:] - e2 * d1[:, 1:]) * r)
        np.add.at(B, i, (e2 * d1[:, :1] - e1 * d2[:, :1]) * r)
    T -= nrm * (nrm * T).sum(1, keepdims=True)
    ln = np.linalg.norm(T, axis=1)
    bad = ln < 1e-9
    T[bad] = np.cross(nrm[bad], np.where(abs(nrm[bad][:, :1]) < .9, [[1., 0, 0]], [[0, 1., 0]]))
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    w = np.where((np.cross(nrm, T) * B).sum(1) < 0, -1.0, 1.0)
    return np.hstack([T, w[:, None]])
