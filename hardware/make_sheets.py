"""Write the aluminum sheet cut files from robot.scad.

Run from this folder, after any change to robot.scad:

    python3 make_sheets.py

It asks OpenSCAD for every sheet's size and holes and writes, per sheet:
  dxf/<name>.dxf      outline and holes, in millimeters, for a laser-cutting service
  sheets/<name>.svg   a drawing with the sizes on it
and sheets/cut-list.md, a table of every hole for making the sheets by hand.

Needs only OpenSCAD and the Python standard library.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
CORNER_R = 2.0

TITLES = {
    "skirt_front": "Skirt, front (four sensor windows)",
    "skirt_rear": "Skirt, rear (power switch hole)",
    "skirt_side": "Skirt, sides",
    "body_wide": "Body, lower front and lower back",
    "body_chest": "Body, upper front (chest)",
    "body_estop": "Body, upper back (stop button hole)",
    "body_side": "Body, sides, lower and upper",
    "face": "Face, left and right",
}


def read_sheets() -> list[dict]:
    """Ask OpenSCAD for the sheet list."""
    with tempfile.TemporaryDirectory() as tmp:
        echo = Path(tmp) / "sheets.echo"
        cmd = ["openscad", str(HERE / "robot.scad"), "-D", 'part="sheets_info"', "-o", str(echo)]
        out = subprocess.run(cmd, capture_output=True, text=True, check=False)
        text = echo.read_text() if echo.exists() else out.stderr
    sheets = []
    for name, qty, data in re.findall(r'ECHO: "SHEET\|(\w+)\|(\d+)\|(.*)"', text):
        w, h, holes = json.loads(data)
        holes = [[round(x, 1), round(y, 1), round(d, 1)] for x, y, d in holes]
        holes.sort(key=lambda p: (p[1], p[0]))
        sheets.append(
            {"name": name, "qty": int(qty), "w": round(w, 1), "h": round(h, 1), "holes": holes}
        )
    if not sheets:
        sys.exit("OpenSCAD returned no sheets:\n" + text)
    return sheets


def dxf(sheet: dict) -> str:
    """A small DXF: straight edges, rounded corners and true circles for the holes."""
    w, h, r = sheet["w"], sheet["h"], CORNER_R
    ent: list[str] = []

    def add(kind: str, **codes: float) -> None:
        ent.append(f"0\n{kind}\n8\n0")
        ent.extend(f"{code.lstrip('c')}\n{value:.3f}" for code, value in codes.items())

    for x1, y1, x2, y2 in [(r, 0, w - r, 0), (w, r, w, h - r), (w - r, h, r, h), (0, h - r, 0, r)]:
        add("LINE", c10=x1, c20=y1, c11=x2, c21=y2)
    for cx, cy, a0 in [(r, r, 180), (w - r, r, 270), (w - r, h - r, 0), (r, h - r, 90)]:
        add("ARC", c10=cx, c20=cy, c40=r, c50=a0, c51=a0 + 90)
    for x, y, d in sheet["holes"]:
        add("CIRCLE", c10=x, c20=y, c40=d / 2)
    head = "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
    return head + "\n".join(ent) + "\n0\nENDSEC\n0\nEOF\n"


def svg(sheet: dict) -> str:
    """A drawing of one sheet, seen from outside the robot."""
    w, h = sheet["w"], sheet["h"]
    m = 46
    s = min(560 / w, 420 / h)
    width, height = w * s + 2 * m, h * s + 2 * m
    p = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        'font-family="Helvetica,Arial,sans-serif" font-size="13">',
        f'<rect x="{m}" y="{m}" width="{w * s:.1f}" height="{h * s:.1f}" rx="{CORNER_R * s:.1f}" '
        'fill="#d5dade" stroke="#111827" stroke-width="1.5"/>',
    ]
    for x, y, d in sheet["holes"]:
        cx, cy = m + x * s, m + (h - y) * s
        big = d > 4
        fill = "#ffffff" if big else "#1d4ed8"
        p.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(d / 2 * s, 2.2):.1f}" '
            f'fill="{fill}" stroke="#111827" stroke-width="{1 if big else 0}"/>'
        )
        if big:
            p.append(
                f'<text x="{cx:.1f}" y="{cy - d / 2 * s - 5:.1f}" text-anchor="middle" '
                f'font-size="11">{d:g} mm</text>'
            )
    p.append(
        f'<text x="{m + w * s / 2:.1f}" y="{m - 14}" text-anchor="middle" '
        f'font-weight="700">{w:g} mm</text>'
    )
    p.append(
        f'<text x="{m - 14}" y="{m + h * s / 2:.1f}" text-anchor="middle" font-weight="700" '
        f'transform="rotate(-90 {m - 14} {m + h * s / 2:.1f})">{h:g} mm</text>'
    )
    p.append(
        f'<text x="{m}" y="{height - 12:.0f}" font-size="11" fill="#374151">'
        "Seen from outside the robot. Blue dots: 3.4 mm screw holes. "
        "Measure from the bottom left corner.</text>"
    )
    p.append("</svg>")
    return "\n".join(p)


def cut_list(sheets: list[dict]) -> str:
    lines = [
        "# Aluminum sheet cut list",
        "",
        "Written by `make_sheets.py` from `robot.scad`. Do not edit by hand.",
        "",
        "1 mm (0.040 inch) aluminum. Corners rounded to 2 mm. Hole positions are in millimeters",
        "from the sheet's bottom left corner, seen from outside the robot: across, then up.",
        "",
        "| Sheet | How many | Width | Height | Holes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for s in sheets:
        lines.append(f"| {s['name']} | {s['qty']} | {s['w']:g} | {s['h']:g} | {len(s['holes'])} |")
    for s in sheets:
        lines += ["", f"## {s['name']}: {TITLES[s['name']]}", ""]
        lines += [f"{s['qty']} needed, {s['w']:g} x {s['h']:g} mm.", ""]
        lines += ["| Across | Up | Hole |", "| --- | --- | --- |"]
        lines += [f"| {x:g} | {y:g} | {d:g} |" for x, y, d in s["holes"]]
    return "\n".join(lines) + "\n"


def main() -> None:
    sheets = read_sheets()
    (HERE / "dxf").mkdir(exist_ok=True)
    (HERE / "sheets").mkdir(exist_ok=True)
    for s in sheets:
        (HERE / "dxf" / f"{s['name']}.dxf").write_text(dxf(s))
        (HERE / "sheets" / f"{s['name']}.svg").write_text(svg(s))
    (HERE / "sheets" / "cut-list.md").write_text(cut_list(sheets))
    (HERE / "sheets" / "sheets.json").write_text(json.dumps(sheets, indent=1) + "\n")
    area = sum(s["w"] * s["h"] * s["qty"] for s in sheets) / 1e6
    screws = sum(sum(1 for x in s["holes"] if x[2] < 4) * s["qty"] for s in sheets)
    count = sum(s["qty"] for s in sheets)
    print(f"{count} sheets, {len(sheets)} designs, {area:.2f} m2, {screws} screw holes")


if __name__ == "__main__":
    main()
