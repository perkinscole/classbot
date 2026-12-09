# Body panels (version 0)

Printed tiles that bolt together into a box around the robot's body. This is a first fit
test: the sizes come from the plan, not from the built frame. Print the test pieces, tell
me how they fit, and the full set follows.

`panels.scad` is the design. Open it in [OpenSCAD](https://openscad.org) (free) to change
sizes. `stl/` holds ready-to-print files exported from it.

## Print these first

| File | What it checks |
| --- | --- |
| `stl/test_pair.stl` | Two small tiles. The round tab on one should press into the socket on the other, and an M3 screw should pass through the rim holes. |
| `stl/test_post.stl` | A short corner post. An M3 heat-set insert should press into its holes with a soldering iron. |

If the tab is too tight or too loose, change `tab_fit` in `panels.scad` (bigger is looser).

## The full body: 18 tiles and 12 posts

| File | Print | Where |
| --- | --- | --- |
| `stl/front_left.stl` | 6 | left column of the front and of the back |
| `stl/front_right.stl` | 6 | right column of the front and of the back |
| `stl/side.stl` | 6 | left and right sides |
| `stl/post.stl` | 12 | corners, three high |

Body size as drawn: 360 mm wide, 240 mm deep, 588 mm tall. Every part fits a 256 mm bed
(Bambu A1, P1). Only the test pieces and the posts fit an A1 mini.

## Print settings

- Outside face down on the bed, as the files are oriented. No supports.
- 0.2 mm layers, 3 walls, 15% infill. PETG if the robot will get bumped, PLA otherwise.
- A textured plate gives the outside face a nice finish.
- Rough plastic use for the body: 2.2 kg for the tiles plus about 0.4 kg for the posts.

## Putting it together

- Tile to tile: M3 x 10 screw and nut through the two rims.
- Tile to post: M3 x 8 screw into a heat-set insert in the post.

## Not designed yet

- Brackets that hold the shell to the aluminum masts.
- Cut-outs for the speakerphone, emergency stop and cables.
- The head, the base skirt, and the top and bottom caps.

These wait until the frame is built and measured.
