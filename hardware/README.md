# Classbot hardware

The whole robot as a parametric model: the aluminum frame as built, every bought component
as a simple shape, the 3D-printed parts, and the flat aluminum sheets that make the skin.

This is the **retro** design: a printed skeleton (corner posts, rails, a belt) with 1 mm
aluminum sheets screwed onto it, so the screw heads show like rivets. The earlier all-printed
tiled design is kept in `tiled/`.

| File | What it is |
| --- | --- |
| `Classbot-assembly-manual.pdf` | Step-by-step build manual: pictures, sheet drawings, print list, wiring |
| `robot.scad` | The model. Open it in [OpenSCAD](https://openscad.org) (free) |
| `stl/` | Every printed part, already laid out for printing |
| `dxf/` | Every aluminum sheet as a cutting file, in millimeters, holes included |
| `sheets/` | A drawing of each sheet and `cut-list.md`, a table of every hole |
| `make_sheets.py` | Writes `dxf/` and `sheets/` from `robot.scad` |
| `tiled/` | The earlier design with a fully printed, tiled shell |

Status: designed from the measured frame, checked in the computer, **not yet built**.
Nothing has been printed or cut. Print `stl/test_corner.stl` first and try it with a scrap
of sheet.

## How it goes together

- **Skin**: 16 flat sheets of 1 mm aluminum in 8 designs, about 1 square meter. Rectangles
  with round holes, no bends. Each is held by M3 x 6 screws into heat-set inserts.
- **No bare sheet edges**: posts, rails and wheel covers have a 1.3 mm step that the sheet
  sits in. The lid covers the top of the skirt sheets; rubber edge trim covers the bottom.
- **Skirt** around the base: four corner posts, a wheel cover each side, six sheets, eight
  brackets bolted to the frame, and a printed lid in six pieces. The front-left lid piece is
  the battery hatch. The front sheet has four round windows for the distance sensors.
- **Body**, 360 x 260 mm, around the two masts: L-shaped corner posts stacked four high, edge
  rails at the bottom and top, a belt at mid height, and a lower and an upper sheet on each
  face. Four printed arms tie the belt and the top rails to the masts.
- **Chest**: a ring holds the speakerphone on the upper front sheet, with two dials and a
  name plate. The stop button is in the upper back sheet.
- **Head**: printed floor, top, posts and centre face; aluminum skins left and right of the
  screen; clear 3 mm polycarbonate sides and back; two blunt antennas.

## Sizes that still need measuring

`robot.scad` marks these `TODO measure`. Each part or sheet that depends on one must be
exported again after the real part is measured. The manual (section 4) lists them.

| Value | What it changes |
| --- | --- |
| `caster_h` | `skirt_bracket`, `lidar_stand` |
| `wheel_w`, `wheel_gap` | `fender` |
| `tof_hole`, `tof_win` | `tof_holder`, `tof_ring`, sheet `skirt_front` |
| `switch_hole` | sheet `skirt_rear` |
| `estop_hole` | sheet `body_estop` |
| `spk_d`, `spk_h`, `spk_cable` | `speaker_ring`, sheet `body_chest` |
| `scr_open`, `scr_body`, `scr_t`, `cam_lens_d`, `cam_holes` | `face_centre`, `screen_clamp` |
| `jetson_holes` | `jetson_plate` |
| `lidar_holes` | `lidar_stand` |
| `sheet_t` | every post, rail and wheel cover, if the sheet is not 1 mm |

Not designed yet: the motor adapter plates (fitted by hand, manual step 6) and bumper
switches. The lidar position on the skirt lid is a proposal, not a decision (SPEC 12).
The name on the chest plate is `name_text` in `robot.scad`; the robot's name is not decided.

## Changing a size and exporting again

1. Change the number near the top of `robot.scad`.
2. Export one part: `openscad robot.scad -D 'part="fender"' -o stl/fender.stl`
   (the part names are at the bottom of `robot.scad`).
3. Write the sheet files again: `python3 make_sheets.py`
4. See the robot part-built: `openscad robot.scad -D step=10` shows assembly steps 1 to 10.
   Add `-D hide_front=true` to leave the front body sheets off.

## Checks run

- Every STL is a closed solid and fits a 250 mm bed.
- With each group exported in its assembled position (`part="g_frame"`, `g_posts`,
  `g_rails`, `g_bodysheets` and so on), no two groups overlap.
- Every DXF opens and holds only lines, arcs and circles, in millimeters.
- Nothing has been printed, cut or fitted.

## Print settings

Print each file as exported, no supports. 0.2 mm layers, 3 walls, 15% infill. The posts
print standing up: use a brim. PLA works; PETG is tougher for the skirt. About 3.5 kg of
filament for all 93 pieces, 214 heat-set inserts. Finished robot: about 12 kg.
