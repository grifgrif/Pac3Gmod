"""Finds models, materials, textures and sounds inside .gma packs, and everything they depend on."""
import glob, io, math, os, re, struct

import numpy as np

TEXTURE_KEYS = ("$basetexture", "$basetexture2", "$bumpmap", "$bumpmap2", "$normalmap", "$detail", "$envmap",
                "$envmapmask", "$phongexponenttexture", "$phongwarptexture", "$lightwarptexture",
                "$selfillummask", "$selfillumtexture", "$parallaxmap", "$blendmodulatetexture", "$dudvmap",
                "$refracttinttexture", "$ambientoccltexture", "$flashlighttexture", "$corneatexture",
                "$iris", "$emissiveblendtexture", "$emissiveblendbasetexture", "$emissiveblendflowtexture",
                "$hdrbasetexture", "$hdrcompressedtexture", "$texture2", "$blurtexture", "$fbtexture",
                "$compress", "$stretch", "$mraotexture", "$emissiontexture", "%tooltexture")
BUILTIN = ("vwar/",)        # ships with the editor, never packed


def _quat(q):
    x, y, z, w = np.asarray(q, float) / (np.linalg.norm(q) or 1)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _euler(r):
    """Radians about x, y, z, applied in that order."""
    (sx, sy, sz), (cx, cy, cz) = np.sin(r), np.cos(r)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def norm(p):
    return re.sub("/+", "/", p.lower().replace("\\", "/")).strip("/")


def make_vtf(im, alpha=False, size=(512, 512)):
    """VTF bytes from a PIL image. size must be powers of two. alpha keeps transparency."""
    from PIL import Image
    from srctools.vtf import VTF, ImageFormats
    im = im.convert("RGBA").resize(size, Image.LANCZOS)

    def blocks(im):
        t = VTF(*im.size, version=(7, 2), fmt=ImageFormats.DXT5 if alpha else ImageFormats.DXT1)
        t.get().copy_from(im.tobytes())
        t.compute_mipmaps()
        f = io.BytesIO()
        t.save(f)
        b = f.getvalue()
        return b[:208], b[-(im.width * im.height // (1 if alpha else 2)):]
    # srctools leaves compressed mips below 4x4 black or out, so every mip is compressed on its own
    w, h = size
    head, data = blocks(im)
    mips = [data]
    while w > 1 or h > 1:
        w, h = max(w // 2, 1), max(h // 2, 1)
        mips.append(blocks(im.resize((max(w, 4), max(h, 4)), Image.BOX))[1])
    head = bytearray(head)
    head[56] = len(mips)
    return bytes(head) + b"".join(reversed(mips))


class Store:
    """Index of one or more .gma files. Files are read on demand, so big packs are fine."""

    def __init__(self, packs):
        self.index, self.pack_of = {}, {}
        self.extra, self._info = {}, {}
        for pack in packs:
            for path in sorted(glob.glob(os.path.join(pack, "*.gma"))) if os.path.isdir(pack) else [pack]:
                self._scan(path)

    def _scan(self, path):
        with open(path, "rb") as f:
            head = f.read(4 << 20)
            if head[:5] != b"GMAD\x03":
                raise ValueError(f"{path} is not a GMA")
            p = 21

            def cstr():
                nonlocal p
                e = head.index(b"\0", p)
                s, p = head[p:e], e + 1
                return s.decode("utf8", "replace")
            while cstr():
                pass
            cstr(), cstr(), cstr()
            p += 4
            rows = []
            while struct.unpack_from("<I", head, p)[0]:
                p += 4
                n = cstr()
                rows.append((n, struct.unpack_from("<q", head, p)[0]))
                p += 12
            p += 4
            for n, size in rows:
                self.index.setdefault(norm(n), (path, p, size))
                self.pack_of.setdefault(norm(n), os.path.basename(path))
                p += size

    def add(self, path, data):
        self.extra[norm(path)] = data

    def __contains__(self, p):
        return norm(p) in self.extra or norm(p) in self.index

    def __iter__(self):
        return iter(sorted(set(self.index) | set(self.extra)))

    def read(self, p):
        p = norm(p)
        if p in self.extra:
            return self.extra[p]
        path, off, size = self.index[p]
        with open(path, "rb") as f:
            f.seek(off)
            return f.read(size)

    # ---- dependencies -------------------------------------------------------------------------
    def material_files(self, mat, missing=None):
        """All files behind a material name such as 'concrete/roadparkinglot'."""
        m = norm(mat)
        m = m[10:] if m.startswith("materials/") and "materials/" + m + ".vmt" not in self else m
        if m.startswith(BUILTIN):
            return set()
        if m.endswith((".png", ".jpg")):
            path = "materials/" + m
            if path in self:
                return {path}
            if missing is not None:
                missing.add(path)
            return set()
        path = "materials/" + (m if m.endswith(".vmt") else m + ".vmt")
        if path not in self:
            if missing is not None:
                missing.add(path)
            return set()
        out, kv = {path}, self.vmt(path)
        if "include" in kv:
            inc = norm(kv["include"])
            out |= self.material_files(inc[10:-4] if inc.startswith("materials/") else inc, missing)
        for k in TEXTURE_KEYS:
            t = norm(kv.get(k, ""))
            if not t or t.startswith(("env_cubemap", "_rt", "[", "{")):
                continue
            t = "materials/" + (t if t.endswith(".vtf") else t + ".vtf")
            for cand in (t, t[:-4] + ".hdr.vtf"):
                if cand in self:
                    out.add(cand)
        if "$bottommaterial" in kv:
            out |= self.material_files(kv["$bottommaterial"], missing)
        return out

    def vmt(self, path):
        text = re.sub(r"//[^\n]*", "", self.read(path).decode("utf8", "replace"))
        kv = {}
        for a, b, c, d, e in re.findall(r'(?:"([^"\n]*)"|([$%\w.]+))[ \t]*(?:"([^"\n]*)"|([^\s"{}]+)|(\[[^\]\n]*\]))', text):
            kv.setdefault((a or b).strip().lower(), (c or d or e).strip())
        return kv

    def model_files(self, mdl, missing=None):
        p = norm(mdl)
        out = set()
        for ext in (".mdl", ".vvd", ".dx90.vtx", ".phy", ".ani"):
            f = p[:-4] + ext
            if f in self:
                out.add(f)
            elif ext in (".mdl", ".vvd", ".dx90.vtx") and missing is not None:
                missing.add(f)
        if p in self:
            for cands in self.model_materials(p):
                hit = next((c for c in cands if "materials/" + c + ".vmt" in self), None)
                if hit:
                    out |= self.material_files(hit, missing)
                elif missing is not None:
                    missing.add("materials/" + cands[0] + ".vmt")
        return out

    def model_materials(self, mdl):
        """One list of candidate material names per texture slot of the model."""
        d = self.read(mdl)
        i = lambda o: struct.unpack_from("<i", d, o)[0]
        s = lambda o: d[o:d.index(b"\0", o)].decode("utf8", "replace")
        dirs = [norm(s(i(i(216) + 4 * k))) for k in range(i(212))]
        return [[norm(c + "/" + n) for c in dirs] or [norm(n)]
                for n in (s(i(208) + 64 * k + i(i(208) + 64 * k)) for k in range(i(204)))]

    def model_info(self, mdl):
        """mins/maxs measured on the visible geometry; hull_* is the box stored in the file, which the
        editor writes to Mins/Maxs but which is turned or padded in some models."""
        p = norm(mdl)
        if p in self._info:
            return self._info[p]
        d = self.read(p)
        lo, hi = struct.unpack_from("<3f", d, 104), struct.unpack_from("<3f", d, 116)
        if hi[0] < lo[0] or (hi == lo):
            lo, hi = struct.unpack_from("<3f", d, 128), struct.unpack_from("<3f", d, 140)
        r = lambda v: [round(x, 3) for x in v]
        try:
            P = np.vstack([v[np.unique(t)] for _, v, _, t in self.model_mesh(p)])
            a, b = P.min(0).tolist(), P.max(0).tolist()
        except (KeyError, ValueError, struct.error):
            a, b = lo, hi
        self._info[p] = i = {"mins": r(a), "maxs": r(b), "hull_mins": r(lo), "hull_maxs": r(hi), "skins": struct.unpack_from("<i", d, 224)[0],
                "collision": p[:-4] + ".phy" in self}
        return i

    def surfaces(self, mdl, scale=1.0, least=40):
        """{height: area} of a model's flat upward surfaces (table top, shelves), lowest first."""
        z = {}
        for _, P, _, T in self.model_mesh(mdl):
            a, b, c = (P[T[:, k]] * scale for k in range(3))
            n = np.cross(c - a, b - a)
            area = np.linalg.norm(n, axis=1) / 2
            for k in np.flatnonzero(n[:, 2] > 1.98 * area):
                q = round(float(a[k, 2]), 1)
                z[q] = z.get(q, 0) + float(area[k])
        return {float(q): round(z[q]) for q in sorted(z) if z[q] >= least}

    def close_matches(self, path, n=3):
        import difflib
        p = norm(path)
        pool = [q for q in self if q.rsplit(".", 1)[-1] == p.rsplit(".", 1)[-1]]
        same = [q for q in pool if q.rsplit("/", 1)[-1] == p.rsplit("/", 1)[-1]]
        return (same + [q for q in difflib.get_close_matches(p, pool, n, .6) if q not in same])[:n]

    # ---- geometry, for previews ---------------------------------------------------------------
    def _pose(self, d):
        """Per-bone matrices that turn the stored vertices into what the game shows: the first frame of the
        first sequence. None for static props, which the game draws exactly as stored."""
        i = lambda o: struct.unpack_from("<i", d, o)[0]
        h = lambda o: struct.unpack_from("<h", d, o)[0]
        f = lambda o, n: np.array(struct.unpack_from(f"<{n}f", d, o))
        if i(152) & 16:
            return None
        n, bones = i(156), i(160)
        rot, pos = [_quat(f(bones + 216 * b + 44, 4)) for b in range(n)], [f(bones + 216 * b + 32, 3) for b in range(n)]
        if i(188) and i(180):
            seq = i(192)
            a = i(184) + 100 * max(h(seq + i(seq + 60)), 0)
            block, data = i(a + 52), a + i(a + 56)
            if i(a + 84):
                block, data = i(a + i(a + 80)), a + i(a + i(a + 80) + 4)
            while not block and data > a and d[data] != 255 and d[data] < n:
                b, flags, p = d[data], d[data + 1], data + 4
                bone, step = bones + 216 * b, h(data + 2)
                if not flags & 0x10:                                    # 0x10: relative to another pose
                    if flags & 0x20:
                        v = struct.unpack_from("<Q", d, p)[0]
                        q = [((v >> k & 0x1FFFFF) - 1048576) / 1048576.5 for k in (0, 21, 42)]
                        rot[b] = _quat(q + [math.sqrt(max(0, 1 - sum(x * x for x in q))) * (-1 if v >> 63 else 1)])
                        p += 8
                    elif flags & 2:
                        x, y, z = struct.unpack_from("<3H", d, p)
                        q = [(x - 32768) / 32768, (y - 32768) / 32768, ((z & 0x7FFF) - 16384) / 16384]
                        rot[b] = _quat(q + [math.sqrt(max(0, 1 - sum(x * x for x in q))) * (-1 if z >> 15 else 1)])
                        p += 6

                    def first(o, scale):
                        v = [struct.unpack_from("<h", d, o + h(o + 2 * k) + 2)[0] if h(o + 2 * k) else 0 for k in range(3)]
                        return np.array(v) * f(scale, 3)
                    if flags & 1:
                        pos[b] = np.array(struct.unpack_from("<3e", d, p), float)
                    if flags & 8:
                        rot[b] = _euler(f(bone + 60, 3) + first(p, bone + 84))
                        p += 6
                    if flags & 4:
                        pos[b] = f(bone + 32, 3) + first(p, bone + 72)
                if not step:
                    break
                data += step
        world, out = [], []
        for b in range(n):
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = rot[b], pos[b]
            parent = i(bones + 216 * b + 4)
            world.append(world[parent] @ M if 0 <= parent < b else M)
            out.append(world[b] @ np.vstack([f(bones + 216 * b + 96, 12).reshape(3, 4), [0, 0, 0, 1]]))
        return np.array(out)

    def model_mesh(self, mdl, skin=0):
        """[(material candidates, positions Nx3, uvs Nx2, triangles Mx3)] at the first LOD."""
        p = norm(mdl)
        d, v, x = self.read(p), self.read(p[:-4] + ".vvd"), self.read(p[:-4] + ".dx90.vtx")
        i = lambda o: struct.unpack_from("<i", d, o)[0]
        n = struct.unpack_from("<i", v, 16)[0]
        nfix, fix, vstart = struct.unpack_from("<3i", v, 48)
        raw = np.frombuffer(v, "<f4", (len(v) - vstart) // 48 * 12, vstart).reshape(-1, 12)
        if nfix:
            f = np.frombuffer(v, "<i4", nfix * 3, fix).reshape(-1, 3)
            raw = np.vstack([raw[a:a + c] for lod, a, c in f if lod >= 0])
        raw = raw[:n]
        xyz, pose = raw[:, 4:7], self._pose(d)
        if pose is not None and not np.allclose(pose, np.eye(4), atol=1e-4):
            ids = np.ascontiguousarray(raw).view("u1").reshape(len(raw), 48)[:, 12:16].astype(int)
            h = np.hstack([xyz, np.ones((len(raw), 1))])
            xyz = sum(np.einsum("nij,nj->ni", pose[np.minimum(ids[:, k], len(pose) - 1)], h)[:, :3]
                      * np.where(k < ids[:, 3], raw[:, k], 0)[:, None] for k in range(3))
        mats = self.model_materials(p)
        nref, nfam, skins = i(220), i(224), i(228)
        table = np.frombuffer(d, "<i2", nref * nfam, skins).reshape(nfam, nref)
        out, base = [], 0
        nx, xo = struct.unpack_from("<ii", x, 28)
        for b in range(i(232)):
            bp, xb = i(236) + 16 * b, xo + 8 * b
            xm0 = xb + struct.unpack_from("<i", x, xb + 4)[0]
            for m in range(i(bp + 4)):
                mo = bp + i(bp + 12) + 148 * m
                vbase = i(mo + 84) // 48
                if m:
                    continue                                    # other bodygroup choices
                xm = xm0 + 8 * m
                xl = xm + struct.unpack_from("<i", x, xm + 4)[0]
                xme = xl + struct.unpack_from("<i", x, xl + 4)[0]
                for k in range(i(mo + 72)):
                    me = mo + i(mo + 76) + 116 * k
                    slot, voff = i(me), i(me + 12)
                    xk = xme + 9 * k
                    ng, go = struct.unpack_from("<ii", x, xk)
                    tris = []
                    for g in range(ng):
                        sg = xk + go + 25 * g
                        nv, vo, ni, io_ = struct.unpack_from("<4i", x, sg)
                        ids = np.frombuffer(x, "u1", nv * 9, sg + vo).reshape(nv, 9).astype(int)
                        ids = ids[:, 4] + 256 * ids[:, 5]
                        tris.append(ids[np.frombuffer(x, "<u2", ni, sg + io_)].reshape(-1, 3))
                    if tris:
                        t = np.vstack(tris) + vbase + voff
                        mat = mats[table[min(skin, nfam - 1), slot]] if slot < nref else []
                        out.append((mat, xyz, raw[:, 10:12], t))
        return out

    def texture(self, mats, size=128):
        """RGBA float array for the first of these materials that exists, or None."""
        from srctools.vtf import VTF
        for m in [mats] if isinstance(mats, str) else mats:
            m = norm(m)
            path = "materials/" + m + ".vmt"
            if m.endswith(".png") and "materials/" + m in self:
                from PIL import Image
                im = Image.open(io.BytesIO(self.read("materials/" + m))).convert("RGBA").resize((size, size))
                return np.asarray(im, float) / 255, {"$translucent": "1"}
            if path not in self:
                continue
            kv = self.vmt(path)
            if "include" in kv and norm(kv["include"]) in self:
                kv = {**self.vmt(norm(kv["include"])), **kv}
            t = "materials/" + norm(kv.get("$basetexture", "")).removesuffix(".vtf") + ".vtf"
            if t not in self:
                return None, kv
            v = VTF.read(io.BytesIO(self.read(t)))
            lvl = 0
            while lvl + 1 < v.mipmap_count and min(v.width, v.height) >> (lvl + 1) >= max(size, 4):
                lvl += 1
            v.load()
            fr = v.get(mipmap=lvl)
            return np.frombuffer(bytes(fr), "u1").reshape(fr.height, fr.width, 4) / 255.0, kv
        return None, {}
