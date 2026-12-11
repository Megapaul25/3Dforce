"""
Build the JLCPCB assembly panel for the two boards of 3dforcesensor.kicad_pcb.

    "C:/Program Files/KiCad/10.0/bin/python.exe" scripts/panelize.py
    (Linux: python3 scripts/panelize.py, with KiKit installed: pip install kikit)

Output: panel/3dforcesensor-panel.kicad_pcb  (82.3 x 90 mm)

Layout (columns, left to right):  single | quad | single | quad | quad
    single board ("A", U1):   13.0 x 11.0 mm, 6 per column -> 12
    quad board   ("B", U2-5): 16.1 x 16.1 mm, 4 per column -> 12
    5 mm rails top and bottom with 3 fiducials + 3 tooling holes (JLC SMT),
    2 mm milled gaps, mouse-bite tabs.

Tabs are placed by hand, not by KiKit's automatic placement, because both
boards have pads close to their edges:
  - single board: solder jumpers along the whole left edge (0.65 mm in), so
    that edge never gets a tab; R5/R6 sit at the bottom middle and R1/C1 at the
    top left, so the vertical tabs go near the right-hand corner.
  - quad board: the four QFNs leave only the 2.5 mm gap at the middle of each
    edge free, so every tab on it is centred on an edge.
Each tab is built as two halves meeting in the middle of the gap (or at the
rail), so both boards get their own row of mouse bites.
"""
import os
import sys

import pcbnew
from shapely.geometry import box
from kikit import panelize
from kikit.panelize import Panel, Origin

def mm(v):
    """mm -> KiCad internal units (nm)."""
    return int(round(v * 1e6))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "3dforcesensor.kicad_pcb")
OUT = os.path.join(ROOT, "panel", "3dforcesensor-panel.kicad_pcb")

# Board outlines in the source PCB (Edge.Cuts rectangles), mm
SRC_A = (141.0, 89.0, 154.0, 100.0)      # single sensor, 13.0 x 11.0
SRC_B = (120.7, 123.2, 136.8, 139.3)     # quad sensor,   16.1 x 16.1
AW, AH = SRC_A[2] - SRC_A[0], SRC_A[3] - SRC_A[1]
BW, BH = SRC_B[2] - SRC_B[0], SRC_B[3] - SRC_B[1]

GAP = 2.0          # milled gap between boards / board and rail
RAIL = 5.0         # rail height (top and bottom)
TAB_W = 2.0        # tab width
A_TAB_X = 11.75    # single board: x of the top/bottom tab (local, from left edge)
B_MID = BW / 2     # quad board: tabs centred on each edge

# Panel origin (top-left corner of the top rail) on the KiCad sheet, mm
OX, OY = 20.0, 20.0

# Column layout: (kind, x of left edge, local panel coordinates)
COLS = []
x = 0.0
for kind in "ABABB":
    COLS.append((kind, x))
    x += (AW if kind == "A" else BW) + GAP
PANEL_W = x - GAP                       # 82.3
BOARD_TOP = RAIL + GAP                  # 7.0
BOARD_BOTTOM = BOARD_TOP + 6 * AH + 5 * GAP   # 83.0
PANEL_H = BOARD_BOTTOM + GAP + RAIL     # 90.0

# Single boards: 6 per column, stacked with 2 mm gaps (exactly fills the height)
A_TOPS = [BOARD_TOP + i * (AH + GAP) for i in range(6)]
# Quad boards: 4 per column.  First/last sit 2 mm from the rails; the middle
# ones are placed so that every quad's side tab lands on the right edge of a
# single board, at least 1.9 mm from its corners.
B_CENTERS = [BOARD_TOP + BH / 2, 36.0, 54.1, BOARD_BOTTOM - BH / 2]
B_TOPS = [c - BH / 2 for c in B_CENTERS]
for a, b in zip(B_TOPS, B_TOPS[1:]):
    assert b - (a + BH) >= GAP - 1e-6, "quad boards overlap"

def P(x, y):
    """Local panel mm -> KiCad point."""
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))

def pt(x, y):
    """Local panel mm -> shapely coordinates (KiCad units)."""
    return (mm(OX + x), mm(OY + y))

def src_box(r):
    return pcbnew.BOX2I(pcbnew.VECTOR2I(mm(r[0]), mm(r[1])),
                        pcbnew.VECTOR2I(mm(r[2] - r[0]), mm(r[3] - r[1])))

def bake_visible_refs(board):
    """
    Designators are renamed R1 -> R1_<n> so they are unique in the panel BOM and
    CPL.  Keep the original text on the silkscreen: replace every *visible*
    reference by a plain text with the original name (KiKit's bakeRef would
    also print the references that are hidden on the board).
    """
    for fp in board.GetFootprints():
        ref = fp.Reference()
        if not ref.IsVisible():
            continue
        t = pcbnew.PCB_TEXT(board)
        t.SetText(ref.GetText().rsplit("_", 1)[0])
        t.SetPosition(ref.GetPosition())
        t.SetTextThickness(ref.GetTextThickness())
        t.SetTextSize(ref.GetTextSize())
        t.SetHorizJustify(ref.GetHorizJustify())
        t.SetVertJustify(ref.GetVertJustify())
        t.SetTextAngle(ref.GetDrawRotation())
        t.SetLayer(ref.GetLayer())
        t.SetMirrored(ref.IsMirrored())
        t.SetKeepUpright(ref.IsKeepUpright())
        board.Add(t)
        ref.SetVisible(False)

def main():
    board = pcbnew.LoadBoard(SRC)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    panel = Panel(OUT)
    panel.inheritDesignSettings(board)
    panel.inheritProperties(board)
    panel.inheritTitleBlock(board)
    panel.inheritLayerNames(board)

    # ---------------------------------------------------------------- boards
    placed = []     # (kind, left, top, substrate)
    n = 0
    for col, (kind, left) in enumerate(COLS):
        tops = A_TOPS if kind == "A" else B_TOPS
        w, h = (AW, AH) if kind == "A" else (BW, BH)
        src = SRC_A if kind == "A" else SRC_B
        for row, top in enumerate(tops):
            n += 1
            panel.appendBoard(
                SRC, P(left + w / 2, top + h / 2), origin=Origin.Center,
                sourceArea=src_box(src), tolerance=mm(4), bufferOutline=0,
                netRenamer=lambda i, orig: f"Board_{i}-{orig}",
                # unique designators for the JLC BOM/CPL (see bake_visible_refs)
                refRenamer=lambda i, orig: f"{orig}_{i}",
                inheritDrc=(n == 1))
            placed.append(dict(kind=kind, col=col, row=row, left=left, top=top,
                               w=w, h=h, sub=panel.substrates[-1]))

    bake_visible_refs(panel.board)

    # ------------------------------------------------------------------ tabs
    # A tab half: origin = point in the gap (or on the rail edge), direction
    # points into the board.  KiKit builds the tab from the origin to the board
    # and returns the cut along the board edge.
    tabs, cuts = [], []

    def half_tab(b, origin, direction):
        t, c = b["sub"].tab(pt(*origin), direction, mm(TAB_W), None,
                            mm(10), 0)
        tabs.append(t)
        cuts.append(c)

    rail_top_edge, rail_bottom_edge = RAIL, PANEL_H - RAIL
    for b in placed:
        L, T, W, H = b["left"], b["top"], b["w"], b["h"]
        tops = A_TOPS if b["kind"] == "A" else B_TOPS
        r = b["row"]
        # vertical neighbours: previous/next board in the column, or the rail
        above = rail_top_edge if r == 0 else (tops[r - 1] + H + T) / 2
        below = rail_bottom_edge if r == len(tops) - 1 else (T + H + tops[r + 1]) / 2
        tx = L + (A_TAB_X if b["kind"] == "A" else B_MID)
        half_tab(b, (tx, above), (0, 1))
        half_tab(b, (tx, below), (0, -1))

        if b["kind"] == "A":
            # right edge: meet the quad board of the next column at its middle
            for c in B_CENTERS:
                if T + 1.5 + TAB_W / 2 <= c <= T + H - 1.5 - TAB_W / 2:
                    half_tab(b, (L + W + GAP / 2, c), (-1, 0))
        else:
            cy = T + H / 2
            left_kind = COLS[b["col"] - 1][0] if b["col"] > 0 else None
            right_kind = COLS[b["col"] + 1][0] if b["col"] + 1 < len(COLS) else None
            # left edge: towards a single board's right edge or another quad
            if left_kind is not None:
                half_tab(b, (L - GAP / 2, cy), (1, 0))
            # right edge: only towards another quad (a single board's left edge
            # is full of solder jumpers)
            if right_kind == "B":
                half_tab(b, (L + W + GAP / 2, cy), (-1, 0))

    for t in tabs:
        panel.appendSubstrate(t)

    # ----------------------------------------------------------------- rails
    panel.appendSubstrate(box(*pt(0, 0), *pt(PANEL_W, RAIL)))
    panel.appendSubstrate(box(*pt(0, PANEL_H - RAIL), *pt(PANEL_W, PANEL_H)))

    # JLC SMT: 3 tooling holes (1.152 mm) and 3 fiducials on the rails
    panel.addCornerTooling(3, mm(3), mm(2.5), mm(1.152))
    panel.addCornerFiducials(3, mm(8), mm(2.5), mm(1), mm(2))
    # Spot for JLC's order number, so it is not printed on a board
    panel.addText("JLCJLCJLCJLC", P(PANEL_W / 2, PANEL_H - RAIL / 2),
                  width=mm(1), height=mm(1), thickness=mm(0.15))

    # No addMillFillets(): KiKit's fillet pass moves straight edges by ~1 um,
    # which trips the 0.5 mm copper-edge DRC; JLC's router rounds inner
    # corners anyway.
    panel.makeMouseBites(cuts, diameter=mm(0.5), spacing=mm(0.8),
                         offset=mm(0.2), prolongation=mm(0.3))

    panel.setAuxiliaryOrigin(P(0, PANEL_H))     # bottom-left, for CPL export
    panel.setGridOrigin(P(0, PANEL_H))
    panel.save(reconstructArcs=True, refillAllZones=True)
    # Let KiCad find the project footprint library from panel/
    with open(os.path.join(os.path.dirname(OUT), "fp-lib-table"), "w") as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "3dforcesensor")(type "KiCad")'
                '(uri "${KIPRJMOD}/../lib/3dforcesensor.pretty")(options "")'
                '(descr "3dforcesensor project library"))\n)\n')

    na = sum(b["kind"] == "A" for b in placed)
    print(f"Panel {PANEL_W:.1f} x {PANEL_H:.1f} mm: {na} single + "
          f"{len(placed) - na} quad boards, {len(cuts)} tab cuts -> {OUT}")

if __name__ == "__main__":
    sys.exit(main())
