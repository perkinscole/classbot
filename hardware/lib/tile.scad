// Classbot printed-shell building blocks: the tile and the corner post.
//
// A tile is a thin face with a bolting rim around the inside. Tiles bolt edge to edge with
// M3 screws, and a round tab on one tile presses into a socket on the next. Corner posts
// join two walls; tiles screw into M3 heat-set inserts pressed into the posts.
// Print tiles with the outside face down on the bed: no supports. All sizes in millimeters.
// This file only defines shapes. robot.scad uses them.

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

