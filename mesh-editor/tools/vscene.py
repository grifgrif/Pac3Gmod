#!/usr/bin/env python3
"""Read, write and check VWar Mesh Scene Editor files (*.vscene.dat). Layout: ../FORMAT.md

  python vscene.py dump  scene.vscene.dat            print the whole scene as JSON
  python vscene.py check scene.vscene.dat [pack.gma]  strict parse, sanity checks, compare with pack
"""
import hashlib, json, struct, sys
from dataclasses import dataclass, field

import gma

LIGHT_TAG = b"ELMH3:"
GROUP, PREFAB, INSTANCE = 0, 1, 2


@dataclass
class Group:
    id: int
    parent: int = 0
    kind: int = GROUP
    prefab: int = 0                     # INSTANCE only: id of the PREFAB it copies
    transform: tuple = (0,) * 6         # INSTANCE only: x y z pitch yaw roll


@dataclass
class Mesh:
    id: int
    data: bytes                         # raw JSON, e.g. {"collisions":true}
    group: int
    blob: bytes                         # packed geometry: unpack_mesh / pack_mesh


@dataclass
class Scene:
    name: str
    content: bytes
    crcs: bytes = b""
    light_hash: str = "0" * 64
    camera: tuple = (0, 0, 0, 0, 0, 0)
    settings: bytes = b"[]"
    groups: list = field(default_factory=list)
    meshes: list = field(default_factory=list)
    entities: bytes = b"[]"
    version: int = 2


@dataclass
class Face:
    verts: list                         # 1-based indices, clockwise seen from the visible side
    slot: int                           # 1-based index into Geometry.materials
    uvs: list
    angle: tuple
    axis_u: tuple
    axis_v: tuple
    shift: tuple = None
    scale: tuple = None
    extra: int = 0                      # version 9 only, meaning unknown


@dataclass
class Geometry:
    origin: tuple
    verts: list
    faces: list
    materials: list                     # [(material, surface property)]
    smoothing: list = field(default_factory=list)       # [(face number, 24-bit mask)]
    displacements: bytes = b"\0\0"      # raw, see FORMAT.md
    strings: list = None
    version: int = 6
    hash: str = ""
    pair_order: list = None


class Reader:
    def __init__(self, data):
        self.d, self.p = data, 0

    def take(self, n):
        if self.p + n > len(self.d):
            raise ValueError(f"truncated: need {n} bytes at offset {self.p}")
        r = self.d[self.p:self.p + n]
        self.p += n
        return r

    def un(self, fmt):
        r = struct.unpack(fmt, self.take(struct.calcsize(fmt)))
        return r if len(r) > 1 else r[0]

    def block(self):
        return self.take(self.un("<I"))

    def str8(self):
        return self.take(self.un("B")).decode()


def loads(data):
    r = Reader(data)
    version = r.un("B")
    if version != 2:
        raise ValueError(f"unknown scene version {version}")
    name, content, crcs = r.str8(), r.block(), r.block()
    tag = r.take(6)
    if tag != LIGHT_TAG:
        raise ValueError(f"expected {LIGHT_TAG!r}, found {tag!r}")
    light, camera, settings = r.take(64).decode(), r.un(">6f"), r.block()
    groups = []
    for _ in range(r.un("<H")):
        g = Group(*r.un("<HHB"))
        if g.kind == INSTANCE:
            g.prefab, g.transform = r.un("<H"), r.un(">6f")
        elif g.kind not in (GROUP, PREFAB):
            raise ValueError(f"unknown group kind {g.kind}")
        groups.append(g)
    meshes = [Mesh(r.un("<H"), r.block(), r.un("<H"), r.block()) for _ in range(r.un("<H"))]
    entities = r.block()
    if r.p != len(data):
        raise ValueError(f"{len(data) - r.p} unexpected trailing bytes")
    return Scene(name, content, crcs, light, camera, settings, groups, meshes, entities, version)


def dumps(s):
    def block(b):
        return struct.pack("<I", len(b)) + b
    name = s.name.encode()
    if len(name) > 255:
        raise ValueError("scene name is longer than 255 bytes")
    out = struct.pack("BB", s.version, len(name)) + name + block(s.content) + block(s.crcs)
    out += LIGHT_TAG + s.light_hash.encode() + struct.pack(">6f", *s.camera) + block(s.settings)
    out += struct.pack("<H", len(s.groups))
    for g in s.groups:
        out += struct.pack("<HHB", g.id, g.parent, g.kind)
        if g.kind == INSTANCE:
            out += struct.pack("<H", g.prefab) + struct.pack(">6f", *g.transform)
    out += struct.pack("<H", len(s.meshes))
    for m in s.meshes:
        out += struct.pack("<H", m.id) + block(m.data) + struct.pack("<H", m.group) + block(m.blob)
    out += block(s.entities)
    loads(out)      # catches fixed-width fields of the wrong size
    return out


def unpack_mesh(blob):
    r = Reader(blob)
    version, digest = r.un("B"), r.take(64).decode()
    if version not in (6, 7, 9):
        raise ValueError(f"unknown mesh version {version}")
    origin = r.un(">3f")
    strings = [r.str8() for _ in range(r.un(">H"))]
    verts = [r.un(">3f") for _ in range(r.un(">H"))]
    head = []
    for _ in range(r.un(">H")):
        n = r.un("B")
        head.append(([r.un(">H") for _ in range(n)], r.un("B")))
    slots = [r.un(">H") for _ in range(r.un("B"))]
    pairs = dict(r.un(">HH") for _ in range(r.un("B")))      # stored in any order
    mats = [(strings[i - 1], strings[pairs[i] - 1] if i in pairs else None) for i in slots]
    if r.un(">H") != len(head):
        raise ValueError("face count mismatch")
    faces = []
    for ix, slot in head:
        n = r.un("B")
        if n != len(ix):
            raise ValueError("UV count mismatch")
        f = Face(ix, slot, [r.un(">2f") for _ in range(n)], r.un(">3f"), r.un(">3f"), r.un(">3f"))
        f.shift = r.un(">2f") if r.un("B") else None
        f.scale = r.un(">2f") if r.un("B") else None
        if version >= 9:
            f.extra = r.un("B")
        faces.append(f)
    smoothing = [(r.un(">H"), int.from_bytes(r.take(3), "big")) for _ in range(r.un(">H"))]
    return Geometry(origin, verts, faces, mats, smoothing, r.take(len(blob) - r.p),
                    strings, version, digest, [strings[i - 1] for i in pairs])


def pack_mesh(g):
    """The editor's own hash recipe is unknown. When `hash` is empty we store a SHA-256 of the
    geometry, which has the right shape and changes whenever the mesh does."""
    p = struct.pack
    strings = g.strings
    if strings is None:
        strings = list(dict.fromkeys([m for m, _ in g.materials] + [s for _, s in g.materials]))
    index = {s: i + 1 for i, s in enumerate(strings)}
    out = p(">3f", *g.origin) + p(">H", len(strings))
    for s in strings:
        out += p("B", len(s.encode())) + s.encode()
    out += p(">H", len(g.verts)) + b"".join(p(">3f", *v) for v in g.verts) + p(">H", len(g.faces))
    for f in g.faces:
        out += p(f">B{len(f.verts)}HB", len(f.verts), *f.verts, f.slot)
    out += p("B", len(g.materials)) + b"".join(p(">H", index[m]) for m, _ in g.materials)
    props = {m: s for m, s in g.materials if s is not None}
    paired = [(m, props[m]) for m in g.pair_order or props]
    out += p("B", len(paired)) + b"".join(p(">HH", index[m], index[s]) for m, s in paired)
    out += p(">H", len(g.faces))
    for f in g.faces:
        out += p("B", len(f.uvs)) + b"".join(p(">2f", *uv) for uv in f.uvs)
        out += p(">9f", *f.angle, *f.axis_u, *f.axis_v)
        for v in (f.shift, f.scale):
            out += b"\0" if v is None else b"\1" + p(">2f", *v)
        if g.version >= 9:
            out += p("B", f.extra)
    out += p(">H", len(g.smoothing))
    for face, mask in g.smoothing:
        out += p(">H", face) + mask.to_bytes(3, "big")
    out += g.displacements
    return bytes([g.version]) + (g.hash or hashlib.sha256(out).hexdigest()).encode() + out


def displacements(raw):
    """[(face number, power, grid)] with grid[u][v] = raw integer offsets, 1 value (along the face
    normal) or 3 (x y z). The units per integer are unknown."""
    r = Reader(raw)
    out = []
    for _ in range(r.un(">H")):
        face, power, flags = r.un(">HBB")
        r.take(9)
        n, c = 2 ** power + 1, 1 if flags & 0x80 else 3
        v = struct.unpack(f">{n * n * c}H", r.take(2 * n * n * c))
        out.append((face, power, [[[x - 32768 for x in v[(u * n + w) * c:(u * n + w + 1) * c]]
                                   for w in range(n)] for u in range(n)]))
    if r.p != len(raw) and out:     # version 9 meshes carry 9 more bytes of unknown meaning
        raise ValueError("trailing displacement bytes")
    return out


def compact(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def content_block(paths):
    """List the pack's files the way the editor does. `hash` is our own fingerprint: the editor's
    recipe is unknown, and it accepts ours."""
    groups = {"sounds": {}, "materials": {}, "models": {}, "textures": {}}
    for p in sorted(paths):
        ext = p.rsplit(".", 1)[-1]
        key = ("sounds" if p.startswith("sound/") else "textures" if ext in ("vtf", "png")
               else "materials" if ext == "vmt" else "models")
        groups[key][p] = "GAME"
    return compact({"sounds": groups["sounds"] or [], "errors": [],
                    "hash": hashlib.sha256("\n".join(sorted(paths)).encode()).hexdigest(),
                    "empty": not paths, "hasErrors": False,
                    **{k: groups[k] or [] for k in ("materials", "models", "textures")}})


def listed_files(s):
    c = json.loads(s.content)
    return {p for g in ("sounds", "materials", "models", "textures") for p in c[g]}


def check(scene_path, gma_path=None):
    raw = open(scene_path, "rb").read()
    s = loads(raw)
    problems = []
    if dumps(s) != raw:
        problems.append("scene does not survive a round trip")
    listed = {p.lower().replace("\\", "/") for p in listed_files(s)}
    ids = {g.id: g for g in s.groups}
    ents = json.loads(s.entities) or {}
    if len(ids) != len(s.groups) or len({m.id for m in s.meshes}) != len(s.meshes):
        problems.append("duplicate group or mesh id")
    for g in s.groups:
        if g.parent and g.parent not in ids:
            problems.append(f"group {g.id}: parent {g.parent} does not exist")
        if g.kind == INSTANCE and (g.prefab not in ids or ids[g.prefab].kind != PREFAB):
            problems.append(f"instance {g.id}: {g.prefab} is not a prefab")
    for m in s.meshes:
        geo = unpack_mesh(m.blob)
        if pack_mesh(geo) != m.blob:
            problems.append(f"mesh {m.id} does not survive a round trip")
        if m.group and m.group not in ids:
            problems.append(f"mesh {m.id}: group {m.group} does not exist")
        for k, f in enumerate(geo.faces, 1):
            if min(f.verts) < 1 or max(f.verts) > len(geo.verts) or not 1 <= f.slot <= len(geo.materials):
                problems.append(f"mesh {m.id} face {k}: index out of range")
    names = {e.get("st_targetname") for e in ents.values()}
    for i, e in ents.items():
        model = e.get("st_model")
        if model and model.lower() not in listed:
            problems.append(f"entity {i} ({e['key']}): {model} is not in the content list")
        if e.get("groupID") and e["groupID"] not in ids:
            problems.append(f"entity {i}: group {e['groupID']} does not exist")
        for o in e.get("outputs") or []:
            if o.get("target") and o["target"] not in names:
                problems.append(f"entity {i} ({e['key']}): output target {o['target']!r} does not exist")
    if gma_path:
        files = gma.read(open(gma_path, "rb").read())
        if {p.lower() for p in files} != listed:
            problems.append(f"pack and scene list differ: {sorted({p.lower() for p in files} ^ listed)[:10]}")
        for p, v in (json.loads(s.crcs) if s.crcs else {}).items():
            if p in files and gma.crc(files[p]) != int(v["crc"]):
                problems.append(f"CRC mismatch: {p}")
    return s, problems


def to_json(s):
    meshes = []
    for m in s.meshes:
        g = unpack_mesh(m.blob)
        meshes.append({"id": m.id, "group": m.group, "data": json.loads(m.data), "origin": g.origin,
                       "materials": g.materials, "verts": g.verts,
                       "faces": [{"verts": f.verts, "slot": f.slot, "uvs": f.uvs, "angle": f.angle,
                                  "u": f.axis_u, "v": f.axis_v, "shift": f.shift, "scale": f.scale}
                                 for f in g.faces],
                       "smoothing": g.smoothing,
                       "displaced_faces": [(a, b) for a, b, _ in displacements(g.displacements)]})
    return {"name": s.name, "camera": s.camera, "settings": json.loads(s.settings),
            "groups": [vars(g) for g in s.groups], "entities": json.loads(s.entities),
            "meshes": meshes, "content": json.loads(s.content)}


def main(argv):
    if len(argv) < 2 or argv[0] not in ("dump", "check"):
        sys.exit(__doc__)
    s, problems = check(argv[1], argv[2] if argv[0] == "check" and len(argv) > 2 else None)
    if argv[0] == "dump":
        print(json.dumps(to_json(s), indent=1))
    print("\n".join(problems) if problems else "OK", file=sys.stderr)
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
