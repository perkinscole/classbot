// Classbot, retro version: the whole robot. Frame as built, every bought part, a printed
// skeleton (corner posts, rails, a belt) and flat aluminum sheets screwed on as the skin.
//
//   part = "assembly"     shows the robot. Set "step" to see it part-built (used by the manual).
//   part = "<name>"       lays one printed part on the bed for export. Names are at the bottom.
//   part = "dxf_<sheet>"  one aluminum sheet as a flat outline with its holes, for DXF export.
//   part = "sheets_info"  prints every sheet's size and hole list.
//
// All sizes in millimeters. x is left to right (0 = middle), y is front to back
// (0 = front face of the front bar), z is up from the floor.
//
// Numbers marked "measured" came from the built frame. Numbers marked TODO are taken from
// product listings or guessed: measure the real part and change them BEFORE printing or
// cutting what depends on them. hardware/README.md lists which parts those are.

part = "assembly";
step = 99;      // show assembly steps 1..step. The newest step is drawn orange.
hide_front = false;   // leave the front body sheets off, to see the posts and rails behind
name_text = "CLASSBOT";   // text on the chest plate. The robot's name is not decided (SPEC 12).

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

/* [Bought parts that printed parts and sheets are cut to fit] */
tof_hole = 12;          // TODO measure: round window in the metal for one distance sensor
tof_win = [20, 10];     // TODO measure: opening in the printed holder behind it
switch_hole = 12.3;     // TODO measure: thread of the power toggle switch
estop_hole = 22.3;      // TODO measure: thread of the emergency-stop button
spk_d = 124;            // TODO measure: speakerphone diameter (Anker S330)
spk_h = 30;             // TODO measure: speakerphone height
spk_cable = [0, -30, 20]; // TODO measure: where the speaker's cable leaves its underside [x, y, hole]
scr_open = [109, 66];   // TODO measure: lit area of the 5 inch screen
scr_body = [122, 78];   // TODO measure: outside of the screen's circuit board
scr_t = 8;              // TODO measure: thickness of the screen
cam_lens_d = 18;        // TODO measure: camera lens barrel
cam_holes = [21, 12.5]; // TODO measure: camera mounting hole spacing (M2)
jetson_holes = [86, 58];// TODO measure: Jetson mounting hole spacing
lidar_sz = [56, 56, 41];
lidar_holes = 43;       // TODO measure: lidar mounting hole spacing (square)

/* [Aluminum sheet] */
sheet_t = 1.0;          // thickness of the sheet you buy. 1 mm (0.040 inch) is the design size.
sheet_r = 2;            // rounded sheet corners

/* [Screws: M3] */
hole_d = 3.4;           // clearance hole
insert_d = 4.0;         // hole for an M3 heat-set insert. Check with the test corner first.
insert_depth = 6.5;
gap = 0.3;

/* [Skirt] */
skirt_clear = 25;       // floor to the bottom edge of the skirt
skirt_room = 60;        // top of the frame to the top of the skirt
fender_len = 120;
lid_t = 3;
post = 18;              // skirt and head corner posts are square, this wide
post_r = 6;
slap = 10;              // how far a skirt sheet laps onto a post

/* [Body] */
body_w = 360;
body_d = 260;
body_y0 = 138;          // front face of the body
lidar_y = 85;           // centre of the lidar, back from the front of the base
bpost = 28;             // body corner post: an L, this long on each leg
bpost_t = 9;            // thickness of its legs
bpost_r = 10;
blap = 14;              // how far a body sheet laps onto posts and rails
band = 16;              // printed band showing between the lower and upper sheets
rail_t = 8.5;
fl_t = 4;               // rail's inside flange
fl_w = 16;

/* [Head] */
head_w = 424;
head_d = 250;
head_y0 = 133;
head_post_len = 245;
head_plate_t = 4;
groove_w = 3.4;         // slot that holds the 3 mm face and window panels
groove_d = 1.6;
post_groove = 5;
face_t = 3;             // face = 1 mm aluminum + 2 mm print, or 3 mm print in the middle

$fn = 48;
// ---------------- derived ----------------
rb = sheet_t + 0.3;             // depth of the step a sheet sits in
fz = caster_h;                  // underside of the frame
ft = fz + bar;                  // top of the base frame
mast_x = mast_gap / 2 + bar / 2;  // centre of a mast
mast_mid_y = f_y + bar / 2;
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
fender_out = base_w / 2 + wheel_gap + wheel_w + 8 - skirt_x;
body_z0 = skirt_top + lid_t;
body_h = head_floor_z - head_plate_t - 2 - body_z0;
seg = body_h / 4;               // one corner post piece
fl_c = rail_t + fl_w / 2;       // body plane to the screws in a rail's flange
arm_len = body_w / 2 - fl_c - (mast_gap / 2 + bar) + 4.5;
face_h = head_post_len + 2 * groove_d - 0.6;
face_total = head_w - 2 * (post - post_groove) - 0.6;
face_side_w = 120;
face_mid_w = face_total - 2 * face_side_w;
win_side_w = head_d - 2 * (post - post_groove) - 0.6;
br_d = post - rb - 0.2;         // skirt bracket: frame face to the back of the sheet
br_lid = 7;                     // frame face to the bracket's lid screw
br_front_x = 100;               // brackets on the front and rear bars, left and right of centre
br_side_y = 70;                 // brackets on the side bars, from the front and from the rear

RED = "#c8372d"; CREAM = "#f1e6cc"; TEAL = "#2a9d8f"; AMBER = "#ffb000";
SKIN = "#c9ced4";
ALU = "#3b4252";
HL = "#ff7a00";

module S(s, c) { if (step >= s) color(step == s ? HL : c) children(); }
module SA(s, c, a) { if (step >= s) color(step == s ? HL : c, a) children(); }
module G(s) { if (step == s) color(HL) children(); else if (step > s) children(); }

// Stand a flat part up as a wall. p is the wall's left end seen from outside. In the part's
// own coordinates x runs along the wall, y is up and z points into the robot.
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
tof_x = [-150, -45, 45, 150];
tof_z = 110;
module tof_sensors() {
    for (x = tof_x) translate([x - 9, skirt_y0 + rb + 7, tof_z - 6]) cube([18, 5, 12]);
}
spk_z = body_z0 + body_h / 2 + 180;      // centre of the speaker
module speaker() { translate([0, body_y0 + rb - sheet_t, spk_z]) rotate([90, 0, 0]) cylinder(d = spk_d, h = spk_h - 0.2); }
estop_z = body_z0 + body_h / 2 + 210;
module estop() {
    translate([0, body_y0 + body_d, estop_z]) rotate([-90, 0, 0]) {
        color("#ffd400") cylinder(d = 60, h = 4);
        color("#d0021b") translate([0, 0, 4]) cylinder(d = 40, h = 26);
    }
}
switch_x = 150;     // power switch, measured from the middle of the rear sheet
switch_z = 110;
module power_switch() { translate([switch_x, skirt_y1, switch_z]) rotate([-90, 0, 0]) cylinder(d = 12, h = 22); }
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
// Aluminum sheets. Each is [width, height, [[x, y, hole diameter], ...]], measured from
// the sheet's bottom left corner as you look at it from outside the robot.
// =====================================================================================
sk_sh_h = skirt_h - 0.5;
sk_e = slap / 2 - 0.25;                  // sheet edge to the screws in a post
sk_rows = [25 - 0.25, sk_sh_h - 25 + 0.25];
sk_front_w = skirt_w - 2 * (post - slap) - 0.5;
fb0 = skirt_d / 2 - fender_len / 2 + 0.2; // corner to the fender body, along a side wall
flap = 12;                                // how far a side sheet laps onto the fender
sk_side_w = fb0 - 0.25 - (post - slap) - 0.25;
function rows(xs, ys, d = hole_d) = [for (x = xs) for (y = ys) [x, y, d]];
function sh_skirt_base() = rows([sk_e, sk_front_w / 2 - br_front_x, sk_front_w / 2 + br_front_x, sk_front_w - sk_e], sk_rows);
tof_sy = tof_z - skirt_z0 - 0.25;
tof_screw = 11;     // sensor ring screws, above and below the window
function sh_skirt_front() = [sk_front_w, sk_sh_h, concat(sh_skirt_base(),
    [for (x = tof_x) [sk_front_w / 2 + x, tof_sy, tof_hole]],
    rows([for (x = tof_x) sk_front_w / 2 + x], [tof_sy - tof_screw, tof_sy + tof_screw]))];
function sh_skirt_rear() = [sk_front_w, sk_sh_h, concat(sh_skirt_base(),
    [[sk_front_w / 2 - switch_x, switch_z - skirt_z0 - 0.25, switch_hole]])];
function sh_skirt_side() = [sk_side_w, sk_sh_h,
    rows([sk_e, post + br_side_y - (post - slap) - 0.25, sk_side_w - flap / 2 + 0.25], sk_rows)];

b_x0 = bpost - blap + 0.3;               // corner to the edge of a body sheet
b_sh_h = body_h / 2 - band - 0.6;
b_e = blap / 2 - 0.3;                    // sheet edge to its screws
b_wide_w = body_w - 2 * b_x0;
b_side_w = body_d - 2 * b_x0;
post_ins = [40, seg - 40];               // inserts in one post piece
b_ys = [for (z = [post_ins[0], post_ins[1], seg + post_ins[0], seg + post_ins[1]]) z - band / 2 - 0.3];
half_len = (body_w - 2 * bpost) / 2;
side_len = body_d - 2 * bpost;
half_ins = [30, half_len - 30];
side_ins = [30, side_len / 2, side_len - 30];
side_fl = [30, body_y0 + body_d - mast_mid_y - bpost, mast_mid_y - body_y0 - bpost, side_len - 30];
wide_us = [for (u = half_ins) for (o = [bpost, bpost + half_len]) o + u - b_x0];
side_us = [for (u = side_ins) bpost + u - b_x0];
function sh_body(W, us) = concat(rows([b_e, W - b_e], b_ys), rows(us, [b_e, b_sh_h - b_e]));
function sh_body_wide() = [b_wide_w, b_sh_h, sh_body(b_wide_w, wide_us)];
function sh_body_side() = [b_side_w, b_sh_h, sh_body(b_side_w, side_us)];
// chest: the upper front sheet, with the speaker ring, two dials and the name plate
b_up_z = body_z0 + body_h / 2 + band / 2 + 0.3;    // bottom edge of the upper sheets
spk_c = [b_wide_w / 2, spk_z - b_up_z];
spk_ro = spk_d / 2 + 0.5 + 9.5;
spk_rs = spk_d / 2 + 0.5 + 4.75;       // screw circle
dial_p = [for (s = [-1, 1]) [b_wide_w / 2 + s * 45, 52]];
plate_c = [b_wide_w / 2, 292];
plate_sz = [150, 30];
function sh_body_chest() = [b_wide_w, b_sh_h, concat(sh_body(b_wide_w, wide_us),
    [for (a = [45 : 90 : 315]) [spk_c[0] + spk_rs * cos(a), spk_c[1] + spk_rs * sin(a), hole_d]],
    [[spk_c[0] + spk_cable[0], spk_c[1] + spk_cable[1], spk_cable[2]]],
    [for (p = dial_p) [p[0], p[1], hole_d]],
    [for (s = [-1, 1]) [plate_c[0] + s * 60, plate_c[1], hole_d]])];
function sh_body_estop() = [b_wide_w, b_sh_h, concat(sh_body(b_wide_w, wide_us),
    [[b_wide_w / 2, estop_z - b_up_z, estop_hole]])];
face_sk = [face_side_w - 0.35, face_h - 0.2];
function sh_face() = [face_sk[0], face_sk[1], rows([15, face_sk[0] - 15], [20, face_sk[1] - 20])];

sheet_names = ["skirt_front", "skirt_rear", "skirt_side", "body_wide", "body_chest", "body_estop", "body_side", "face"];
sheet_qty = [1, 1, 4, 2, 1, 1, 4, 2];
function sheet(n) =
    n == "skirt_front" ? sh_skirt_front() : n == "skirt_rear" ? sh_skirt_rear() :
    n == "skirt_side" ? sh_skirt_side() : n == "body_wide" ? sh_body_wide() :
    n == "body_chest" ? sh_body_chest() : n == "body_estop" ? sh_body_estop() :
    n == "body_side" ? sh_body_side() : n == "face" ? sh_face() : undef;
module sheet2d(s) {
    difference() {
        translate([sheet_r, sheet_r]) offset(sheet_r) square([s[0] - 2 * sheet_r, s[1] - 2 * sheet_r]);
        for (h = s[2]) translate([h[0], h[1]]) circle(d = h[2]);
    }
}
// A sheet in wall coordinates: its outside face sits 0.3 below the printed faces around it.
show_screws = true;     // draw the screw heads in the assembly picture
module sheet_on(n, x, y) {
    translate([x, y, rb - sheet_t]) linear_extrude(sheet_t) sheet2d(sheet(n));
    if (show_screws && part == "assembly") color("#6b7280") for (h = sheet(n)[2]) if (h[2] == hole_d)
        translate([x + h[0], y + h[1], rb - sheet_t - 1.6]) cylinder(d = 5.7, h = 1.6, $fn = 16);
}

// =====================================================================================
// Printed parts
// =====================================================================================

// Corner post with a step on each outside face for the sheets. It stands on z = 0; the two
// outside faces are x = 0 and y = 0. th = 0 makes it solid, otherwise an L this thick.
module step_post(H, P, lap, r, th, zs) {
    u = P - lap / 2;
    difference() {
        linear_extrude(H) difference() {
            hull() {
                translate([r, r]) circle(r);
                translate([P - 1, 0]) square(1);
                translate([0, P - 1]) square(1);
                translate([P - 1, P - 1]) square(1);
            }
            if (th > 0) translate([th, th]) square(P);
        }
        translate([P - lap, -1, -1]) cube([lap + 1, rb + 1, H + 2]);
        translate([-1, P - lap, -1]) cube([rb + 1, lap + 1, H + 2]);
        for (z = zs) {
            translate([u, rb - 0.01, z]) rotate([-90, 0, 0]) cylinder(d = insert_d, h = insert_depth);
            translate([rb - 0.01, u, z]) rotate([0, 90, 0]) cylinder(d = insert_d, h = insert_depth);
        }
        // a short piece of 1.75 mm filament in these holes lines one post piece up with the next
        if (th > 0) for (z = [-1, H - 7]) translate([th / 2, th / 2, z]) cylinder(d = 2.1, h = 8, $fn = 16);
    }
}
module skirt_post() { step_post(skirt_h - gap, post, slap, post_r, 0, [50 - skirt_z0 - gap / 2, 125 - skirt_z0 - gap / 2]); }
module body_post() { step_post(seg - gap, bpost, blap, bpost_r, bpost_t, [post_ins[0] - gap / 2, post_ins[1] - gap / 2]); }

// Wheel cover, in wall coordinates: z = 0 is the outside plane of the skirt and the bulge
// sticks out to z = -fender_out. Open at the bottom and toward the inside. The side sheets
// lap onto its two side flanges. Print it standing on its open bottom end.
module fender() {
    L = fender_len - 0.4;
    H = skirt_h - gap;
    wall = 2.4;
    back = rb + 8;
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
            cube([L, H, back]);
            translate([-flap, 0, rb]) cube([L + 2 * flap, H, back - rb]);
        }
        translate([0, H - wall, 0]) rotate([90, 0, 0]) translate([0, 0, -1]) linear_extrude(H) prof(wall);
        translate([6, -1, -wall - 0.5]) cube([L - 12, H - wall + 1, back + wall + 2]);
        for (x = [-flap / 2, L + flap / 2]) for (y = [50, 125]) translate([x, y - skirt_z0 - gap / 2, rb - 0.01]) cylinder(d = insert_d, h = insert_depth);
    }
}

// Holds the skirt sheets and the lid to the frame. u runs along the bar, v points away from
// the frame's outside face, w is up from the underside of the frame. One M5 screw and T-nut
// into the bar's slot. Print it lying on the face that touches the frame.
module skirt_bracket() {
    wd = 24;
    w0 = 42 - fz;
    w1 = skirt_top - fz - 0.2;
    difference() {
        translate([-wd / 2, 0, w0]) cube([wd, br_d, w1 - w0]);
        translate([0, -1, bar / 2]) rotate([-90, 0, 0]) cylinder(d = 5.5, h = br_d + 2);
        translate([0, 4, bar / 2]) rotate([-90, 0, 0]) cylinder(d = 10.5, h = br_d);
        for (z = [50, 125]) translate([0, br_d + 0.01, z - fz]) rotate([90, 0, 0]) cylinder(d = insert_d, h = insert_depth);
        translate([0, br_lid, w1 - insert_depth]) cylinder(d = insert_d, h = insert_depth + 1);
    }
}

// Distance sensor mount: the holder goes behind the sheet, the ring in front, and two
// screws through ring and sheet pull them together. The sensor sticks to the holder's back.
module tof_holder() {
    difference() {
        translate([-12, -17, 0]) cube([24, 34, 7]);
        translate([-tof_win[0] / 2, -tof_win[1] / 2, -1]) cube([tof_win[0], tof_win[1], 9]);
        for (s = [-1, 1]) translate([0, s * tof_screw, -1]) cylinder(d = insert_d, h = 9);
    }
}
module tof_ring() {
    difference() {
        rotate_extrude() polygon([[tof_hole / 2, 0], [17, 0], [17, 1.5], [15.5, 3], [tof_hole / 2 + 1.5, 3]]);
        for (s = [-1, 1]) translate([0, s * tof_screw, -1]) cylinder(d = hole_d, h = 9);
    }
}

// ---- lid over the skirt, in six pieces. Drawn top face up, for the robot's right side. ----
// front: in front of the body (the left one is the battery hatch). mid: beside the body,
// over the wheel. rear: beside and behind the body.
lid_a = body_y0 - 2;                                  // front | mid
lid_b = skirt_y0 + fb0 + fender_len - 0.4;            // mid | rear
ped = 62; // room left for the lidar stand
open_x = body_w / 2 - fl_c - fl_w / 2 - 4;            // opening inside the body
open_y0 = body_y0 + fl_c + fl_w / 2 + 4;
open_y1 = body_y0 + body_d - fl_c - fl_w / 2 - 4;
// where the body's bottom rails screw down into the lid
function rail_feet() = concat(
    [for (u = half_ins) for (y = [body_y0 + fl_c, body_y0 + body_d - fl_c]) [half_len - u, y]],
    [for (u = [side_fl[0], side_fl[3]]) [body_w / 2 - fl_c, body_y0 + bpost + u]]);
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
        lid_holes([[br_front_x, -br_lid], [base_w / 2 + br_lid, br_side_y]], hole_d);
    }
}
module lid_back_part(y0, y1) {
    difference() {
        union() {
            translate([0, y0, 0]) cube([skirt_x, y1 - y0, lid_t]);
            for (p = rail_feet()) if (p[1] > y0 && p[1] < y1) translate([p[0], p[1], -5]) cylinder(d = 9, h = 5);
        }
        translate([-1, open_y0, -10]) cube([open_x + 1, open_y1 - open_y0, 30]);
        for (p = rail_feet()) if (p[1] > y0 && p[1] < y1) translate([p[0], p[1], lid_t - insert_depth]) cylinder(d = insert_d, h = insert_depth + 1);
        children();
    }
}
module lid_mid_R() { lid_back_part(lid_a, lid_b); }
module lid_rear_R() {
    lid_back_part(lid_b, skirt_y1)
        lid_holes([[br_front_x, base_d + br_lid], [base_w / 2 + br_lid, base_d - br_side_y]], hole_d);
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
// A rail runs along one edge of a sheet, between two corner posts. In wall coordinates:
// x along the wall, y up, z into the robot. The sheet laps onto the stepped part and screws
// into the inserts there; the rest shows as a printed band. The flange along the bottom
// screws down to the lid, or takes the arms from the masts.
//   belt = false: the edge rail, used at the bottom of the body and, turned over, at the top
//   belt = true:  the belt at mid height, with a sheet above and a sheet below
module rail(Ln, belt, ins_u, fl_u) {
    L = Ln - 0.4;
    h = belt ? 2 * blap + band : blap + band / 2;
    f = rail_t + fl_w;
    translate([0.2, 0, 0]) difference() {
        rotate([90, 0, 90]) linear_extrude(L) polygon(belt ?
            [[0, rb], [blap, rb], [blap, 0], [blap + band, 0], [blap + band, rb], [h, rb], [h, rail_t], [fl_t, rail_t], [fl_t, f], [0, f]] :
            [[0, 0], [band / 2, 0], [band / 2, rb], [h, rb], [h, rail_t], [fl_t, rail_t], [fl_t, f], [0, f]]);
        for (u = ins_u) for (y = belt ? [blap / 2, h - blap / 2] : [band / 2 + blap / 2])
            translate([u - 0.2, y, rb - 0.01]) cylinder(d = insert_d, h = insert_depth);
        for (u = fl_u) translate([u - 0.2, -1, fl_c]) rotate([-90, 0, 0]) cylinder(d = hole_d, h = fl_t + 2);
    }
}
edge_h = blap + band / 2;
belt_h = 2 * blap + band;
module rail_edge_half() { rail(half_len, false, half_ins, half_ins); }
module rail_edge_side() { rail(side_len, false, side_ins, side_fl); }
module rail_belt_half() { rail(half_len, true, half_ins, half_ins); }
module rail_belt_side() { rail(side_len, true, side_ins, side_fl); }

// Ring that holds the speakerphone against the chest sheet. Back face on z = 0. Four
// screws come through the sheet from inside the body. Print it front face down.
module speaker_ring() {
    ri = spk_d / 2 + 0.5;
    h = spk_h + 2;
    difference() {
        rotate_extrude($fn = 120) polygon([[ri, 0], [spk_ro, 0], [spk_ro, h - 6], [spk_ro - 5, h], [ri - 4, h], [ri - 4, h - 2], [ri, h - 2]]);
        for (a = [45 : 90 : 315]) rotate([0, 0, a]) translate([spk_rs, 0, -0.01]) cylinder(d = insert_d, h = insert_depth);
    }
}
// A knob that turns and does nothing. One screw from inside the body, not fully tight.
module dial() {
    difference() {
        union() {
            cylinder(d1 = 38, d2 = 34, h = 12, $fn = 12);
            translate([-2, 0, 0]) cube([4, 19, 13.5]);
        }
        translate([0, 0, -0.01]) cylinder(d = insert_d, h = insert_depth);
    }
}
module nameplate() {
    difference() {
        hull() {
            translate([-plate_sz[0] / 2, -plate_sz[1] / 2, 0]) cube([plate_sz[0], plate_sz[1], 5]);
            translate([-plate_sz[0] / 2 + 2, -plate_sz[1] / 2 + 2, 0]) cube([plate_sz[0] - 4, plate_sz[1] - 4, 7.5]);
        }
        for (s = [-1, 1]) translate([s * 60, 0, -0.01]) cylinder(d = insert_d, h = insert_depth);
    }
    plate_text();
}
module plate_text() {
    translate([0, 0, 7.4]) linear_extrude(1.3) text(name_text, size = 13, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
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
        translate([ant_p[0], ant_p[1], -10]) cylinder(d = hole_d, h = 30);   // antenna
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
// Face. Same coordinates as a wall part: outside face on z = 0. The left and right
// thirds are a 1 mm aluminum skin on a 2 mm printed backing; four screws with nuts hold
// each pair together. The middle third is printed and holds the screen and the camera.
module seam_flange(x) {
    difference() {
        translate([x, 8, 0]) cube([3, face_h - 16, face_t + 10]);
        for (y = [30, face_h / 2, face_h - 30]) translate([x - 1, y, face_t + 5.5]) rotate([0, 90, 0]) cylinder(d = hole_d, h = 5);
    }
}
module face_back(fx) {
    difference() {
        union() {
            translate([0, 0, sheet_t]) cube([face_side_w - 0.15, face_h, face_t - sheet_t]);
            translate([0, 0, sheet_t]) seam_flange(fx);
        }
        for (h = sh_face()[2]) translate([h[0] + 0.1, h[1] + 0.1, -1]) cylinder(d = h[2], h = 10);
    }
}
module face_left() { face_back(face_side_w - 0.15 - 3); }
module face_right() { face_back(0); }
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

// Antenna: a fat stem with a ball, nothing thin or pointed. One screw up through the head's
// top plate. Stands on z = 0.
ant_p = [150, head_y0 + 60];
module antenna() {
    difference() {
        union() {
            cylinder(d1 = 22, d2 = 12, h = 50);
            hull() { translate([0, 0, 38]) cylinder(d = 12, h = 1); translate([0, 0, 62]) sphere(d = 28); }
        }
        translate([0, 0, -0.01]) cylinder(d = insert_d, h = insert_depth);
    }
}

// A short post and a short rail with every feature. Print these first, press in the
// inserts and try a scrap of sheet in the steps.
module test_corner() {
    step_post(50, bpost, blap, bpost_r, bpost_t, [25]);
    translate([40, 0, 0]) rotate([90, 0, 0]) translate([0, 0, -rail_t - fl_w]) rail(60, false, [30], [30]);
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
// The four walls of a box, each given its own children: 0 front, 1 right, 2 back, 3 left.
module skirt_wall(i, z) {
    p = [[-skirt_x, skirt_y0, z], [skirt_x, skirt_y0, z], [skirt_x, skirt_y1, z], [-skirt_x, skirt_y1, z]];
    wall_at(p[i], i * 90) children();
}
module body_wall(i, z) {
    y1 = body_y0 + body_d;
    p = [[-body_w / 2, body_y0, z], [body_w / 2, body_y0, z], [body_w / 2, y1, z], [-body_w / 2, y1, z]];
    wall_at(p[i], i * 90) children();
}
module skirt_brackets() {
    for (x = [-br_front_x, br_front_x]) {
        translate([x, 0, fz]) rotate([0, 0, 180]) skirt_bracket();
        translate([x, base_d, fz]) skirt_bracket();
    }
    for (y = [br_side_y, base_d - br_side_y]) {
        translate([base_w / 2, y, fz]) rotate([0, 0, -90]) skirt_bracket();
        translate([-base_w / 2, y, fz]) rotate([0, 0, 90]) skirt_bracket();
    }
}
sk_sz = skirt_z0 + 0.25;
sk_sx = post - slap + 0.25;
module skirt_frame() {
    color(CREAM) four_posts(skirt_x, skirt_y0, skirt_y1, skirt_z0 + gap / 2) skirt_post();
    color(RED) for (i = [1, 3]) skirt_wall(i, skirt_z0 + gap / 2) translate([fb0, 0, 0]) fender();
}
module skirt_sheets() {
    color(SKIN) {
        skirt_wall(0, sk_sz) sheet_on("skirt_front", sk_sx, 0);
        skirt_wall(2, sk_sz) sheet_on("skirt_rear", sk_sx, 0);
        for (i = [1, 3]) skirt_wall(i, sk_sz) {
            sheet_on("skirt_side", sk_sx, 0);
            translate([skirt_d - sk_sx, sk_sh_h, 0]) rotate([0, 0, 180]) sheet_on("skirt_side", 0, 0);
        }
    }
}
module tof_mounts() {
    for (x = tof_x) skirt_wall(0, 0) translate([skirt_x + x, tof_z, 0]) {
        color("#e5e7eb") translate([0, 0, rb + 0.1]) tof_holder();
        color(AMBER) translate([0, 0, rb - sheet_t - 0.1]) mirror([0, 0, 1]) tof_ring();
    }
}
module lid() {
    translate([0, 0, skirt_top]) color(CREAM) { both() { lid_front_R(); lid_mid_R(); lid_rear_R(); } }
}
bz = body_z0;
module body_posts(is) {
    for (i = is) four_posts(body_w / 2, body_y0, body_y0 + body_d, bz + i * seg + gap / 2) body_post();
}
// rails of one kind all round, with their bottom edge at height z. flip turns them over.
module rail_ring(z, belt, flip = false) {
    h = belt ? belt_h : edge_h;
    for (i = [0 : 3]) body_wall(i, z)
        if (i % 2 == 0) for (o = [bpost, bpost + half_len]) {
            if (flip) translate([o + half_len, h, 0]) rotate([0, 0, 180]) rail(half_len, belt, half_ins, half_ins);
            else translate([o, 0, 0]) rail(half_len, belt, half_ins, half_ins);
        } else {
            if (flip) translate([bpost + side_len, h, 0]) rotate([0, 0, 180]) rail(side_len, belt, side_ins, side_fl);
            else translate([bpost, 0, 0]) rail(side_len, belt, side_ins, side_fl);
        }
}
belt_z = bz + body_h / 2 - belt_h / 2;
module body_sheets(upper) {
    z = upper ? b_up_z : bz + band / 2 + 0.3;
    color(SKIN) {
        if (!hide_front) body_wall(0, z) sheet_on(upper ? "body_chest" : "body_wide", b_x0, 0);
        body_wall(2, z) sheet_on(upper ? "body_estop" : "body_wide", b_x0, 0);
        for (i = [1, 3]) body_wall(i, z) sheet_on("body_side", b_x0, 0);
    }
}
module arms(z) {
    for (s = [-1, 1]) translate([s * (mast_x + bar / 2), mast_mid_y, z]) rotate([0, 0, s * -90]) mast_arm();
}
module chest_parts() {
    body_wall(0, b_up_z) translate([b_x0, 0, rb - sheet_t]) mirror([0, 0, 1]) {
        color(CREAM) translate([spk_c[0], spk_c[1], 0]) speaker_ring();
        color(CREAM) for (p = dial_p) translate([p[0], p[1], 0]) dial();
        color(RED) translate([plate_c[0], plate_c[1], 0]) nameplate();
        if (part == "assembly") color(CREAM) translate([plate_c[0], plate_c[1], 0.2]) plate_text();
    }
}
module head_clips() {
    for (s = [-1, 1]) {
        translate([s * mast_x, f_y, head_floor_z - head_plate_t]) rotate([0, 0, 180]) mast_clip();
        translate([s * mast_x, f_y + bar, head_floor_z - head_plate_t]) mast_clip();
    }
}
module head_floor() { translate([0, 0, head_floor_z]) both() { head_floor_front_R(); head_floor_rear_R(); } }
module head_posts() { four_posts(hx, head_y0, hy1, head_floor_z + 0.15) head_post(); }
face_z = head_floor_z - groove_d + 0.3;
face_y = head_y0 + post / 2 - face_t / 2;
module face() {
    x0 = -face_total / 2;
    color(CREAM) wall_at([x0, face_y, face_z], 0) face_left();
    color(CREAM) wall_at([x0 + face_side_w, face_y, face_z], 0) translate([0.15, 0, 0]) face_centre();
    color(CREAM) wall_at([x0 + face_side_w + face_mid_w, face_y, face_z], 0) translate([0.15, 0, 0]) face_right();
}
module face_skins() {
    x0 = -face_total / 2;
    color(SKIN) for (x = [x0, x0 + face_side_w + face_mid_w + 0.15]) wall_at([x + 0.1, face_y, face_z + 0.1], 0) linear_extrude(sheet_t) sheet2d(sh_face());
}
module jetson_plate_placed() {
    translate([-jp_w / 2, f_y + bar + head_plate_t, head_floor_z + head_post_len / 2 - jp_h / 2]) rotate([90, 0, 0]) jetson_plate();
}
module head_top() { translate([0, 0, head_top_z]) both() head_top_R(); }
module antennas() { for (s = [-1, 1]) translate([s * ant_p[0], ant_p[1], head_top_z + head_plate_t]) antenna(); }
module lidar_stand_placed() { translate([0, lidar_y, ft + deck_t]) lidar_stand(); }

module assembly() {
    S(1, ALU) frame_base();
    S(2, ALU) frame_masts();
    S(3, ALU) frame_top();
    S(4, "#1f2937") deck();
    S(5, "#9ca3af") casters();
    S(6, "#6b7280") drive();
    S(6, "#18191b") wheels();
    G(7) electrics();
    S(8, "#e5e7eb") skirt_brackets();
    S(9, "#e5e7eb") lidar_stand_placed();
    S(9, "#111827") lidar();
    G(10) skirt_frame();
    G(10) skirt_sheets();
    G(10) tof_mounts();
    S(10, "#111827") tof_sensors();
    S(10, "#9ca3af") power_switch();
    G(11) lid();
    S(12, CREAM) rail_ring(bz, false);
    S(12, RED) body_posts([0, 1]);
    G(12) body_sheets(false);
    S(13, TEAL) rail_ring(belt_z, true);
    S(13, "#e5e7eb") arms(belt_z);
    S(14, RED) body_posts([2, 3]);
    G(14) body_sheets(true);
    S(14, CREAM) rail_ring(bz + body_h - edge_h, false, true);
    S(14, "#e5e7eb") arms(bz + body_h - fl_t);
    G(14) chest_parts();
    S(14, "#23262b") speaker();
    if (step >= 14) estop();
    S(15, "#e5e7eb") head_clips();
    S(15, RED) head_floor();
    S(16, "#e5e7eb") jetson_plate_placed();
    G(16) jetson();
    S(17, CREAM) head_posts();
    G(17) face();
    G(17) face_skins();
    if (step >= 17) screen();
    S(18, "#ffb000") led_strip();
    SA(18, "#dff4ff", 0.3) windows();
    S(19, RED) head_top();
    S(19, CREAM) antennas();
}

// =====================================================================================
// One part on the print bed, one sheet outline, or one group for the checks
// =====================================================================================
if (part == "assembly") assembly();
else if (part == "sheets_info") {
    for (i = [0 : len(sheet_names) - 1]) echo(str("SHEET|", sheet_names[i], "|", sheet_qty[i], "|", sheet(sheet_names[i])));
    echo(str("INFO|", [body_h, seg, arm_len, half_len, side_len, b_sh_h, sk_sh_h, belt_z, face_h, win_side_w, face_total]));
}
else if (len(part) > 4 && part[0] == "d" && part[1] == "x" && part[2] == "f" && part[3] == "_")
    sheet2d(sheet(chr([for (i = [4 : len(part) - 1]) ord(part[i])])));
else if (part == "test_corner") test_corner();
else if (part == "skirt_post") skirt_post();
else if (part == "fender") rotate([90, 0, 0]) fender();
else if (part == "skirt_bracket") rotate([90, 0, 0]) skirt_bracket();
else if (part == "tof_holder") tof_holder();
else if (part == "tof_ring") tof_ring();
else if (part == "lid_front_R") rotate([180, 0, 0]) lid_front_R();
else if (part == "lid_front_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_front_R();
else if (part == "lid_mid_R") rotate([180, 0, 0]) lid_mid_R();
else if (part == "lid_mid_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_mid_R();
else if (part == "lid_rear_R") rotate([180, 0, 0]) lid_rear_R();
else if (part == "lid_rear_L") rotate([180, 0, 0]) mirror([1, 0, 0]) lid_rear_R();
else if (part == "lidar_stand") rotate([180, 0, 0]) lidar_stand();
else if (part == "body_post") body_post();
else if (part == "rail_edge_half") rotate([90, 0, 0]) rail_edge_half();
else if (part == "rail_edge_side") rotate([90, 0, 0]) rail_edge_side();
else if (part == "rail_belt_half") rotate([90, 0, 0]) rail_belt_half();
else if (part == "rail_belt_side") rotate([90, 0, 0]) rail_belt_side();
else if (part == "mast_clip") rotate([0, 90, 0]) mast_clip();
else if (part == "mast_arm") rotate([0, 90, 0]) mast_arm();
else if (part == "speaker_ring") rotate([180, 0, 0]) speaker_ring();
else if (part == "dial") dial();
else if (part == "nameplate") nameplate();
else if (part == "head_floor_front_R") head_floor_front_R();
else if (part == "head_floor_front_L") mirror([1, 0, 0]) head_floor_front_R();
else if (part == "head_floor_rear_R") head_floor_rear_R();
else if (part == "head_floor_rear_L") mirror([1, 0, 0]) head_floor_rear_R();
else if (part == "head_top_R") rotate([180, 0, 0]) head_top_R();
else if (part == "head_top_L") rotate([180, 0, 0]) mirror([1, 0, 0]) head_top_R();
else if (part == "head_post") rotate([-90, 0, 0]) head_post();
else if (part == "face_left") rotate([180, 0, 0]) face_left();
else if (part == "face_centre") face_centre();
else if (part == "face_right") rotate([180, 0, 0]) face_right();
else if (part == "screen_clamp") screen_clamp();
else if (part == "jetson_plate") jetson_plate();
else if (part == "antenna") antenna();
// Groups in their assembled position, for the interference check in hardware/README.md.
else if (part == "g_frame") { frame_base(); frame_masts(); frame_top(); deck(); }
else if (part == "g_drive") { casters(); drive(); wheels(); }
else if (part == "g_brackets") skirt_brackets();
else if (part == "g_skirtframe") skirt_frame();
else if (part == "g_skirtsheets") skirt_sheets();
else if (part == "g_tof") tof_mounts();
else if (part == "g_lid") lid();
else if (part == "g_stand") { lidar_stand_placed(); lidar(); }
else if (part == "g_posts") body_posts([0 : 3]);
else if (part == "g_rails") { rail_ring(bz, false); rail_ring(belt_z, true); rail_ring(bz + body_h - edge_h, false, true); }
else if (part == "g_bodysheets") { body_sheets(false); body_sheets(true); }
else if (part == "g_arms") { arms(belt_z); arms(bz + body_h - fl_t); head_clips(); }
else if (part == "g_chest") chest_parts();
else if (part == "g_speaker") { speaker(); estop(); }
else if (part == "g_floor") head_floor();
else if (part == "g_headposts") head_posts();
else if (part == "g_face") { face(); face_skins(); }
else if (part == "g_windows") windows();
else if (part == "g_top") { head_top(); antennas(); }
else if (part == "g_jetson") { jetson_plate_placed(); jetson(); }
else if (part == "g_electrics") electrics();
else assert(false, str("unknown part: ", part));
