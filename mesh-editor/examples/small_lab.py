#!/usr/bin/env python3
"""Reception, corridor and lab: a worked example that uses most of the kit.
Run it from anywhere; it writes builds/small_lab.gma and builds/small_lab.vscene.dat."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../tools")
from kit import Build, out

b = Build("small_lab", packs=[HERE + "/../packs"])

WALL = "agency/plaster/urban_plasterwall_05g"       # cream over blue, exactly 128 high
FLOOR, CARPET, CEILING = "ares/tile_1", "carpet/bs_office_carpet_blu", "campus/plaster/ceiling_tile01"
METAL, STRIPES = "ares/grey_metal", "bshift/bs_prototype/bs_proto_stripes_yel_lmp"
H, T = 128, 8                                       # ceiling height, wall thickness

front, slider = b.opening("hospital_single"), b.opening("bunker_double")     # (width, height) to cut

# --- shell: x = east, y = north, z = up. Coordinates are the INSIDE of each room ---
with b.group():
    # reception 384 x 320, entrance on the south side
    b.room((0, 0, 0), (384, 320, H), WALL, CARPET, CEILING, thickness=T, edge=METAL,
           doors=[("south", 192, *front), ("north", 192, 96, 112)])
with b.group():
    # corridor going north; its south wall belongs to the reception, so it is left out here
    b.room((128, 328, 0), (256, 712, H), WALL, FLOOR, CEILING, thickness=T, sides="new", edge=METAL,
           doors=[("east", 520, *slider)], windows=[("east", 640, 96, 48, 40)])
with b.group():
    # lab east of the corridor; its west wall belongs to the corridor
    b.room((264, 384, 0), (712, 768, H), WALL, FLOOR, CEILING, thickness=T, sides="nse")
    # the shared wall ends at the corridor (y = 712), so close the last stretch of the lab
    b.add(b.mesh().wall((264, 768, 0), (264, 720, 0), H, WALL, thickness=T))
    # raised platform with stairs and a striped edge
    b.add(b.mesh().box((520, 640, 0), (712, 768, 32), {"top": METAL, "south": STRIPES, "west": METAL}))
    b.add(b.mesh().stairs((616, 616, 0), "north", width=96, rise=32, steps=4, mat=METAL, run=6))
    b.add(b.mesh().cylinder((420, 700, 0), 12, H, METAL, sides=12))
    # window pane
    b.add(b.mesh().box((259, 592, 40), (261, 688, 88), "agency/glass/glass01"), lightBlocking=0)

# --- doors and their controls ---
b.doorway("hospital_single", (192, -T / 2, 0), wall="x", name="front_door", opens_to="north", usable=True)
b.doorway("bunker_double", (260, 520, 0), wall="y", name="lab_door")
# Several devices open this door, so they all trigger one relay: it opens the door, closes it 5 s later and
# ignores everything in between.
cycle = b.door_cycle("lab_door", 5, (260, 520, 120))
b.scanner((256, 448, 50), (0, 180, 0), clearance=2, outputs=[out(cycle, "Trigger")])   # corridor side faces west
b.scanner((264, 448, 50), (0, 0, 0), clearance=0, outputs=[out(cycle, "Trigger")])     # lab side faces east

# --- lights: a fixture + light prefab, placed many times ---
LAMP = "models/cod4/bc/bc_militarytentceilinglight_on.mdl"
with b.prefab() as lamp:
    b.prop(LAMP, (0, 0, -b.size(LAMP)[1][2]))
    b.point_light((0, 0, -28), radius=280, brightness=100, tint="#fff1dd")
for x, y in [(96, 160), (288, 160), (192, 420), (192, 620), (380, 520), (600, 520), (616, 710)]:
    b.place(lamp, (x, y, H), (0, 90 if y in (420, 620) else 0, 0))

# --- furniture: on_floor puts the model's lowest point on the given height, face turns its front ---
DESK = "models/agency/desks/officedesk01.mdl"
b.prop(DESK, (90, 230, 0), (0, 0, 0), on_floor=True)
top = b.top(DESK)
b.prop("models/elan/rooms/props/monitor.mdl", (90, 224, top), face="north", on_floor=True)
b.prop("models/elan/rooms/props/keyboard.mdl", (90, 241, top), face="north", on_floor=True)
b.prop("models/ares/chair_e.mdl", (92, 278, 0), face="south", on_floor=True)
b.prop("models/embassy/embassy_sofa_chair.mdl", (356, 60, 0), face="west", on_floor=True)
b.prop("models/embassy/embassy_sofa_chair.mdl", (356, 130, 0), face="west", on_floor=True)
b.prop("models/elan/rooms/props/trash_bin.mdl", (24, 24, 0), on_floor=True)
b.prop("models/chernobylitepropspack/sm_preptable_03a.mdl", (560, 430, 0), (0, 90, 0), on_floor=True)
b.prop("models/labware/beaker1.mdl", (550, 430, b.top("models/chernobylitepropspack/sm_preptable_03a.mdl")), on_floor=True)

# --- signs: put them on the wall plane; "north" = the picture looks north, so it hangs on a south wall ---
b.decal("decals/signs/notice_vert_washhands", (500, 384, 72), "north", 32, 32)
b.decal("decals/poster_periodic_table", (480, 768, 72), "south", 64, 64)

# --- a button on the platform opens the same door ---
b.button((712 - 6.3, 700, 80), (0, 180, 0), outputs=[out(cycle, "Trigger")])

if __name__ == "__main__":
    b.save(HERE + "/../builds")
