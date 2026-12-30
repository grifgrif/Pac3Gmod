#!/usr/bin/env python3
"""Usage: test_vscene.py DIR   (DIR holds real *.vscene.dat and *.gma saved by the editor)

Proves the writers on real files: scenes and every mesh round trip exactly, and every single-bone static prop
found in a pack is recompiled to identical .mdl/.vvd/.vtx bytes."""
import glob, os, struct, sys
import numpy as np
import check_phy, gma, srcmodel, vscene

ok = True
count = 0


def report(what, good):
    global ok, count
    ok &= good
    count += 1
    print("PASS" if good else "FAIL", what)


def cstr(d, o):
    return d[o:d.index(b"\0", o)].decode()


for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.vscene.dat"))):
    raw = open(f, "rb").read()
    report("scene round trip " + os.path.basename(f), vscene.dumps(vscene.loads(raw)) == raw)
    meshes = vscene.loads(raw).meshes
    report(f"  {len(meshes)} meshes rebuilt", all(vscene.pack_mesh(vscene.unpack_mesh(m.blob)) == m.blob for m in meshes))

for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.gma"))):
    files = gma.read(open(f, "rb").read())
    for p, m in files.items():
        if p.endswith(".phy"):
            st = check_phy.check(m)
            report("phy conventions " + p, st["outward"] == st["pierce_hits"] == st["tris"] and st["closed"] == st["edges"])
        if not p.endswith(".mdl"):
            continue
        if struct.unpack_from("<i", m, 156)[0] != 1:
            print("SKIP more than one bone", p)
            continue
        i = lambda o: struct.unpack_from("<i", m, o)[0]
        if i(4) != 48:
            print("SKIP made by another version of the model compiler", p)
            continue
        fl = lambda o, n: struct.unpack_from(f"<{n}f", m, o)
        chk = i(8)
        mine = srcmodel.mdl(chk, cstr(m, 12), fl(900, 3), fl(912, 3), i(1392), cstr(m, 1576 + i(1576)),
                            cstr(m, i(1640)), cstr(m, i(308)), fl(328, 1)[0], fl(92, 3),
                            (fl(104, 3), fl(116, 3)), cstr(m, 1296 + i(1296)))
        report("mdl rebuilt " + p, mine == m)
        if mine != m:
            print("  sizes", len(mine), len(m), "diffs", [(o, mine[o], m[o]) for o in range(min(len(m), len(mine))) if m[o] != mine[o]][:20])
        v = files[p[:-4] + ".vvd"]
        n = struct.unpack_from("<i", v, 16)[0]
        r = np.frombuffer(v, "<f4", n * 12, 64).reshape(n, 12)
        t = np.frombuffer(v, "<f4", n * 4, 64 + 48 * n).reshape(n, 4)
        report("vvd rebuilt " + p, srcmodel.vvd(chk, r[:, 4:7], r[:, 7:10], r[:, 10:12], t) == v)
        x = files[p[:-4] + ".dx90.vtx"]
        nv, _, ni, io = struct.unpack_from("<4i", x, 73)
        order = [struct.unpack_from("<H", x, 125 + 9 * k + 4)[0] for k in range(nv)]
        report("vtx rebuilt " + p, srcmodel.vtx(chk, order, np.frombuffer(x, "<u2", ni, 73 + io)) == x)
if not count:
    sys.exit("no .vscene.dat or .gma files found there")
sys.exit(not ok)
