// Classbot body panels, version 0 (first fit test).
//
// Printed tiles that bolt edge to edge into a box around the robot's body, with posts at
// the four corners. Print every part with its outside face down on the bed: no supports.
//
// All sizes are in millimeters. Change the numbers in "Body size" once the aluminum frame
// is built and measured, then export again (see README.md in this folder).

part = "assembly"; // test_pair | test_post | front_left | front_right | side | post | assembly

/* [Body size] */
body_w = 360;      // outside width of the body, post to post
body_d = 240;      // outside depth
rows = 3;          // tiles stacked up each wall
row_h = 196;       // height of one tile. rows * row_h = body height (588)

/* [Tile] */
skin = 2.0;        // thickness of the outside face
flange_h = 12;     // how far the bolting rim stands in from the face
flange_t = 3;      // thickness of the rim
rib_h = 5;         // stiffening ribs on the inside
rib_t = 1.6;
corner_r = 2;      // rounding of the tile's corners
gap = 0.3;         // total space left between two neighbouring tiles

/* [Puzzle tab] */
tab_r = 9;         // radius of the round tab
tab_fit = 0.25;    // extra room in the socket. Raise it if tabs are too tight.

/* [Screws: M3] */
hole_d = 3.4;      // clearance hole in the rims
hole_inset = 25;   // first and last hole, measured from the end of an edge
insert_d = 4.0;    // hole in the posts for an M3 heat-set insert
insert_depth = 6.5;

/* [Corner post] */
post = 18;         // the post is square, this wide
post_r = 6;        // rounding of its outside corner

$fn = 48;
hole_z = skin + flange_h / 2 + 0.5; // height of the screw holes above the outside face

front_w = (body_w - 2 * post) / 2;  // two tiles across the front and the back
side_w = body_d - 2 * post;         // one tile across each side

function hole_positions(len) =
    len < 3 * hole_inset ? [len / 2] : [hole_inset, len / 2, len - hole_inset];

module rounded_rect(w, h, r) {
    translate([r, r]) offset(r) square([w - 2 * r, h - 2 * r]);
}

// One tile. The outside face lies on z = 0. (0, 0) is its bottom left corner seen from
// outside the robot... which is mirrored when you look at the part on the print bed.
// tabs and sockets are [left, right, bottom, top].
module tile(w, h, tabs = [0, 0, 0, 1], sockets = [0, 0, 1, 0]) {
    W = w - gap;
    H = h - gap;
    difference() {
        union() {
            linear_extrude(skin) rounded_rect(W, H, corner_r);
            // bolting rim
            linear_extrude(skin + flange_h) difference() {
                rounded_rect(W, H, corner_r);
                offset(-flange_t) rounded_rect(W, H, corner_r);
            }
            // ribs
            translate([W / 2 - rib_t / 2, 0, 0]) cube([rib_t, H, skin + rib_h]);
            translate([0, H / 2 - rib_t / 2, 0]) cube([W, rib_t, skin + rib_h]);
            // tabs stick out past the edge, in the plane of the face
            if (tabs[0]) translate([0, H / 2, 0]) cylinder(r = tab_r, h = skin);
            if (tabs[1]) translate([W, H / 2, 0]) cylinder(r = tab_r, h = skin);
            if (tabs[2]) translate([W / 2, 0, 0]) cylinder(r = tab_r, h = skin);
            if (tabs[3]) translate([W / 2, H, 0]) cylinder(r = tab_r, h = skin);
        }
        // sockets take the neighbour's tab. Its centre sits one gap outside this edge.
        s = tab_r + tab_fit;
        if (sockets[0]) translate([-gap, H / 2, -1]) cylinder(r = s, h = skin + 1.2);
        if (sockets[1]) translate([W + gap, H / 2, -1]) cylinder(r = s, h = skin + 1.2);
        if (sockets[2]) translate([W / 2, -gap, -1]) cylinder(r = s, h = skin + 1.2);
        if (sockets[3]) translate([W / 2, H + gap, -1]) cylinder(r = s, h = skin + 1.2);
        // screw holes through the rims
        for (y = hole_positions(h)) {
            translate([-1, y - gap / 2, hole_z]) rotate([0, 90, 0]) cylinder(d = hole_d, h = flange_t + 2);
            translate([W - flange_t - 1, y - gap / 2, hole_z]) rotate([0, 90, 0]) cylinder(d = hole_d, h = flange_t + 2);
        }
        for (x = hole_positions(w)) {
            translate([x - gap / 2, -1, hole_z]) rotate([-90, 0, 0]) cylinder(d = hole_d, h = flange_t + 2);
            translate([x - gap / 2, H - flange_t - 1, hole_z]) rotate([-90, 0, 0]) cylinder(d = hole_d, h = flange_t + 2);
        }
    }
}

// Corner post, one tile tall. It stands on z = 0. The two outside faces are x = 0 and
// y = 0. Tiles bolt to the two inside faces, x = post and y = post.
module corner_post(h) {
    H = h - gap;
    difference() {
        linear_extrude(H) hull() {
            translate([post_r, post_r]) circle(post_r);
            translate([post - 1, 0]) square(1);
            translate([0, post - 1]) square(1);
            translate([post - 1, post - 1]) square(1);
        }
        for (z = hole_positions(h)) {
            translate([post - insert_depth, hole_z, z - gap / 2]) rotate([0, 90, 0]) cylinder(d = insert_d, h = insert_depth + 1);
            translate([hole_z, post - insert_depth, z - gap / 2]) rotate([-90, 0, 0]) cylinder(d = insert_d, h = insert_depth + 1);
        }
    }
}

// ---- parts as they go on the print bed ----
module front_left()  { tile(front_w, row_h, tabs = [0, 1, 0, 1], sockets = [0, 0, 1, 0]); }
module front_right() { tile(front_w, row_h, tabs = [0, 0, 0, 1], sockets = [1, 0, 1, 0]); }
module side_tile()   { tile(side_w, row_h); }

// A small pair that uses every feature. Print this first.
module test_pair() {
    tile(60, 60, tabs = [0, 1, 0, 0], sockets = [0, 0, 0, 0]);
    translate([75, 0, 0]) tile(60, 60, tabs = [0, 0, 0, 0], sockets = [1, 0, 0, 0]);
}

// ---- the whole body, to check that it fits together ----
module wall(n, w, colors) {
    for (r = [0 : rows - 1]) for (c = [0 : n - 1])
        color(colors[(r * 2 + c * 3) % len(colors)])
            translate([c * w + gap / 2, 0, r * row_h + gap / 2]) mirror([0, 1, 0]) rotate([90, 0, 0])
                children(c);
}
module assembly() {
    pal = ["#ff5a5f", "#ffb400", "#00a699", "#3d7eff", "#9b5de5", "#f15bb5", "#8ac926", "#ff924c"];
    // front (y = 0, facing -y) and back
    translate([post, 0, 0]) wall(2, front_w, pal) { front_left(); front_right(); }
    translate([body_w - post, body_d, 0]) rotate([0, 0, 180]) wall(2, front_w, [for (i = [3 : 7]) pal[i]]) { front_left(); front_right(); }
    // sides
    translate([body_w, post, 0]) rotate([0, 0, 90]) wall(1, side_w, [for (i = [1 : 6]) pal[i]]) { side_tile(); }
    translate([0, body_d - post, 0]) rotate([0, 0, -90]) wall(1, side_w, [for (i = [4 : 7]) pal[i]]) { side_tile(); }
    // posts
    for (r = [0 : rows - 1]) color("white") translate([0, 0, r * row_h + gap / 2]) {
        corner_post(row_h);
        translate([body_w, 0, 0]) rotate([0, 0, 90]) corner_post(row_h);
        translate([body_w, body_d, 0]) rotate([0, 0, 180]) corner_post(row_h);
        translate([0, body_d, 0]) rotate([0, 0, 270]) corner_post(row_h);
    }
}

if (part == "test_pair") test_pair();
else if (part == "test_post") corner_post(60);
else if (part == "front_left") front_left();
else if (part == "front_right") front_right();
else if (part == "side") side_tile();
else if (part == "post") rotate([-90, 0, 0]) corner_post(row_h); // lying down prints stronger
else assembly();
