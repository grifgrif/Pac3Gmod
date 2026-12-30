# Building for the VWar Mesh Scene Editor (Garry's Mod)

You are in a folder that lets you build scenes for a Garry's Mod server's **mesh editor**: rooms, labs,
bunkers, outdoor sites, with working doors, keycard scanners, lights and props. The user describes a
build; you write a short Python script with the kit in `tools/`, look at rendered pictures of it, fix it,
and hand over two files they import in the editor:

- `builds/<name>.vscene.dat`: the scene
- `builds/<name>.gma`: the models, textures and sounds it uses

You cannot run the game or the editor here. The previews and checks are your only eyes, so use them.

## What is in the folder

| Path | What it is |
|---|---|
| `tools/kit.py` | The builder. Everything you normally need |
| `tools/preview.py` | Draws a scene, or single models, to PNG |
| `tools/check_build.py` | Finds mistakes in a finished scene: flicker, blocked paths, sunk props, dark spots |
| `tools/vscene.py` | Reads, dumps and checks `.vscene.dat` files |
| `tools/import_obj.py` | Turns an OBJ model into a prop pack |
| `tools/make_catalog.py` | Rebuilds `catalog/` after new packs are added |
| `packs/` | `.gma` packs saved by the editor. **The source of every model, texture and sound** |
| `catalog/` | What the packs hold: `models.json`, `materials.json`, `sounds.json`, pictures in `sheets/` |
| `references/scenes/` | Real builds, by people, that work on the server |
| `references/entity_examples.json` | Real entities of every type, copied from those builds |
| `examples/small_lab.py` | A complete small build: start from this one |
| `examples/*.py` | Larger ones: `keter_cell` (airlock, lockdown, observation window), `staff_canteen` (kitchen, office), `snow_outpost` (outdoors), `d_block` (two floors, catwalk, custom models) |
| `builds/` | Your scripts and output go here |
| `FORMAT.md` | The file format, only needed if you change the tools |

Setup, once: `pip install -r tools/requirements.txt`. If `packs/` is empty, ask the user to copy their
`.gma` files into it: without them you can only use untextured materials.

## Workflow

1. **Understand the request.** If it names a style ("like the biowing"), render that reference first.
   Decide a floor plan with real numbers before writing code. Only ask the user about things you cannot
   sensibly decide; say what you assumed.
2. **Pick assets by looking.** Search `catalog/models.json` (each model has a short description), open the
   pictures in `catalog/sheets/`, and draw the ones you are unsure about from all sides with their skins:
   `python tools/preview.py --model props_office/partition_36x48.mdl --out m.png`. Never invent a path:
   `save()` refuses anything that is not in a pack.
3. **Write** `builds/<name>.py`, starting from `examples/small_lab.py`. Keep the script: it is how the
   build gets changed later.
4. **Run it**, and fix everything it prints as `PROBLEM` or `not in any pack`.
5. **Check it** with `check_build.py`, including a walk from the entrance to every room. Read each line and
   decide: a cart sunk 2 units is fine, a cone that blocks the only way in is not.
6. **Look at it**: an overview, a top view, and pictures from inside *every* room at eye height (floor + 64),
   once plain, once with `--light`, once with `--open`. Stand where players will stand, clear of furniture.
   Be critical: props floating, facing the wrong way or half in a wall; signs hidden behind furniture;
   doors that open into something; stretched or cut-off textures; dark or bare rooms; lamps that look switched
   off. Look at stairs, platforms and counters from behind and below too: skipped faces leave see-through holes.
7. Repeat until it holds up next to the references. Then tell the user which two files to import, what is
   in the build, and anything you could not check.

```bash
python builds/my_room.py
python tools/check_build.py builds/my_room.vscene.dat --walk 192,40,0 --to office=500,100,0 lab=60,400,0
python tools/preview.py builds/my_room.vscene.dat --view iso top --cut 126 --out builds/over.png
python tools/preview.py builds/my_room.vscene.dat --view 192,40,64,0,90 500,60,64,10,45 --light --open --out builds/inside.png
```

- `--view x,y,z,pitch,yaw` stands at a point; several views become one labelled picture. Positive pitch looks
  **down**. Six views with `--light` take 10 to 30 seconds; run large sets in the background.
- `--cut Z` removes everything above the absolute height Z, for looking into rooms with ceilings.
- Without `--light` everything is evenly lit, also rooms that will be **black** in the game. `--light` is a rough
  guess without shadows, so light leaks through walls, and `environment_light` is an even glow under open sky; trust it for mood and dark corners, not for exact brightness.
- `check_build.py` lists what it cannot see at its top. Start `--walk` just inside the entrance, on a floor.
- Neither picture shows flicker, reflections or real glass clarity.

## Space, units, directions

- 1 unit = 1 inch (about 2.5 cm). x = east, y = north, z = up.
- Angles are `(pitch, yaw, roll)`: yaw 0 looks along +x, 90 along +y, 180 along -x, 270 along -y. Pitch 90 looks down.
- A player is 32 wide and 72 tall, eyes at 64, and climbs steps up to 18. Leave walkways at least 64 wide, 96 is comfortable.
- Build near (0, 0, 0) with the main floor at a round height. The user places the finished scene on the map from the editor.
- Anything thin laid on a surface (stripe, mat, poster made of faces) goes 0.5 above it, and frames 1 past the
  edge they cover. Two surfaces in the same plane flicker.
- Snap walls to a grid of 8 or 16, best 64 or 128: textures repeat every 128 units, so those sizes line up.

What the reference builds do, measured:

| Thing | Usual value |
|---|---|
| Ceiling height | 128 in labs and bunks, 104 to 176 in others; halls up to 224 |
| Wall thickness | 8 (or none: many walls are single faces, seen from inside only) |
| Keycard scanner / button height above the floor | 44 to 54 |
| Ceiling lamp light | `point_light` 90 to 130 above the floor, radius 200, brightness 100 |
| Spot lights | brightness 130 to 200, outer angle 53 to 85, pointing down |
| Light colour | slightly warm (243, 235, 175) or cool (179, 215, 236), rarely pure white |
| Texture scale | nearly always 1; see `usual_scale` in the catalogue |
| Faces per mesh | about 5; the largest has 403 |

## The kit

Read the docstrings in `tools/kit.py`; this is the map.

```python
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
from kit import Build, out, NODRAW, CLIP, DEV
b = Build("my_room", packs=[HERE + "/../packs"])       # the name becomes the file name
...
b.save(HERE)
```

**Geometry**

| Call | Use |
|---|---|
| `b.room(lo, hi, wall, floor, ceiling, doors=, windows=, sides=, outside=)` | A whole room. `lo`/`hi` are the **inside** corners |
| `m = b.mesh()` ... `b.add(m)` | Your own mesh; chain any of the calls below. `b.add(m, collisions=False)` to walk through |
| `m.wall(start, end, height, mat, openings=, back=, thickness=)` | Free wall; the front is on the **left** when walking start to end. `start` and `end` lie on the front face, the thickness goes behind it |
| `m.box(lo, hi, mat, inside=, skip=)` | Block, platform, beam. `mat` can be a dict: `{"top": a, "side": b}` |
| `m.stairs(start, "north", width, rise, steps, mat)` | Solid stairs |
| `m.cylinder(center, radius, height, mat)`, `m.prism(outline, z0, z1, mat)` | Columns, tanks, odd shapes |
| `m.beam(a, b, width, mat, height=)`, `m.pipe(a, b, radius, mat)` | Bars and pipes between any two points |
| `m.trim(center, wall, width, height, mat, thickness=, bottom=)` | Frame around a door or window opening, both sides |
| `b.window(center, wall, width, height, bottom, glass, frame)` | Frame and pane for a `windows=` opening |
| `m.railing(points, mat, height=42)` | Handrail with posts, also along stairs |
| `m.rect(lo, hi, mat, facing)`, `m.face(points, mat, facing)` | Single one-sided faces, ramps |

Every face call takes `scale=`, `shift=(x, y)`, `rotate=`, `fit=True` (stretch one copy over the face) and
`smooth=1` (shade as one round surface). `b.room` also takes `wall_kw=`, `floor_kw=`, `ceiling_kw=` for one part only.
A `usual_scale` of 0.1 or so in the catalogue comes from thin strips; for a panel start at 0.25 to 1.

Rules that matter:

- **Faces are one-sided.** You see them only from the side they face; `facing` decides it.
- **Rooms sharing a wall:** leave a gap of exactly the wall thickness between their insides, and leave the
  shared side out of `sides` in one of them (`sides="new"` = no south wall). Two walls or floors in the
  same place flicker. Doors and windows are given to the room that owns the wall. If the room that gave up
  its side is longer than the other one, close the rest with `m.wall`, as `small_lab.py` does.
  Alternative without patching: give every room all its walls and leave 16 between them; then cut the door in
  both rooms and centre it in the gap. This also allows a different finish on each side.
- Give openings a plain `edge=` material or a `trim`: a wall texture with painted bands looks wrong inside them.
- A door above the floor of a sunken room is a `windows=` entry with a bottom height.
- `thickness=` counts for all walls of a room. If you thicken one wall with a second `m.wall` behind it, its opening
  has no floor there: add a sill box.
- Two floors: put the upper room's floor (its slab is `thickness` below its `lo` height) exactly on top of the lower
  room's walls, and leave out one of ceiling and floor. `d_block` shows this with a catwalk and stairs.
- Openings: `doors=[(side, centre, width, height)]`, `windows=[(side, centre, width, height, bottom)]`;
  `centre` is a world x for north/south walls and a world y for east/west.
- Glass is a thin box with a `see_through` material and `lightBlocking=0`. `agency/glass/glass01` is the
  lightest (white stripes), `glass/unbreakable_glass_a_01` has wire mesh, `resort/glass/glass01a` is dark grey and hides
  about three quarters. How clear they look in the game is untested.
- `NODRAW` hides a face, `CLIP` is an invisible wall for players, `DEV` is plain grey. These need no pack.
- `b.surfaceprop` (footstep sounds) is filled in from the catalogue.

**Groups and prefabs**

`with b.group():` puts everything created inside in one editor group: use one per room.
`with b.prefab() as p:` builds something once around (0, 0, 0); `b.place(p, pos, angles)` copies it. Use
prefabs for whatever repeats: lamp + light, desk set, cell. Entities with a `name` inside a prefab get the
same name in every copy, so an output would reach all of them: keep named doors out of prefabs you place twice.

**Props**

`b.prop(model, pos, angles, on_floor=, face=, turn=, center=, skin=, scale=, tint=, name=)`

- `on_floor=True` rests the model's lowest point on `pos`, on the floor or on furniture. `b.top(model)` is
  the height of a table or desk top, `b.surfaces(model)` lists every flat level: shelves, but also rims and feet.
  Do not type those by hand. Both take `scale`.
- `face="north"` turns the front that way, and `turn=5` adds a few degrees. A chair faces where the sitter looks. Fronts of 119 models are known (`front` in the catalogue: the side
  you look at or use). For the others, look at `--model` pictures: a front on +x faces north with yaw 90, on +y
  with yaw 0, on -x with yaw 270, on -y with yaw 180.
- `center=True` puts the middle of the model over `pos`. You need it for models with `origin_off_centre_by` in the
  catalogue, such as `ares/desk_a`, whose origin is at a corner.
- Sizes are x by y by z at yaw 0. The packs mix two scales: Half-Life tables are 30 high, `ares` and `nuke` desks
  40. Scale the small ones by 1.1 to 1.2 when they stand together.
- Read labels in a `--model` picture: some "bottles" are medicine. Wall props with a skirting behind them need its depth.

**Doors and access**

- `b.doorway(kind, center, wall, name=, opens_to=, usable=)` places a complete door set, frame and sounds included,
  the way working builds do. Cut the opening with `b.opening(kind)`. `center` is the middle of the opening at floor
  level and **halfway through the wall**; `wall="x"` for north/south walls, `"y"` for east/west walls.
- `b.fit_door(model, center, wall, open)` fits any other door model into an opening of `b.door_size(model)`.
- `b.scanner(pos, angles, door=name, clearance=n, auto_close=seconds)` sits **on** the wall plane; its angles point
  **away from the wall**. Put one on each side, at half the opening width + 24 from the opening's centre, not
  behind the side a door swings to. A trim wider than 14 needs more; at the end of a narrow corridor use the side wall. While the door is open all its scanners ignore cards, so it cannot shut on someone.
- `clearance` is a number the server defines (0 to 4 are used in the references). Say which you chose.
- `b.button(pos, angles, outputs=[...])`: the default button is a bulky sci-fi box that reaches 6.3 behind its
  origin, so place it that far off the wall. `models/props_citizen_tech/firetrap_buttonpad.mdl` is a plain push button (3.5 off
  the wall). **Buttons, or buttons and scanners, on one door** must share one relay: `c = b.door_cycle("door", 5)`, then
  `outputs=[out(c, "Trigger")]` on each. It opens, closes after 5 s and ignores presses meanwhile.
- `usable=True` lets anyone open a door with E. On a double door each half opens by itself.
- `b.airlock(name, "door_a", "door_b", pos, delay=5, start_open="door_a")` wires two doors that are never open
  together and returns the relay to trigger: `b.scanner(..., outputs=[out(lock, "Trigger")])`. Its logic is copied
  from the airlocks in `biowing`. `delay` must be longer than the door takes to close; 5 is proven for
  `bunker_double` with default speed. Without `start_open` both start closed and the first use opens `door_a`. Every
  scanner swaps the doors, whichever side it is on. A swap that has begun cannot be stopped: a lockdown button must
  disable the scanners, close both doors now **and** again after `delay + 1`, and its release must wait `delay + 2`. We do not know the unit of `st_move_speed`, so leave it alone here (the only value seen is 0.2, on a slow blast door).

**Outputs** connect entities. `out(target, input, event, delay)`: when `event` fires on this entity, send
`input` to every entity called `target`. Seen in real builds:

| Entity | Events it fires | Inputs it takes |
|---|---|---|
| `vkeycard_scanner` | `OnAccessGranted`, `OnScan` | `Enable`, `Disable` (optional `message=`) |
| `button` | `OnPressed` | none seen |
| `prop_door` | `OnToggle` | `ToggleDoor`, `SetDoorOpen`, `SetDoorClosed`, `SetLocked`, `SetUnlocked` |
| `logic_relay` | `OnTrigger` | `Trigger`, `Enable`, `Disable` |
| `logic_timer` | `OnTrigger` | `ResetAndStart`, `Pause` |

Anything else is a guess: say so if you use it. A delayed output is **not** cancelled by a later one: two
devices that each open a door and close it 5 s later will cut each other short. Use `auto_close`, `door_cycle` or
`airlock`, which prevent that.

**Lights, signs, sound**

- Light **every** room: `b.point_light(pos, radius, brightness, tint)`, roughly one per 200 x 200 units, just
  under a lamp prop (not inside it). `b.spot_light(pos)` points down.
- For a dark mood: fewer lamps at brightness 30 to 60, and small red ones (radius 100 to 170, brightness 40 to 70) at
  doors and corners. In a hall over 200 high, use more radius (400 to 600), not more brightness. Judge with `--light`.
- `b.decal(material, pos, facing, width, height, turn=)`: `pos` on the wall plane, `facing` = where the picture looks
  (`"north"` hangs on a south wall, `"up"` lies on a floor, top of the picture to the east; `turn=90` makes that
  north). Keep the proportions given by `pixels` in the catalogue.
- Your own picture as sign, screen or texture: `m = b.texture("my_room/sign", "sign.png", decal=True)`. A PIL image
  works too, so you can draw signs in the script.
- Lamp props often have a lit and an unlit skin (`skin_notes` in the catalogue): use the lit one above a light.
- `b.sound(sound, pos, radius, volume)` loops a sound; keep volume at 0.1 to 0.3.

**Anything else**: `b.entity(key, pos, angles, st_...=...)`. See the table below.

**Change an existing scene**: `b = Build.load("old.vscene.dat", packs=[...], name="new_name")`, add things,
`b.save()`. Everything already there is kept exactly. Never overwrite the user's original.

## Doors

Door sets for `b.doorway`, sizes and placement measured on working builds:

| Kind | Opening (w x h) | Moves | Looks like |
|---|---|---|---|
| `hospital_single`, `hospital_double` | 52 x 106, 100 x 106 | swing | Wooden doors with a window; `skin=1` light grey, `2` black |
| `steel_single` | 68 x 114 | swing | Industrial door, white and clean |
| `bunker_double` | 88 x 92 | slide apart | Grey metal, the most used; good for airlocks |
| `glass_double` | 60 x 112 | slide apart | Lab glass doors |
| `lcz` | 62 x 108 | slide apart | SCP light containment. No frame: add `m.trim` on it |
| `hcz` | 64 x 108 | slide apart | SCP heavy containment, two interlocking halves |
| `blast` | 188 x 132 | up | Vehicle gate |

- Swing doors open to the north or west unless you say `opens_to=`. Keep that side free; `check_build.py` tells you.
- Sliding doors need solid wall beside the opening as wide as each half (`hcz` and `lcz`: 50 to 60). The `hcz` halves are 8 thick, as much as a
  normal wall: make that wall 16 thick, or the open door flickers through it.
- Doors that move up need their own height again above them: a high wall or an empty space above the ceiling.
- Others for `b.fit_door`: `models/custom/civilnetworks/door_3_0.mdl` (166 x 128, `open="up"`, hazard stripes),
  `models/props_c17/door_fence01.mdl` (fence door).

## Outdoor sites

Study `artic_site`. What it does:

- Ground is one big sheet of large faces, with roads and pads as thin slabs a few units above it. Hide the edge: cliffs,
  a fence, or a wall of rock faces. Snow drifts are low mounds of a few triangles.
- Fences are `models/props_wasteland/exterior_fence...` modules of 64, 128, 256 and 512, running along y, with the
  origin about 76 above the ground (`on_floor=True` handles it) and the barbed wire leaning to +x, which should be
  outside. The body is not centred on the origin. `exterior_fence001b` slid along the fence line makes a gate: its netting lies 8 to 15 behind the origin (local -x), so put the rail there, not under the origin.
- Light: `spot_light` with radius 400 to 1200 on lamp posts, 280 to 740 above the ground. `environment_light` gives sun and
  sky colour (`st_sun_color`, `st_ambient_color`); its direction probably follows its angles, which is untested.
- Sky: a `skybox_volume` whose `st_bounds` box encloses the site; copy the fields from `references/entity_examples.json`.
- Give a bunker thick walls: a plain inner room, and an outer shell of sloped faces around it. Make the shell's
  opening no larger than the room's, or strips of the inner wall show.

## Entities

Every entity has `key`, `Pos`, `Angles`; `Mins`/`Maxs` and `groupID` are filled in by the kit. The editor
leaves out fields that are at their default. **Known fields** were seen in real saves.

| key | Known fields |
|---|---|
| `prop` | `st_model`, `st_skin`, `Scale` and `st_scale` (both), `Color`, `st_targetname`, `st_serverside` |
| `prop_door` | `st_model`, `st_targetname`, `st_move_vector` `"[x y z]"`, `st_move_angle` `"{p y r}"`, `st_move_speed`, `st_move_smoothing`, `st_usable`, `st_start_open`, `st_door_skin_override`, `st_open_sound`, `st_opened_sound`, `st_close_sound`, `st_closed_sound`, `st_loop_open_sound`, `st_loop_close_sound` |
| `vkeycard_scanner` | `st_scanner_type`, `st_clearance`, `st_team`, `st_special_access_keys`, `st_biometric`, `st_allow_guests`, `st_passcode`, `st_disabled_message`, `st_targetname` |
| `button` | `st_model`, `st_press_sound`, `st_locked_sound`, `st_release_sound`, `st_button_mode`, `st_cooldown`, `st_targetname` |
| `logic_relay` / `logic_timer` | `st_targetname`, `st_start_enabled` / `st_interval` |
| `point_light` | `st_radius`, `st_brightness`, `st_color`, `st_falloff`, `st_map_light_group` |
| `spot_light` | the same, plus `st_penumbra_start`, `st_penumbra_end` |
| `environment_light` | `st_ambient_color`, `st_sun_color` |
| `decal` | `st_material`, `st_width`, `st_height` |
| `sound_emitter` | `st_sound`, `st_radius`, `st_volume` |
| `sound_volume` | `st_sound`, `st_size` `"[x y z]"`, `st_volume`, `st_fade_volume_time` |
| `trigger` | `st_targetname`, `st_bounds` (use `b.trigger(name, center, size)`) |
| `teleport` | `st_targetname`, `st_target_trigger`, `st_local_destination`: moves players from one trigger to another |
| `skybox_volume` | `st_skysphere_texture`, `st_skysphere_hemisphere`, `st_preview_skybox`, `st_bounds` |

These exist, but we have only seen them untouched, so **their field names are unknown**: `deal_damage`,
`elevator`, `entity_mutator`, `environment_volume`, `explosion`, `interactable`, `landmark`, `lever`,
`onboarding_controller`, `painted_grass`, `player_reference`, `portal`, `power_monitor`, `push`, `push_trigger`,
`screen_shake`, `spawn_point`, `sprite`, `stopwatch`, `terrain_height_modifier`, `terrain_hole`, `text_screen`,
`vai_npc_ammo_crate`, `vai_npc_conversation`, `vai_npc_path_node`, `vai_npc_spawner`, `vai_npc_spot`,
`vehicle_path_node`, `water_volume`. You can place one with default settings and tell the user to finish it
in the editor. To learn the fields, ask them to change every setting of one, save, and give you the file;
`python tools/vscene.py dump file.vscene.dat` shows the result. Then add it to this table.

`player_reference` is a player-sized dummy, handy for scale. Remove it before you deliver.

## Making it look good

What separates the reference builds from a box with props:

- **Break up walls and floors**: a trim or stripe, pillars every 128 to 256, a raised platform, a lowered
  ceiling section, a window into the next room, a different floor per room type.
- **Three to five materials per area**, matching each other. Look at which ones a reference combines.
- **Pipes, vents, ducts and lamps on the ceiling**, signs beside doors, clutter on desks. The bunks have
  about 170 props in 10 rooms. Group props as people would use them, and vary the yaw of loose items by a
  few degrees.
- Different light colour and brightness per area; a dark corner is fine, a dark room is not.
- Give the place a logic: entrance, scanner before anything restricted, a reason for each room.

## Study a reference

```bash
python tools/preview.py references/scenes/a1_bunks.vscene.dat --view iso top --cut 630 --out bunks.png
python tools/vscene.py dump references/scenes/a1_bunks.vscene.dat > bunks.json
```

| Scene | What to learn from it |
|---|---|
| `a1_bunks` (floor at 512) | Medical and office rooms along a corridor: furnishing, swing doors, scanners, decals |
| `biowing` (floors at 0, 120, 168) | Labs with airlocks: prefabs, relays, sliding doors, spot lights |
| `wing_scp` (floor at 108) | SCP wing and tunnel: containment, lockdown timers, large doors, alarm lights |
| `artic_site` (ground at 80) | Outdoor site with a building: terrain, skybox, teleport elevator, fences, parking |
| `all_tools_teapot` | One of every entity, at default settings |

They are other people's work: learn from them and reuse parts if the user asks, but do not hand one back as your own.

## New assets

- **More models or textures**: the user adds them to any scene in the editor, saves, and puts the `.gma` in
  `packs/`. Then run `python tools/make_catalog.py packs --scenes references --out catalog`, look at the new models
  with `preview.py --model`, and add their front and description to `tools/fronts.json`.
- **Simple custom models from a script** (barred doors, console buttons): `examples/d_block.py` writes boxes to an OBJ,
  runs `import_obj.py` into a temporary folder and adds that folder to `packs=`. Collision is one convex hull, so an
  open shape such as a bunk becomes a solid block: build those from `m.box` instead.
- **Your own 3D model**: `python tools/import_obj.py thing.obj --name thing --width 48 --texture thing.png --out packs`
  (Y-up OBJ with UVs and normals). It makes a solid prop at `models/thing/thing.mdl`. This route is proven:
  a teapot made this way works on the real server.

## Limits: be honest about these

- Scenes with **props** made by these tools have been loaded in the real editor. **Meshes and logic made by
  the kit follow the format of real saves exactly, but check here whether the user has confirmed one:
  _not confirmed yet_.** Update this line when they do.
- The editor puts a hash on each mesh and scene that we cannot reproduce; ours are placeholders. If it ever
  refuses or ignores a kit scene, that is the first suspect. Ask for a one-box scene re-saved by the editor.
- Terrain (displaced faces) can be kept with `Build.load` but not created: the height unit is unknown. Make
  ground from flat or sloped faces, and leave sculpting to the user.
- The pack holds everything the scene needs, so it can be large: 20 MB for a few rooms, over 100 MB for a rich
  one. `save()` lists the biggest models and textures; `mb` in the catalogue tells you beforehand.
- The packs have no cooker, fridge, dishes, bunks, toilets or cell doors, and few outdoor items. Build simple ones from boxes and cylinders, or
  ask the user for a pack that has them.
- A material's *other* skins may be missing from the packs; `save()` prints a note, and it is harmless unless
  you use that skin.
