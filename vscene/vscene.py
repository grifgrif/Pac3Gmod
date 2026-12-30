#!/usr/bin/env python3
"""Read, write and build Civil Networks mesh-editor scenes (*.vscene.dat). See FORMAT.md.

  python3 vscene.py dump  scene.vscene.dat           print the scene as JSON
  python3 vscene.py check scene.vscene.dat [pack.gma] strict parse + cross-check against its pack
"""
import hashlib, json, struct, sys
from dataclasses import dataclass, field

import gma

LIGHT_TAG = b"ELMH3:"


@dataclass
class Mesh:
    id: int                 # u16
    data: bytes             # raw JSON ("[]" in the only sample)
    gap: bytes              # 2 bytes, zero in the only sample
    blob: bytes             # packed geometry, see decode_quad()


@dataclass
class Scene:
    name: str
    content: bytes          # raw JSON: files the scene needs
    crcs: bytes = b""       # raw JSON {path:{crc}}; only autosaves carry it
    light_hash: str = "0" * 64
    camera: tuple = (0, 0, 0, 0, 0, 0)      # x y z pitch yaw roll
    settings: bytes = b"[]"
    gap: bytes = b"\0\0"
    meshes: list = field(default_factory=list)
    entities: bytes = b"[]"
    version: int = 2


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
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def block(self):
        return self.take(self.un("<I")[0])

    def str8(self):
        return self.take(self.un("B")[0]).decode()


def loads(data):
    r = Reader(data)
    version = r.un("B")[0]
    if version != 2:
        raise ValueError(f"unknown scene version {version}")
    name, content, crcs = r.str8(), r.block(), r.block()
    tag = r.take(6)
    if tag != LIGHT_TAG:
        raise ValueError(f"expected {LIGHT_TAG!r}, found {tag!r}")
    light = r.take(64).decode()
    camera = r.un(">6f")
    settings, gap = r.block(), r.take(2)
    meshes = []
    for _ in range(r.un("<H")[0]):
        meshes.append(Mesh(r.un("<H")[0], r.block(), r.take(2), r.block()))
    entities = r.block()
    if r.p != len(data):
        raise ValueError(f"{len(data) - r.p} unexpected trailing bytes")
    return Scene(name, content, crcs, light, camera, settings, gap, meshes, entities, version)


def dumps(s):
    def block(b):
        return struct.pack("<I", len(b)) + b
    name = s.name.encode()
    if len(name) > 255:
        raise ValueError("scene name is longer than 255 bytes")
    out = struct.pack("BB", s.version, len(name)) + name + block(s.content) + block(s.crcs)
    out += LIGHT_TAG + s.light_hash.encode() + struct.pack(">6f", *s.camera)
    out += block(s.settings) + s.gap + struct.pack("<H", len(s.meshes))
    for m in s.meshes:
        out += struct.pack("<H", m.id) + block(m.data) + m.gap + block(m.blob)
    out += block(s.entities)
    loads(out)      # catches fixed-width fields of the wrong size
    return out


def decode_quad(blob):
    """Decode the known part of a mesh blob. `flags` and `tail` are not understood."""
    r = Reader(blob)
    out = {"version": r.un("B")[0], "hash": r.take(64).decode(), "unknown0": r.take(13).hex()}
    out["strings"] = [r.str8() for _ in range(r.un("B")[0])]
    out["verts"] = [r.un(">3f") for _ in range(r.un(">H")[0])]
    faces = r.un(">H")[0]
    if faces != 1:
        raise ValueError("only single-face meshes have been seen; layout beyond that is unknown")
    out["face"] = r.un(f">{r.un('B')[0]}H")          # 1-based
    out["flags"] = r.take(11).hex()
    out["uvs"] = [r.un(">2f") for _ in range(r.un("B")[0])]
    out["angle"], out["axis_u"], out["axis_v"] = r.un(">3f"), r.un(">3f"), r.un(">3f")
    out["tail"] = r.take(len(blob) - r.p).hex()
    return out


def compact(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def content_block(paths):
    """List the pack's files the way the editor does. The editor's own `hash` recipe is
    unknown, so ours is a stable fingerprint of the list, not a value it would compute."""
    groups = {"materials": {}, "models": {}, "textures": {}}
    for p in sorted(paths):
        key = "textures" if p.endswith(".vtf") else "materials" if p.endswith(".vmt") else "models"
        groups[key][p] = "GAME"
    return compact({"sounds": [], "errors": [],
                    "hash": hashlib.sha256("\n".join(sorted(paths)).encode()).hexdigest(),
                    "empty": not paths, "hasErrors": False,
                    **{k: v or [] for k, v in groups.items()}})


def prop(model, mins, maxs, pos, angles=(0, 0, 0), targetname=None):
    e = {"Angles": list(angles), "st_model": model, "Mins": list(mins), "Maxs": list(maxs),
         "key": "prop", "Pos": list(pos)}
    if targetname:
        e["st_targetname"] = targetname
    return e


def check(scene_path, gma_path=None):
    raw = open(scene_path, "rb").read()
    s = loads(raw)
    if dumps(s) != raw:
        raise ValueError("scene does not survive a round trip")
    content, ents = json.loads(s.content), json.loads(s.entities)
    listed = {p for g in ("materials", "models", "textures") for p in content[g]}
    problems = []
    for i, e in (ents or {}).items():
        if e.get("st_model") and e["st_model"] not in listed:
            problems.append(f"entity {i}: {e['st_model']} is not in the content list")
    if gma_path:
        files = gma.read(open(gma_path, "rb").read())
        if set(files) != listed:
            problems.append(f"pack and scene list differ: {sorted(set(files) ^ listed)}")
        for p, v in (json.loads(s.crcs) if s.crcs else {}).items():
            if p in files and gma.crc(files[p]) != int(v["crc"]):
                problems.append(f"CRC mismatch: {p}")
    return s, problems


def main(argv):
    if len(argv) < 2 or argv[0] not in ("dump", "check"):
        sys.exit(__doc__)
    s, problems = check(argv[1], argv[2] if argv[0] == "check" and len(argv) > 2 else None)
    if argv[0] == "dump":
        meshes = []
        for m in s.meshes:
            try:
                geo = decode_quad(m.blob)
            except ValueError as e:
                geo = {"error": str(e), "raw": m.blob.hex()}
            meshes.append({"id": m.id, "data": json.loads(m.data), "geometry": geo})
        print(json.dumps({"name": s.name, "content": json.loads(s.content),
                          "crcs": json.loads(s.crcs) if s.crcs else None,
                          "light_hash": s.light_hash, "camera": s.camera,
                          "settings": json.loads(s.settings), "meshes": meshes,
                          "entities": json.loads(s.entities)}, indent=2))
    print("\n".join(problems) if problems else "OK", file=sys.stderr)
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
