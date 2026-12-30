# `.vscene.dat` format, version 2

Worked out from five saved files. No editor source was available, so anything marked
**unknown** is exactly that. Nothing is compressed or encrypted.

`block` = u32 little-endian length + that many bytes of JSON (length 0 = absent).
The container is little-endian; packed floats and mesh geometry are **big-endian**.

| Field | Type | Notes |
|---|---|---|
| version | u8 | `2` |
| name | u8 length + text | autosaves append `_autosave` |
| content | block | files the scene needs, see below |
| crcs | block | `{path: {"crc": n}}`, plain CRC32 of each file. Only seen in autosaves of scenes with a pack |
| light tag | 70 bytes | `ELMH3:` + 64 hex digits. **Recipe unknown**; does not change with name, camera or CRC block |
| camera | 6 × f32 BE | x, y, z, pitch, yaw, roll |
| settings | block | lighting and spawn settings; `[]` when untouched |
| gap | 2 bytes | always 0, **unknown** |
| mesh count | u16 | |
| meshes | | u16 id, block (`[]`), 2 zero bytes (**unknown**), u32 length + geometry |
| entities | block | `{"id": {...}}`; `[]` when empty |

**content**: `sounds`, `errors`, `hash`, `empty`, `hasErrors`, then `materials`, `models`, `textures`
as `{path: source}` (`[]` when empty). Source is `GAME` or `WORKSHOP`. How `hash` is computed is **unknown**.

**entities** (only props have been seen): `key` = `"prop"`, `st_model`, `Pos`, `Angles`
(pitch, yaw, roll), `Mins`/`Maxs`, optional `st_targetname`. Bounds are model-space in manual saves
and world-space in autosaves. No sample has a rotated prop, so the angle order (normal GMod
convention) and the bounds of rotated props are assumptions.

**geometry** (one sample, a single quad): u8 `6`; 64 hex hash (**unknown**); 13 zero bytes (**unknown**);
u8 count + u8-length strings (material, surface property); u16 vertex count + 3 × f32 each;
u16 face count; per face u8 corner count + u16 **1-based** indices; 11 flag bytes (**unknown**);
u8 UV count + 2 × f32 each; an angle and two texture axes (3 × f32 each); 6 zero bytes (**unknown**).

One quad cannot show how faces repeat, so `vscene.py` keeps geometry as raw bytes and does not
create new meshes. To go further, save a scene with a cube that has a different material on two sides.

**.gma packs**: standard version 3. The editor stores any file CRC above 2^31 as exactly 2^31 and
0 as the final CRC. Ours are the true values.

## Building a scene

```bash
pip install numpy scipy pillow srctools
```

```bash
python3 build.py teapot/teapot.obj --name teapot --width 32 --out teapot
```

This writes the pack (`teapot.gma`) and two scenes: one teapot at the origin, and `teapot-tools`
with five rotated, named copies. The hashes in the scenes are placeholders of the right shape.

Settings are left at `[]`. If a scene opens but will not spawn, add `--settings-from real.vscene.dat`
to copy them from a scene that works.

```bash
python3 test_vscene.py path/to/folder/with/real/saves
```

## Testing the pack in your own GMod

Copy `teapot.gma` into the `garrysmod/` folder, start a single-player map, then in the console:

```
lua_run print(game.MountGMA("teapot.gma"))
```

```
gm_spawn models/teapot/teapot.mdl
```

The first line should print `true` and a table. The second should drop a blue checkered teapot you can pick up.
