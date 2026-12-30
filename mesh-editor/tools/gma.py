"""Garry's Mod addon archives (.gma)."""
import struct, zlib


def crc(b):
    return zlib.crc32(b) & 0xFFFFFFFF


def write(files, name, author, description="description"):
    out = b"GMAD" + struct.pack("<bQQ", 3, 0, 0) + b"\0"
    for s in (name, description, author):
        out += s.encode() + b"\0"
    out += struct.pack("<i", 1)
    for i, p in enumerate(sorted(files), 1):
        if p != p.lower() or "\\" in p:
            raise ValueError(f"bad path for a GMA: {p}")
        out += struct.pack("<I", i) + p.encode() + b"\0" + struct.pack("<qI", len(files[p]), crc(files[p]))
    out += struct.pack("<I", 0) + b"".join(files[p] for p in sorted(files))
    return out + struct.pack("<I", crc(out))


def stored_ok(stored, data):
    """The editor clamps CRCs above 2^31 to exactly 2^31, so accept that too."""
    return stored == crc(data) or (stored == 0x80000000 and crc(data) > stored)


def read(d):
    if d[:5] != b"GMAD\x03":
        raise ValueError("not a version 3 GMA")
    p = 21

    def cstr():
        nonlocal p
        e = d.index(b"\0", p)
        s, p = d[p:e].decode(), e + 1
        return s
    while cstr():
        pass
    cstr(), cstr(), cstr()
    p += 4
    entries = []
    while True:
        n = struct.unpack_from("<I", d, p)[0]
        p += 4
        if not n:
            break
        path = cstr()
        entries.append((path, *struct.unpack_from("<qI", d, p)))
        p += 12
    files = {}
    for path, size, stored in entries:
        files[path] = d[p:p + size]
        if len(files[path]) != size:
            raise ValueError(f"truncated file {path}")
        if not stored_ok(stored, files[path]):
            raise ValueError(f"CRC mismatch in pack: {path}")
        p += size
    if len(d) != p + 4 or struct.unpack_from("<I", d, p)[0] not in (0, crc(d[:p])):
        raise ValueError("bad trailer")
    return files
