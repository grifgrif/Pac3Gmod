# `.vscene.dat` format, scene version 2

Worked out from ten real files, 211 meshes in all, which `tools/vscene.py` rebuilds byte for byte. No editor
source was available: anything marked **unknown** is exactly that. Nothing is compressed or encrypted.

`block` = u32 little-endian length + that many bytes of JSON (length 0 = absent). `[]` is an empty table.
The container is little-endian; floats and mesh geometry are **big-endian**.

| Field | Type | Notes |
|---|---|---|
| version | u8 | `2` |
| name | u8 length + text | autosaves append `_autosave` |
| content | block | files the scene needs |
| crcs | block | `{path: {"crc": n}}`, CRC32 of each file. Only in autosaves of scenes with a pack |
| light tag | 70 bytes | `ELMH3:` + 64 hex digits. **Recipe unknown**; any value is accepted |
| camera | 6 x f32 BE | x, y, z, pitch, yaw, roll |
| settings | block | lighting and spawn settings; `[]` when untouched |
| groups | u16 count + entries | u16 id, u16 parent id (0 = none), u8 kind |
| meshes | u16 count + entries | u16 id, block, u16 group id (0 = none), u32 length + geometry |
| entities | block | `{"id": {...}}`; an entity's group is `groupID` |

**Groups.** Kind 0 is a plain group (contents in world coordinates), 1 a prefab definition (contents relative
to its origin), 2 a prefab instance, which adds u16 definition id and 6 x f32 BE (x, y, z, pitch, yaw, roll).

**Content.** `sounds`, `errors`, `hash`, `empty`, `hasErrors`, `materials`, `models`, `textures`; the four lists
are `{path: "GAME" or "WORKSHOP"}`. The recipe for `hash` is **unknown**; any value is accepted.
Materials starting with `vwar/` ship with the editor and are never listed.

**Mesh JSON** seen: `collisions` true, `lightBlocking` 0.8, `voiceMode` "passthrough", `eColor`, `smoothAngle`.

## Geometry (all big-endian)

| Field | Type |
|---|---|
| version | u8: 6, 7 or 9 |
| hash | 64 hex digits, recipe **unknown** |
| origin | 3 x f32, the mean of the vertices |
| strings | u16 count, each u8 length + text: materials, then surface properties |
| vertices | u16 count, 3 x f32 each |
| faces | u16 count, each: u8 corners, corners x u16 vertex, u8 material slot |
| material slots | u8 count, each u16 string |
| surface properties | u8 count, each u16 material string, u16 property string (any order) |
| face mapping | u16 count, each: u8 corners, corners x (f32 u, f32 v), angle 3 x f32, U axis 3 x f32, V axis 3 x f32, u8 has shift [2 x f32], u8 has scale [2 x f32], and in version 9 one more u8 (seen 0, **unknown**) |
| smoothing | u16 count, each u16 face, 24-bit mask of smoothing groups |
| displacements | u16 count, see below |

Indices count from 1. Corners run **clockwise seen from the visible side**; normal n = -(P1-P0) x (P2-P0).
Faces may share vertices or not.

Default texture axes: walls U = normalize(n x up), floors U = (-1,0,0), ceilings U = (1,0,0); V = U x n. The angle
has forward U and up V. With shift s and scale k:

```
u = -(P . U) / (128 k.x) + s.x / 128        v = (P . V) / (128 k.y) + s.y / 128
```

One repeat is 128 units whatever the texture's size. v grows upwards. Faces moved with texture lock carry
other constants, so the stored u, v are what counts.

**Displacement**: u16 face, u8 power (3 or 4), u8 flags (0x80 = offsets along the normal only), 5 zero bytes,
f32 1.0, then (2^power + 1)^2 points of 1 or 3 u16, biased by 32768. Point (i, j) lies at bilinear position
i along P0-P1 reversed order `P[[0,3,2,1]]`, j along the other side. Units per integer: **unknown**.

## Entities

`key`, `Pos`, `Angles` always; `Mins`/`Maxs` (model-space in manual saves, world-space in autosaves) optional.
The model's *hull* box from the .mdl header is what the editor stores there, even when it does not match the
visible model. Fields left at their default are not saved. Field list: `CLAUDE.md`.

## Packs

Standard version 3 `.gma`. The editor stores any file CRC above 2^31 as exactly 2^31, and 0 as the final CRC.
Ours are the true values. A pack holds every model (`.mdl .vvd .dx90.vtx .phy`), all their skins' materials,
textures and sounds.

## Tests

```bash
python tools/test_kit.py
python tools/test_vscene.py path/to/folder/with/real/saves
```
