// Classbot: the whole robot. Frame as built, every component, and all the printed parts.
//
//   part = "assembly"   shows the robot. Set "step" to see it part-built (used by the manual).
//   part = "<name>"     lays one printed part on the bed for export. Names are at the bottom.
//
// All sizes in millimeters. x is left to right (0 = middle), y is front to back
// (0 = front face of the front bar), z is up from the floor.
//
// Numbers marked "measured" came from the built frame. Numbers marked TODO are taken from
// product listings or guessed: measure the real part and change them BEFORE printing the
// printed parts that depend on them. hardware/README.md lists which parts those are.

include <lib/tile.scad>

part = "assembly";
step = 99;      // show assembly steps 1..step. The newest step is drawn orange.

/* [Frame, measured on the built robot] */
bar = 20;           // 2020 extrusion
base_w = 440;       // outside width, bar A to bar B
base_d = 405;       // outside depth, bar C to bar D
e_y = 191;          // front of the base to the front edge of bar E
f_y = 283;          // front of the base to the front edge of bar F
mast_gap = 185;     // clear space between the two masts
mast_len = 1000;
top_bar_len = 400;

/* [Drive] */
caster_h = 70;      // TODO measure: floor to the top of the caster's mounting plate
wheel_d = 85;       // from the listing. TODO measure
wheel_w = 34;       // TODO measure
wheel_gap = 4;      // space between the side bar and the wheel
motor_d = 37;
motor_len = 70;     // gearbox, motor and encoder. TODO measure

/* [Deck] */
deck_w = 406;
deck_d = 211;
deck_t = 3;         // two 1.5 mm ABS sheets

/* [Bought parts that printed parts are cut to fit] */
tof_win = [20, 10];     // TODO measure: window for one distance sensor
switch_hole = 12.3;     // TODO measure: thread of the power toggle switch
estop_hole = 22.3;      // TODO measure: thread of the emergency-stop button
spk_d = 124;            // TODO measure: speakerphone diameter (Anker S330)
spk_h = 30;             // TODO measure: speakerphone height
scr_open = [109, 66];   // TODO measure: lit area of the 5 inch screen
scr_body = [122, 78];   // TODO measure: outside of the screen's circuit board
scr_t = 8;              // TODO measure: thickness of the screen
cam_lens_d = 18;        // TODO measure: camera lens barrel
cam_holes = [21, 12.5]; // TODO measure: camera mounting hole spacing (M2)
jetson_holes = [86, 58];// TODO measure: Jetson mounting hole spacing
lidar_sz = [56, 56, 41];
lidar_holes = 43;       // TODO measure: lidar mounting hole spacing (square)

/* [Skirt] */
skirt_clear = 25;       // floor to the bottom edge of the skirt
skirt_room = 60;        // top of the frame to the top of the skirt tiles
fender_len = 120;
lid_t = 3;

/* [Body] */
body_w = 360;
body_d = 260;
body_y0 = 138;          // front face of the body. Puts a side-tile screw in line with the masts.
lidar_y = 85;           // centre of the lidar, back from the front of the base
body_rows = 4;

/* [Head] */
head_w = 424;
head_d = 250;
head_y0 = 133;
head_post_len = 245;
head_plate_t = 4;
groove_w = 3.4;         // slot that holds the 3 mm face and window panels
groove_d = 1.6;
post_groove = 5;
face_t = 3;

// ---------------- derived ----------------
fz = caster_h;                  // underside of the frame
ft = fz + bar;                  // top of the base frame
mast_x = mast_gap / 2 + bar / 2;  // centre of a mast
mast_top = ft + mast_len;
head_top_z = mast_top + bar;    // underside of the head's top plate
head_floor_z = head_top_z - head_post_len;  // top face of the head floor
skirt_x = base_w / 2 + post;    // outside of the skirt, left and right
skirt_y0 = -post;
skirt_y1 = base_d + post;
skirt_w = 2 * skirt_x;
skirt_d = skirt_y1 - skirt_y0;
skirt_z0 = skirt_clear;
skirt_top = ft + skirt_room;
skirt_h = skirt_top - skirt_z0;
sk_front_w = (skirt_w - 2 * post) / 4;     // four tiles across the front and the back
sk_side_w = (skirt_d - 2 * post - fender_len) / 2;
fender_out = base_w / 2 + wheel_gap + wheel_w + 8 - skirt_x;
body_z0 = skirt_top + lid_t;
body_row_h = (head_floor_z - head_plate_t - body_z0) / body_rows;
body_wide_w = body_w - 2 * post;
body_tile_w = body_wide_w / 3;        // three tiles across the front and the back
body_side_w = (body_d - 2 * post) / 2;  // two tiles along each side
arm_len = body_w / 2 - hole_z - (mast_gap / 2 + bar) + 4.5;  // mast to the side tiles' screws
face_h = head_post_len + 2 * groove_d - 0.6;
face_total = head_w - 2 * (post - post_groove) - 0.6;
face_side_w = 120;
face_mid_w = face_total - 2 * face_side_w;
win_side_w = head_d - 2 * (post - post_groove) - 0.6;
bracket_v = post - hole_z;      // frame face to the screw in a skirt tile's top rim

pal = ["#ff5a5f", "#ffb400", "#00a699", "#3d7eff", "#9b5de5", "#f15bb5", "#8ac926", "#ff924c"];
ALU = "#3b4252";
HL = "#ff7a00";

module S(s, c) { if (step >= s) color(step == s ? HL : c) children(); }
module SA(s, c, a) { if (step >= s) color(step == s ? HL : c, a) children(); }

// Stand a tile-like part up as a wall. p is the wall's left end seen from outside.
// angle 0 faces the front, 90 the robot's right side, 180 the back, 270 the left side.
module wall_at(p, angle) {
    translate(p) rotate([0, 0, angle]) mirror([0, 1, 0]) rotate([90, 0, 0]) children();
}

// =====================================================================================
// Bought parts, drawn as simple shapes
// =====================================================================================
module frame_base() {
    for (s = [-1, 1]) translate([s * (base_w / 2 - bar / 2) - bar / 2, 2.5, fz]) cube([bar, 400, bar]);
    for (y = [0, e_y, f_y, base_d - bar]) translate([-200, y, fz]) cube([400, bar, bar]);
}
module frame_masts() {
    translate([-200, f_y + bar, fz]) cube([400, bar, bar]); // bar G
    for (s = [-1, 1]) translate([s * mast_x - bar / 2, f_y, ft]) cube([bar, bar, mast_len]);
}
module frame_top() { translate([-top_bar_len / 2, f_y, mast_top]) cube([top_bar_len, bar, bar]); }
module deck() { translate([-deck_w / 2, 0, ft]) cube([deck_w, deck_d, deck_t]); }

module casters() {
    for (sx = [-1, 1]) for (y = [38, base_d - 38]) translate([sx * 182, y, 0]) {
        translate([-30, -23, fz - 3]) cube([60, 46, 3]);
        translate([-8, -8, 50]) cube([16, 16, fz - 53]);
        translate([-9, 12, 25]) rotate([0, 90, 0]) cylinder(d = 50, h = 18);
    }
}
module drive() {
    wy = e_y + bar / 2;
    for (s = [-1, 1]) translate([0, wy, wheel_d / 2]) {
        // adapter plate under the corner of bar E and the side bar
        translate([s * 172 - 48, -45, fz - wheel_d / 2 - 3]) cube([96, 90, 3]);
        // bracket, motor, shaft
        translate([s * 216 - 1.5, -22, -22]) cube([3, 44, fz - wheel_d / 2 - 3 + 22]);
        rotate([0, s * 90, 0]) translate([0, 0, 216 - motor_len]) cylinder(d = motor_d, h = motor_len);
        rotate([0, s * 90, 0]) translate([0, 0, 216]) cylinder(d = 6, h = 22);
    }
}
module wheels() {
    wy = e_y + bar / 2;
    for (s = [-1, 1]) translate([s * (base_w / 2 + wheel_gap), wy, wheel_d / 2]) rotate([0, s * 90, 0]) {
        cylinder(d = wheel_d, h = wheel_w);
    }
}
module electrics() {
    z = ft + deck_t;
    color("#2b59c3") translate([-185, 40, z]) cube([138, 46, 26]);      // battery
    color("#0a7d3e") translate([-160, 110, z + 6]) cube([75, 52, 18]);  // motor controller
    color("#b91c1c") translate([60, 60, z]) cube([60, 22, 20]);         // fuse holder
    color("#6b21a8") translate([70, 150, z + 6]) cube([32, 22, 4]);     // sensor multiplexer
}
module lidar() {
    translate([0, lidar_y, body_z0]) {
        translate([-28, -28, 0]) cube([56, 56, 22]);
        translate([0, 0, 22]) cylinder(d = 52, h = lidar_sz[2] - 22);
    }
}
module tof_sensors() {
    for (x = [-150, -45, 45, 150]) translate([x - 9, skirt_y0 + skin, 110 - 6]) cube([18, 6, 12]);
}
module speaker() { translate([0, body_y0 + 4, body_z0 + (body_rows - 0.5) * body_row_h]) rotate([-90, 0, 0]) cylinder(d = spk_d, h = spk_h); }
module estop() {
    translate([0, body_y0 + body_d, body_z0 + (body_rows - 1 + 0.62) * body_row_h]) rotate([-90, 0, 0]) {
        color("#ffd400") cylinder(d = 60, h = 4);
        color("#d0021b") translate([0, 0, 4]) cylinder(d = 40, h = 26);
    }
}
module power_switch() { translate([skirt_x - post - sk_front_w / 2 - 18, skirt_y1, skirt_z0 + 85]) rotate([-90, 0, 0]) cylinder(d = 12, h = 22); }
module jetson() {
    z = head_floor_z + head_post_len / 2;
    y = f_y + bar + head_plate_t + 12;
    color("#0b6b3a") translate([-50, y, z - 40]) cube([100, 3, 79]);
    color("#2a2d31") translate([-31, y + 3, z - 22]) cube([62, 24, 50]);
    color("#aeb4ba") for (i = [0 : 3]) translate([-38 + i * 17, y + 3, z - 40]) cube([14, 16, 13]);
}
module screen() {
    z = head_floor_z + head_post_len / 2 - 5;
    y = head_y0 + post / 2 + face_t / 2;
    color("#111827") translate([-scr_body[0] / 2, y, z - scr_body[1] / 2]) cube([scr_body[0], scr_t, scr_body[1]]);
    color("#5ff2ff") translate([-scr_open[0] / 2, y - face_t - 0.3, z - scr_open[1] / 2]) cube([scr_open[0], 0.4, scr_open[1]]);
    color("#111827") translate([-12.5, y, z + scr_open[1] / 2 + 28 - 12]) cube([25, 5, 24]); // camera
}
module windows() {
    z = head_floor_z - groove_d + 0.3;
    yb = head_y0 + head_d - post / 2 - 1.5;
    translate([-face_total / 2, yb, z]) cube([face_total, 3, face_h]);
    for (s = [-1, 1]) translate([s * (head_w / 2 - post / 2) - 1.5, head_y0 + post - post_groove + 0.3, z]) cube([3, win_side_w, face_h]);
}
module led_strip() {
    y = head_y0 + head_d - post - 6;
    z0 = head_floor_z + 6;
    for (s = [-1, 1]) translate([s * (head_w / 2 - post - 14) - 5, y, z0]) cube([10, 3, head_post_len - 12]);
    for (z = [z0, head_top_z - 16]) translate([-(head_w / 2 - post - 14), y, z]) cube([head_w - 2 * post - 28, 3, 10]);
}

// =====================================================================================
// Printed parts
// =====================================================================================

// ---- skirt ----
module tof_cut(xs) {
    for (x = xs) translate([x - gap / 2 - tof_win[0] / 2, 110 - skirt_z0 - tof_win[1] / 2, -1]) cube([tof_win[0], tof_win[1], skin + 2]);
}
// Four tiles across the front and four across the back, numbered left to right as you
// look at that wall from outside. Each front tile has one distance-sensor window.
module skirt_end_L() { tile(sk_front_w, skirt_h, tabs = [0, 1, 0, 0], sockets = [0, 0, 0, 0]); }
module skirt_mid()   { tile(sk_front_w, skirt_h, tabs = [0, 1, 0, 0], sockets = [1, 0, 0, 0]); }
module skirt_end_R() { tile(sk_front_w, skirt_h, tabs = [0, 0, 0, 0], sockets = [1, 0, 0, 0]); }
tof_x = [-150, -45, 45, 150];
module skirt_front(i) {   // i = 1..4
    x0 = -2 * sk_front_w + (i - 1) * sk_front_w;
    difference() {
        if (i == 1) skirt_end_L(); else if (i == 4) skirt_end_R(); else skirt_mid();
        tof_cut([tof_x[i - 1] - x0]);
    }
}
module skirt_rear_switch() { difference() { skirt_end_L(); translate([sk_front_w / 2 + 18, 85, -1]) cylinder(d = switch_hole, h = skin + 2); } }
module skirt_side() { tile(sk_side_w, skirt_h, tabs = [0, 0, 0, 0], sockets = [0, 0, 0, 0]); }
module skirt_post() { corner_post(skirt_h); }

// Wheel cover. Same coordinates as a tile: z = 0 is the outside plane of the skirt, and the
// bulge sticks out to z = -fender_out. Open at the bottom and toward the inside.
module fender() {
    L = fender_len - gap;
    H = skirt_h - gap;
    wall = 2.4;
    module prof(inset) {
        offset(-inset) hull() {
            translate([10, -fender_out + 10]) circle(10);
            translate([L - 10, -fender_out + 10]) circle(10);
            translate([0, -0.01]) square([L, 0.01]);
        }
    }
    difference() {
        union() {
            translate([0, H, 0]) rotate([90, 0, 0]) linear_extrude(H) prof(0);
            for (x = [0, L - flange_t]) translate([x, 0, 0]) cube([flange_t, H, skin + flange_h]);
        }
        translate([0, H - wall, 0]) rotate([90, 0, 0]) translate([0, 0, -1]) linear_extrude(H) prof(wall);
        translate([flange_t, -1, -wall - 0.5]) cube([L - 2 * flange_t, H - wall + 1, wall + 1]);
        for (y = hole_positions(skirt_h)) for (x = [-1, L - flange_t - 1])
            translate([x, y - gap / 2, hole_z]) rotate([0, 90, 0]) cylinder(d = hole_d, h = flange_t + 2);
    }
}

// Holds the skirt and the lid to the frame. u runs along the bar, v points away from the
// frame's outside face, w is up from the underside of the frame.
module skirt_bracket() {
    top = skirt_top - fz - flange_t - gap / 2 - 0.2;
    wd = 24;
    plate = 3.5;
    tab_t = 7;
    tab_v = post - skin - 0.5;
    difference() {
        translate([-wd / 2, 0, 0]) rotate([90, 0, 90]) linear_extrude(wd)
            polygon([[0, 2], [plate, 2], [plate, top - tab_t - 10], [tab_v, top - tab_t], [tab_v, top], [0, top]]);
        translate([0, -1, bar / 2]) rotate([-90, 0, 0]) cylinder(d = 5.5, h = plate + 2);
        translate([0, bracket_v, top - insert_depth]) cylinder(d = insert_d, h = insert_depth + 1);
    }
}

// ---- lid over the skirt, in six pieces. Drawn top face up, for the robot's right side. ----
// front: in front of the body (the left one is the battery hatch). mid: beside the body,
// over the wheel. rear: beside and behind the body.
lid_a = body_y0 - 2;                                  // front | mid
lid_b = skirt_y0 + post + sk_side_w + fender_len;     // mid | rear
ped = 62; // room left for the lidar stand
open_x = body_w / 2 - 16;                             // opening inside the body
open_y0 = body_y0 + 16;
open_y1 = body_y0 + body_d - 16;
feet_x = [for (c = [0, 1, 2]) for (h = [25, body_tile_w - 25]) if (c * body_tile_w + h > body_wide_w / 2) c * body_tile_w + h - body_wide_w / 2];
feet_y = [for (c = [0, 1]) for (h = [25, body_side_w - 25]) body_y0 + post + c * body_side_w + h];
function body_feet() = concat(
    [for (x = feet_x) [x, body_y0 + hole_z]],
    [for (x = feet_x) [x, body_y0 + body_d - hole_z]],
    [for (y = feet_y) [body_w / 2 - hole_z, y]]);
module lid_holes(pts, d) { for (p = pts) translate([p[0], p[1], -1]) cylinder(d = d, h = lid_t + 20); }
module lid_front_R() {
    x0 = ped / 2 + 2;
    difference() {
        union() {
            translate([0, skirt_y0, 0]) cube([skirt_x, lid_a - skirt_y0, lid_t]);
            translate([x0, skirt_y0 + post, -8]) cube([skirt_x - post - x0, 2.4, 8]);
            translate([x0, lid_a - 2.4, -8]) cube([skirt_x - post - x0, 2.4, 8]);
            translate([x0, skirt_y0 + post, -8]) cube([2.4, lid_a - skirt_y0 - post, 8]);
        }
        translate([-1, lidar_y - ped / 2, -10]) cube([ped / 2 + 1, ped, 30]);
        lid_holes([[25, -bracket_v], [base_w / 2 + bracket_v, sk_side_w - 25]], hole_d);
    }
}
module lid_back_part(y0, y1) {
    difference() {
        union() {
            translate([0, y0, 0]) cube([skirt_x, y1 - y0, lid_t]);
            for (p = body_feet()) if (p[1] > y0 && p[1] < y1) translate([p[0], p[1], -5]) cylinder(d = 9, h = 5);
        }
        translate([-1, open_y0, -10]) cube([open_x + 1, open_y1 - open_y0, 30]);
        for (p = body_feet()) if (p[1] > y0 && p[1] < y1) translate([p[0], p[1], lid_t - insert_depth]) cylinder(d = insert_d, h = insert_depth + 1);
        children();
    }
}
module lid_mid_R() { lid_back_part(lid_a, lid_b); }
module lid_rear_R() {
    lid_back_part(lid_b, skirt_y1)
        lid_holes([[25, base_d + bracket_v], [base_w / 2 + bracket_v, skirt_d - 2 * post - sk_side_w + 25]], hole_d);
}

// Stand that lifts the lidar from the deck to just above the lid. Print it upside down.
module lidar_stand() {
    h = body_z0 - (ft + deck_t);
    s = ped - 2;
    difference() {
        union() {
            translate([-s / 2, -s / 2, 0]) cube([s, s, h]);
            for (a = [0, 90, 180, 270]) rotate([0, 0, a]) hull() {
                translate([s / 2 - 0.1, -8, 0]) cube([14, 16, 3]);
                translate([s / 2 - 0.1, -8, 0]) cube([0.1, 16, 17]);
            }
        }
        translate([-s / 2 + 2.4, -s / 2 + 2.4, -1]) cube([s - 4.8, s - 4.8, h - 2]);
        for (a = [0, 90, 180, 270]) rotate([0, 0, a]) translate([s / 2 + 8, 0, -1]) cylinder(d = hole_d, h = 30);
        for (sx = [-1, 1]) for (sy = [-1, 1]) translate([sx * lidar_holes / 2, sy * lidar_holes / 2, h - 5]) cylinder(d = 3, h = 10);
        translate([0, 0, h - 5]) cylinder(d = 16, h = 10);            // cable
        translate([-8, s / 2 - 5, -1]) cube([16, 10, 12]);             // cable out at the bottom, toward the back
    }
}

// ---- body ----
// Body tiles have a tab on top and a socket below. Tiles side by side are lined up by the
// screws through their rims.
module body_tile() { tile(body_tile_w, body_row_h, tabs = [0, 0, 0, 1], sockets = [0, 0, 1, 0]); }
module body_tile_top() { tile(body_tile_w, body_row_h, tabs = [0, 0, 0, 0], sockets = [0, 0, 1, 0]); }
// The top row of the front is narrow, wide, narrow, because the speakerphone is wider than
// one tile.
chest_w = 2 * body_tile_w;
module body_chest() {
    difference() {
        tile(chest_w, body_row_h, tabs = [0, 0, 0, 0], sockets = [0, 0, 1, 0]);
        translate([chest_w / 2, body_row_h / 2, -1]) {
            cylinder(d = spk_d + 1, h = 30);
            for (a = [45 : 90 : 315]) rotate([0, 0, a]) translate([spk_d / 2 + 8, 0, 0]) cylinder(d = hole_d, h = 30);
            translate([0, 0, 1 + skin]) cylinder(d = spk_d + 31, h = 30);   // flat seat for the cup: no ribs here
        }
    }
}
module body_chest_side() { tile(body_tile_w / 2, body_row_h, tabs = [0, 0, 0, 0], sockets = [0, 0, 0, 0]); }
module body_back_estop() {
    difference() {
        body_tile_top();
        translate([body_tile_w / 2, body_row_h * 0.62, -1]) cylinder(d = estop_hole, h = 30);
    }
}
module body_side() { tile(body_side_w, body_row_h, tabs = [0, 0, 0, 1], sockets = [0, 0, 1, 0]); }
module body_side_top() { tile(body_side_w, body_row_h, tabs = [0, 0, 0, 0], sockets = [0, 0, 1, 0]); }
module body_post() { corner_post(body_row_h); }

// Cup behind the chest tile that the speakerphone drops into. Stands on its floor.
module speaker_cup() {
    r = spk_d / 2 + 0.5;
    h = spk_h + 2;
    difference() {
        rotate_extrude($fn = 96) polygon([[0, 0], [r + 2, 0], [r + 2, h - 3 - 12], [r + 14, h - 3], [r + 14, h], [0, h]]);
        translate([0, 0, 2]) cylinder(r = r, h = h, $fn = 96);
        for (a = [45 : 90 : 315]) rotate([0, 0, a]) translate([spk_d / 2 + 8, 0, h - 9]) cylinder(d = 3, h = 10);
        translate([-9, r - 4, 2]) cube([18, 30, h]);     // cable
        cylinder(d = 40, h = 10, center = true);          // push the speaker out from behind
    }
}

// Bolts to a slot of a mast and gives an M3 insert to screw panels to. The top face is
// w = 0, v points away from the mast. The short one holds the head floor; the long one
// (mast_arm) reaches out to the body's side tiles.
module mast_clip(L = 18.5, t = 6.5) {
    difference() {
        translate([-10, 0, 0]) rotate([90, 0, 90]) linear_extrude(20)
            polygon([[0, 0], [L, 0], [L, -t], [12, -t], [4, -t - 7.5], [4, -34], [0, -34]]);
        translate([0, -1, -24]) rotate([-90, 0, 0]) cylinder(d = 5.5, h = 10);
        translate([0, L - 4.5, -insert_depth]) cylinder(d = insert_d, h = insert_depth + 1);
    }
}
module mast_arm() { mast_clip(arm_len, 8); }

// ---- head ----
hx = head_w / 2;
hy1 = head_y0 + head_d;
mast_mid_y = f_y + bar / 2;
pc = 7; // post screw, measured in from the two outside faces

module groove_line(p0, p1) {
    hull() for (p = [p0, p1]) translate([p[0], p[1], 0]) cylinder(d = groove_w, h = 10, $fn = 16);
}
// Grooves on a head plate for the robot's right half. z = 0 is the grooved face.
module head_grooves(front, back) {
    gx = hx - post / 2;
    translate([0, 0, -groove_d]) {
        groove_line([gx, head_y0 + post - post_groove], [gx, hy1 - post + post_groove]);
        if (front) groove_line([-1, head_y0 + post / 2], [hx - post + post_groove, head_y0 + post / 2]);
        if (back) groove_line([-1, hy1 - post / 2], [hx - post + post_groove, hy1 - post / 2]);
    }
}
module vent_slots(x0, x1, y0, n) {
    for (i = [0 : n - 1]) translate([0, y0 + i * 12, -10]) hull() for (x = [x0, x1]) translate([x, 0, 0]) cylinder(d = 5, h = 30);
}
// Head floor, right half, in two pieces that meet at the masts. Top face is z = 0.
module head_floor_front_R() {
    difference() {
        translate([0, head_y0, -head_plate_t]) cube([hx, mast_mid_y - head_y0, head_plate_t]);
        head_grooves(true, false);
        translate([mast_x - bar / 2 - 0.4, f_y - 0.4, -10]) cube([bar + 0.8, bar, 30]);
        translate([hx - pc, head_y0 + pc, -10]) cylinder(d = hole_d, h = 30);
        translate([mast_x, f_y - 14, -10]) cylinder(d = hole_d, h = 30);
    }
}
module head_floor_rear_R() {
    difference() {
        translate([0, mast_mid_y, -head_plate_t]) cube([hx, hy1 - mast_mid_y, head_plate_t]);
        head_grooves(false, true);
        translate([mast_x - bar / 2 - 0.4, f_y, -10]) cube([bar + 0.8, bar + 0.4, 30]);
        translate([hx - pc, hy1 - pc, -10]) cylinder(d = hole_d, h = 30);
        translate([mast_x, f_y + bar + 14, -10]) cylinder(d = hole_d, h = 30);
        translate([-1, f_y + bar + 12, -10]) cube([26, 40, 30]);               // cables up from the body
        vent_slots(50, 150, f_y + bar + 34, 3);
    }
}
// Head top plate, right half. Drawn with its grooved underside at z = 0 facing down.
module head_top_R() {
    difference() {
        translate([0, head_y0, 0]) cube([hx, head_d, head_plate_t]);
        translate([0, 0, groove_d]) head_grooves(true, true);
        for (y = [head_y0 + pc, hy1 - pc]) translate([hx - pc, y, -10]) cylinder(d = hole_d, h = 30);
        for (x = [60, 150]) translate([x, mast_mid_y, -10]) cylinder(d = 5.5, h = 30);
        vent_slots(40, 150, hy1 - 70, 4);
    }
}
// Head corner post with two slots for the panels. Stands on z = 0; the outside faces are
// x = 0 and y = 0.
module head_post() {
    H = head_post_len - 0.3;
    difference() {
        linear_extrude(H) hull() {
            translate([post_r, post_r]) circle(post_r);
            translate([post - 1, 0]) square(1);
            translate([0, post - 1]) square(1);
            translate([post - 1, post - 1]) square(1);
        }
        translate([post - post_groove, post / 2 - groove_w / 2, -1]) cube([post_groove + 1, groove_w, H + 2]);
        translate([post / 2 - groove_w / 2, post - post_groove, -1]) cube([groove_w, post_groove + 1, H + 2]);
        for (z = [-1, H - 7]) translate([pc, pc, z]) cylinder(d = insert_d, h = 8);
    }
}
// Face panels. Same coordinates as a tile: outside face on z = 0, x to the right seen from
// the front, y up.
module seam_flange(x) {
    difference() {
        translate([x, 8, 0]) cube([3, face_h - 16, face_t + 10]);
        for (y = [30, face_h / 2, face_h - 30]) translate([x - 1, y, face_t + 5.5]) rotate([0, 90, 0]) cylinder(d = hole_d, h = 5);
    }
}
module face_left() { cube([face_side_w - 0.15, face_h, face_t]); seam_flange(face_side_w - 0.15 - 3); }
module face_right() { cube([face_side_w - 0.15, face_h, face_t]); seam_flange(0); }
scr_cz = face_h / 2 - 5;
module face_centre() {
    W = face_mid_w - 0.3;
    difference() {
        union() { cube([W, face_h, face_t]); seam_flange(0); seam_flange(W - 3); }
        translate([W / 2, scr_cz, -1]) {
            translate([-scr_open[0] / 2, -scr_open[1] / 2, 0]) cube([scr_open[0], scr_open[1], 10]);
            for (sx = [-1, 1]) for (sy = [-1, 1]) translate([sx * (scr_body[0] / 2 + 7), sy * (scr_body[1] / 2 - 12), 0]) cylinder(d = hole_d, h = 10);
            translate([0, scr_open[1] / 2 + 28, 0]) {
                cylinder(d = cam_lens_d, h = 10);
                for (sx = [-1, 1]) for (sy = [-1, 1]) translate([sx * cam_holes[0] / 2, sy * cam_holes[1] / 2, 0]) cylinder(d = 2.4, h = 10);
            }
        }
    }
}
// Presses one side edge of the screen against the back of the face. Two needed.
module screen_clamp() {
    L = scr_body[1];
    difference() {
        union() { cube([18, L, 3]); cube([9, L, 3 + scr_t]); }
        for (y = [12, L - 12]) translate([4.5, y, -1]) cylinder(d = hole_d, h = 30);
    }
}
// Plate across the back of the two masts that carries the Jetson.
jp_w = mast_gap + 2 * bar;
jp_h = 120;
module jetson_plate() {
    difference() {
        cube([jp_w, jp_h, head_plate_t]);
        for (x = [bar / 2, jp_w - bar / 2]) for (y = [20, jp_h - 20]) translate([x, y, -1]) cylinder(d = 5.5, h = 10);
        translate([jp_w / 2, jp_h / 2, -1]) for (sx = [-1, 1]) for (sy = [-1, 1])
            translate([sx * jetson_holes[0] / 2, sy * jetson_holes[1] / 2, 0]) cylinder(d = hole_d, h = 10);
        for (x = [40, jp_w - 40]) for (y = [12, jp_h - 12]) translate([x - 6, y - 1.5, -1]) cube([12, 3, 10]); // zip ties
    }
}

// A small pair that uses every tile feature. Print this first.
module test_pair() {
    tile(60, 60, tabs = [0, 1, 0, 0], sockets = [0, 0, 0, 0]);
    translate([75, 0, 0]) tile(60, 60, tabs = [0, 0, 0, 0], sockets = [1, 0, 0, 0]);
}

// =====================================================================================
// Assembly
// =====================================================================================
module both() { children(); mirror([1, 0, 0]) children(); }
module four_posts(x, y0, y1, z) {
    translate([-x, y0, z]) children();
    translate([x, y0, z]) rotate([0, 0, 90]) children();
    translate([x, y1, z]) rotate([0, 0, 180]) children();
    translate([-x, y1, z]) rotate([0, 0, 270]) children();
}
module skirt_brackets() {
    for (x = [-25, 25]) {
        translate([x, 0, fz]) rotate([0, 0, 180]) skirt_bracket();
        translate([x, base_d, fz]) skirt_bracket();
    }
    for (y = [sk_side_w - 25, skirt_d - 2 * post - sk_side_w + 25]) {
        translate([base_w / 2, y, fz]) rotate([0, 0, -90]) skirt_bracket();
        translate([-base_w / 2, y, fz]) rotate([0, 0, 90]) skirt_bracket();
    }
}
module skirt() {
    z = skirt_z0 + gap / 2;
    for (i = [1 : 4]) {
        color(pal[(i * 3) % 8]) wall_at([-skirt_x + post + (i - 1) * sk_front_w, skirt_y0, z], 0) skirt_front(i);
        color(pal[(i * 3 + 4) % 8]) wall_at([skirt_x - post - (i - 1) * sk_front_w, skirt_y1, z], 180)
            if (i == 1) skirt_rear_switch(); else if (i == 4) skirt_end_R(); else skirt_mid();
    }
    for (side = [0, 1]) {
        p = side == 0 ? [skirt_x, skirt_y0 + post, z] : [-skirt_x, skirt_y1 - post, z];
        a = side == 0 ? 90 : 270;
        color(pal[2 + side * 3]) wall_at(p, a) skirt_side();
        color(pal[3]) wall_at(p, a) translate([sk_side_w, 0, 0]) fender();
        color(pal[7 - side * 6]) wall_at(p, a) translate([sk_side_w + fender_len, 0, 0]) skirt_side();
    }
    color("white") four_posts(skirt_x, skirt_y0, skirt_y1, z) skirt_post();
}
module lid() {
    translate([0, 0, skirt_top]) {
        color("#2f3540") { lid_front_R(); both() { lid_mid_R(); lid_rear_R(); } }
        color("#4b5563") mirror([1, 0, 0]) lid_front_R();   // battery hatch
    }
}
module body_row(r) {
    z = body_z0 + r * body_row_h + gap / 2;
    top = r == body_rows - 1;
    xl = -body_w / 2 + post;
    yb = body_y0 + body_d;
    if (top) {
        color(pal[5]) wall_at([xl, body_y0, z], 0) body_chest_side();
        color(pal[6]) wall_at([xl + body_tile_w / 2, body_y0, z], 0) body_chest();
        color(pal[5]) wall_at([xl + body_tile_w / 2 + chest_w, body_y0, z], 0) body_chest_side();
    } else for (c = [0 : 2])
        color(pal[(r * 3 + c * 5) % 8]) wall_at([xl + c * body_tile_w, body_y0, z], 0) body_tile();
    for (c = [0 : 2]) color(pal[(r * 3 + c * 5 + 2) % 8]) wall_at([-xl - c * body_tile_w, yb, z], 180)
        if (!top) body_tile(); else if (c == 1) body_back_estop(); else body_tile_top();
    for (c = [0 : 1]) {
        color(pal[(r * 5 + c * 3 + 1) % 8]) wall_at([body_w / 2, body_y0 + post + c * body_side_w, z], 90)
            if (top) body_side_top(); else body_side();
        color(pal[(r * 5 + c * 3 + 4) % 8]) wall_at([-body_w / 2, yb - post - c * body_side_w, z], 270)
            if (top) body_side_top(); else body_side();
    }
    color("white") four_posts(body_w / 2, body_y0, yb, z) body_post();
}
module body_clips(rs) {
    for (r = rs) for (s = [-1, 1])
        translate([s * (mast_x + bar / 2), mast_mid_y, body_z0 + r * body_row_h - gap / 2 - flange_t - 0.1])
            rotate([0, 0, s * -90]) mast_arm();
}
module head_clips() {
    for (s = [-1, 1]) {
        translate([s * mast_x, f_y, head_floor_z - head_plate_t]) rotate([0, 0, 180]) mast_clip();
        translate([s * mast_x, f_y + bar, head_floor_z - head_plate_t]) mast_clip();
    }
}
module head_floor() { translate([0, 0, head_floor_z]) both() { head_floor_front_R(); head_floor_rear_R(); } }
module head_posts() { four_posts(hx, head_y0, hy1, head_floor_z + 0.15) head_post(); }
module face() {
    z = head_floor_z - groove_d + 0.3;
    x0 = -face_total / 2;
    y = head_y0 + post / 2 - face_t / 2;
    color(pal[1]) wall_at([x0, y, z], 0) face_left();
    color(pal[1]) wall_at([x0 + face_side_w, y, z], 0) translate([0.15, 0, 0]) face_centre();
    color(pal[1]) wall_at([x0 + face_side_w + face_mid_w, y, z], 0) translate([0.15, 0, 0]) face_right();
}
module jetson_plate_placed() {
    translate([-jp_w / 2, f_y + bar + head_plate_t, head_floor_z + head_post_len / 2 - jp_h / 2]) rotate([90, 0, 0]) jetson_plate();
}
module head_top() { translate([0, 0, head_top_z]) both() head_top_R(); }
module lidar_stand_placed() { translate([0, lidar_y, ft + deck_t]) lidar_stand(); }
module speaker_cup_placed() {
    translate([0, body_y0 + skin + spk_h + 2, body_z0 + (body_rows - 0.5) * body_row_h]) rotate([90, 0, 0]) speaker_cup();
}

module assembly() {
    S(1, ALU) frame_base();
    S(2, ALU) frame_masts();
    S(3, ALU) frame_top();
    S(4, "#1f2937") deck();
    S(5, "#9ca3af") casters();
    S(6, "#6b7280") drive();
    S(6, "#18191b") wheels();
    if (step == 7) color(HL) electrics(); else if (step > 7) electrics();
    S(8, "#e5e7eb") skirt_brackets();
    S(9, "#e5e7eb") lidar_stand_placed();
    S(9, "#111827") lidar();
    if (step == 10) color(HL) skirt(); else if (step > 10) skirt();
    S(10, "#111827") tof_sensors();
    S(10, "#9ca3af") power_switch();
    if (step == 11) color(HL) lid(); else if (step > 11) lid();
    if (step == 12) color(HL) body_row(0); else if (step > 12) body_row(0);
    if (step == 13) color(HL) { for (r = [1 : body_rows - 1]) body_row(r); } else if (step > 13) { for (r = [1 : body_rows - 1]) body_row(r); }
    S(13, "#e5e7eb") body_clips([1 : body_rows]);
    S(13, "#e5e7eb") speaker_cup_placed();
    S(13, "#23262b") speaker();
    if (step >= 13) estop();
    S(14, "#e5e7eb") head_clips();
    S(14, pal[0]) head_floor();
    S(15, "#e5e7eb") jetson_plate_placed();
    if (step == 15) color(HL) jetson(); else if (step > 15) jetson();
    S(16, pal[2]) head_posts();
    if (step == 16) color(HL) face(); else if (step > 16) face();
    if (step >= 16) screen();
    S(17, "#3d7eff") led_strip();
    SA(17, "#dff4ff", 0.3) windows();
    S(18, pal[0]) head_top();
}

// =====================================================================================
// One part on the print bed
// =====================================================================================
if (part == "assembly") assembly();
else if (part == "test_pair") test_pair();
else if (part == "test_post") corner_post(60);
else if (part == "skirt_front_1") skirt_front(1);
else if (part == "skirt_front_2") skirt_front(2);
else if (part == "skirt_front_3") skirt_front(3);
else if (part == "skirt_front_4") skirt_front(4);
else if (part == "skirt_rear_switch") skirt_rear_switch();
else if (part == "skirt_mid") skirt_mid();
else if (part == "skirt_end_R") skirt_end_R();
else if (part == "skirt_side") skirt_side();
else if (part == "skirt_post") rotate([-90, 0, 0]) skirt_post();
else if (part == "fender") translate([0, 0, fender_out]) fender();
else if (part == "skirt_bracket") rotate([0, 90, 0]) skirt_bracket();
else if (part == "lid_front_R") rotate([180, 0, 0]) lid_front_R();
else if (part == "lid_front_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_front_R();
else if (part == "lid_mid_R") rotate([180, 0, 0]) lid_mid_R();
else if (part == "lid_mid_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_mid_R();
else if (part == "lid_rear_R") rotate([180, 0, 0]) lid_rear_R();
else if (part == "lid_rear_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_rear_R();
else if (part == "lidar_stand") rotate([180, 0, 0]) lidar_stand();
else if (part == "body_tile") body_tile();
else if (part == "body_tile_top") body_tile_top();
else if (part == "body_chest") body_chest();
else if (part == "body_chest_side") body_chest_side();
else if (part == "body_back_estop") body_back_estop();
else if (part == "body_side") body_side();
else if (part == "body_side_top") body_side_top();
else if (part == "body_post") rotate([-90, 0, 0]) body_post();
else if (part == "mast_clip") rotate([0, 90, 0]) mast_clip();
else if (part == "mast_arm") rotate([0, 90, 0]) mast_arm();
else if (part == "speaker_cup") speaker_cup();
else if (part == "head_floor_front_R") head_floor_front_R();
else if (part == "head_floor_front_L") mirror([1, 0, 0]) head_floor_front_R();
else if (part == "head_floor_rear_R") head_floor_rear_R();
else if (part == "head_floor_rear_L") mirror([1, 0, 0]) head_floor_rear_R();
else if (part == "head_top_R") rotate([180, 0, 0]) head_top_R();
else if (part == "head_top_L") rotate([180, 0, 0]) mirror([1, 0, 0]) head_top_R();
else if (part == "head_post") rotate([-90, 0, 0]) head_post();
else if (part == "face_left") face_left();
else if (part == "face_centre") face_centre();
else if (part == "face_right") face_right();
else if (part == "screen_clamp") screen_clamp();
else if (part == "jetson_plate") jetson_plate();
// Groups in their assembled position, for the interference check in hardware/README.md.
else if (part == "g_frame") { frame_base(); frame_masts(); frame_top(); deck(); }
else if (part == "g_drive") { casters(); drive(); wheels(); }
else if (part == "g_brackets") skirt_brackets();
else if (part == "g_skirt") skirt();
else if (part == "g_lid") lid();
else if (part == "g_stand") { lidar_stand_placed(); lidar(); }
else if (part == "g_body") for (r = [0 : body_rows - 1]) body_row(r);
else if (part == "g_clips") { body_clips([1 : body_rows]); head_clips(); }
else if (part == "g_cup") { speaker_cup_placed(); }
else if (part == "g_floor") head_floor();
else if (part == "g_posts") head_posts();
else if (part == "g_face") face();
else if (part == "g_windows") windows();
else if (part == "g_top") head_top();
else if (part == "g_jetson") { jetson_plate_placed(); jetson(); }
else if (part == "g_electrics") electrics();
else assert(false, str("unknown part: ", part));
