# Classbot hardware: the tiled design

This is the earlier design with a fully printed, tiled shell. The current design is the
retro one in the folder above. This one is kept in case it is wanted again.

The whole robot as a parametric model: the aluminum frame as built, every bought component
as a simple shape, and all the 3D-printed shell parts.

| File | What it is |
| --- | --- |
| `Classbot-assembly-manual.pdf` | Step-by-step build manual with pictures, print list and wiring |
| `robot.scad` | The model. Open it in [OpenSCAD](https://openscad.org) (free) |
| `lib/tile.scad` | The tile and corner-post shapes the shell is made of |
| `stl/` | Every printed part, already laid out for printing |

Status: version 1. Designed from the measured frame, checked in the computer, **not yet
built**. Print `stl/test_pair.stl` and `stl/test_post.stl` first.

## The shell

- **Skirt** around the base: tiles, corner posts, a wheel cover each side, and a lid in six
  pieces. The front-left lid piece is the battery hatch.
- **Body**, 360 x 260 mm, around the two masts: four rows of tiles, three across the front
  and back and two along each side, with corner posts. Printed arms tie it to the masts.
- **Head**: printed floor, top, posts and face; clear 3 mm polycarbonate sides and back so
  the Jetson and the lights can be seen. The floor and top have air slots.

Tiles bolt rim to rim with M3 screws and nuts. Everything else screws into M3 heat-set
inserts. Printed brackets and clips bolt to the frame's slots with M5 screws and T-nuts.

## Sizes that still need measuring

`robot.scad` marks these `TODO measure`. Each printed part that depends on one must be
re-exported after the real part is measured. The manual (section 3) lists them.

| Value | Parts it changes |
| --- | --- |
| `caster_h` | `skirt_bracket`, `lidar_stand` |
| `wheel_w`, `wheel_gap` | `fender` |
| `tof_win` | `skirt_front_1` to `skirt_front_4` |
| `switch_hole` | `skirt_rear_switch` |
| `estop_hole` | `body_back_estop` |
| `spk_d`, `spk_h` | `body_chest`, `speaker_cup` |
| `scr_open`, `scr_body`, `scr_t`, `cam_lens_d`, `cam_holes` | `face_centre`, `screen_clamp` |
| `jetson_holes` | `jetson_plate` |
| `lidar_holes` | `lidar_stand` |

Not designed yet: the motor adapter plates (fitted by hand, manual step 6), printed holders
for the distance sensors, bumper switches, and the soft edge around the skirt.

## Changing a size and exporting again

1. Change the number near the top of `robot.scad`.
2. Export one part: `openscad robot.scad -D 'part="fender"' -o stl/fender.stl`
   (the part names are at the bottom of `robot.scad`).
3. See the robot part-built: `openscad robot.scad -D step=10` shows assembly steps 1 to 10.

## Checks run on version 1

- Every STL is a closed solid and fits a 250 mm bed.
- With each group exported in its assembled position (`part="g_frame"`, `g_skirt`, `g_body`
  and so on), no two groups overlap.
- Nothing has been printed or fitted.

## Print settings

Print each file as exported, no supports. 0.2 mm layers, 3 walls, 15% infill. PLA works;
PETG is tougher for the skirt. About 7 kg of filament for all 118 pieces. Finished robot: about 13 kg.
