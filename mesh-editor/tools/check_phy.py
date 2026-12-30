#!/usr/bin/env python3
"""Structural check of a .phy: usage check_phy.py file.phy ...  (run it on real files too)."""
import struct, sys
import numpy as np


def check(d):
    size, _, solids, _ = struct.unpack_from("<4i", d)
    assert size == 16 and solids == 1, "header"
    n = struct.unpack_from("<i", d, 16)[0]
    assert d[20:24] == b"VPHY" and struct.unpack_from("<i", d, 28)[0] == n - 28, "solid size"
    s, end = 48, 20 + n
    com = np.array(struct.unpack_from("<3f", d, s))
    urad, packed, root = struct.unpack_from("<fIi", d, s + 24)
    assert packed >> 8 == end - s and d[s + 44:s + 48] == b"IVPS", "surface"
    stats = {"ledges": 0, "tris": 0, "outward": 0, "closed": 0, "pierce_hits": 0, "convex_err": 0.0}

    def ledge(o, terminal, centre, rad):
        pt, client, flags, nt, _ = struct.unpack_from("<iiIhh", d, o)
        raw = np.frombuffer(d, "<u4", nt * 4, o + 16).reshape(nt, 4)
        assert [int(w) & 0xFFF for w in raw[:, 0]] == list(range(nt)), "triangle index"
        st = (raw[:, 1:] & 0xFFFF).astype(int)
        op = ((raw[:, 1:] >> 16) & 0x7FFF).astype(int)
        op = np.where(op >= 0x4000, op - 0x8000, op)
        P = np.frombuffer(d, "<f4", (st.max() + 1) * 4, o + pt).reshape(-1, 4)[:, :3].astype(float)
        assert o + pt + 16 * len(P) <= end, "points out of range"
        mid = P[np.unique(st)].mean(0)
        stats["ledges"] += 1
        stats["tris"] += nt
        assert np.linalg.norm(P[np.unique(st)] - centre, axis=1).max() <= rad * 1.001, "node radius"
        assert np.linalg.norm(P[np.unique(st)] - com, axis=1).max() <= urad * 1.001, "surface radius"
        for t in range(nt):
            a, b, c = P[st[t]]
            nr = np.cross(b - a, c - a)
            stats["outward"] += nr @ (a - mid) >= -1e-12
            ln = np.linalg.norm(nr)
            if ln > 1e-9 and nt > 2:
                stats["convex_err"] = max(stats["convex_err"], ((P[np.unique(st)] - a) @ nr / ln).max() / 0.0254)
            for k in range(3):
                q = 4 * t + k + op[t, k]
                t2, k2 = divmod(q, 4)
                stats["closed"] += (0 <= t2 < nt and k2 < 3 and st[t2, k2] == st[t, (k + 1) % 3]
                                    and st[t2, (k2 + 1) % 3] == st[t, k] and q + op[t2, k2] == 4 * t + k)
            u = int(raw[t, 0]) >> 12 & 0xFFF
            assert u < nt, "pierce index"
            stats["pierce_hits"] += np.cross(P[st[u, 1]] - P[st[u, 0]], P[st[u, 2]] - P[st[u, 0]]) @ nr <= 1e-15

    def node(o):
        r, l = struct.unpack_from("<ii", d, o)
        *c, rad = struct.unpack_from("<4f", d, o + 8)
        if l:
            ledge(o + l, not r, np.array(c), rad)
        if r:
            node(o + 28), node(o + r)
    node(s + root)
    stats["edges"] = 3 * stats["tris"]
    return stats


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(f, check(open(f, "rb").read()))
