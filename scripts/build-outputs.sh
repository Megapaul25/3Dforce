#!/usr/bin/env bash
# Generate the KiCad outputs for this project.
#   fab/     JLCPCB fabrication files: gerber+drill zip, BOM, CPL (pick & place)
#   export/  3D renders (PNG), 3D model (STEP), schematic PDF, layout PDF
#
# Usage: scripts/build-outputs.sh            (uses kicad-cli from PATH)
#        KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad" scripts/build-outputs.sh
set -euo pipefail

cd "$(dirname "$0")/.."
NAME=3dforcesensor
SCH=$NAME.kicad_sch
PCB=$NAME.kicad_pcb
KICAD_CLI=${KICAD_CLI:-kicad-cli}
kc() { $KICAD_CLI "$@"; }

# 3D rendering needs an OpenGL context; use a virtual display when there is none.
render() {
  if [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null; then
    xvfb-run -a -s "-screen 0 1920x1080x24" $KICAD_CLI pcb render "$@"
  else
    kc pcb render "$@"
  fi
}

rm -rf fab export
mkdir -p fab export
TMP=$PWD/.build-tmp; rm -rf "$TMP"; mkdir -p "$TMP"
trap 'rm -rf "$TMP"' EXIT

# ------------------------------------------------------------------ fab/ (JLCPCB)
# Copper layers: F/B plus any inner layers defined in the board.
INNER=$(grep -oE '"In[0-9]+\.Cu"' "$PCB" | tr -d '"' | sort -uV | paste -sd, - || true)
LAYERS="F.Cu,B.Cu${INNER:+,$INNER},F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"

mkdir -p "$TMP/gerber"
kc pcb export gerbers -o "$TMP/gerber/" -l "$LAYERS" \
   --subtract-soldermask --no-x2 --check-zones "$PCB"
kc pcb export drill -o "$TMP/gerber/" --format excellon --excellon-units mm \
   --excellon-zeros-format decimal --excellon-oval-format alternate \
   --drill-origin absolute --generate-map --map-format gerberx2 "$PCB"
rm -f "$TMP"/gerber/*.gbrjob
(cd "$TMP/gerber" && zip -q -j "$OLDPWD/fab/$NAME-gerbers.zip" ./*)

# BOM in JLCPCB format (add an "LCSC" field to symbols to fill the part # column)
kc sch export bom -o "fab/$NAME-bom.csv" \
   --fields 'Value,Reference,Footprint,LCSC' \
   --labels 'Comment,Designator,Footprint,JLCPCB Part #' \
   --group-by 'Value,Footprint,LCSC' --ref-range-delimiter '' --exclude-dnp "$SCH"

# CPL (pick & place) in JLCPCB format
kc pcb export pos -o "$TMP/pos.csv" --format csv --units mm --side both \
   --exclude-dnp "$PCB"
# Keep only parts that are in the BOM (drops solder jumpers, logos, test points...)
python3 - "fab/$NAME-bom.csv" "$TMP/pos.csv" "fab/$NAME-cpl.csv" <<'PY'
import csv, sys
bom, pos, out = sys.argv[1:]
refs = {r.strip() for row in list(csv.reader(open(bom)))[1:] for r in row[1].split(",")}
rows = list(csv.reader(open(pos)))[1:]
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
    w.writerows(r for r in rows if r[0] in refs)
PY

# ------------------------------------------------------------------ fab/ panel (JLCPCB)
# 82.3 x 90 mm SMT panel (12 single + 12 quad boards, rails, fiducials, mouse
# bites) built by scripts/panelize.py and committed in panel/.
# Designators are R1_1, R1_2, ... so they are unique in the BOM and CPL.
PANEL=panel/$NAME-panel.kicad_pcb
if [ -f "$PANEL" ]; then
  mkdir -p "$TMP/panel-gerber"
  kc pcb export gerbers -o "$TMP/panel-gerber/" -l "$LAYERS" \
     --subtract-soldermask --no-x2 --check-zones "$PANEL"
  kc pcb export drill -o "$TMP/panel-gerber/" --format excellon --excellon-units mm \
     --excellon-zeros-format decimal --excellon-oval-format alternate \
     --drill-origin absolute --generate-map --map-format gerberx2 "$PANEL"
  rm -f "$TMP"/panel-gerber/*.gbrjob
  (cd "$TMP/panel-gerber" && zip -q -j "$OLDPWD/fab/$NAME-panel-gerbers.zip" ./*)

  kc pcb export pos -o "$TMP/panel-pos.csv" --format csv --units mm --side both \
     --exclude-dnp "$PANEL"
  # Panel BOM = board BOM with every designator expanded to its panel copies;
  # panel CPL = placed parts that are in the BOM (drops fiducials, holes...)
  python3 - "fab/$NAME-bom.csv" "$TMP/panel-pos.csv" \
            "fab/$NAME-panel-bom.csv" "fab/$NAME-panel-cpl.csv" <<'PY'
import csv, re, sys
bom, pos, out_bom, out_cpl = sys.argv[1:]
natural = lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]
base = lambda ref: ref.rsplit("_", 1)[0]
rows = list(csv.reader(open(pos)))[1:]
bom_rows = list(csv.reader(open(bom)))
refs = {r.strip() for row in bom_rows[1:] for r in row[1].split(",")}
placed = [r for r in rows if base(r[0]) in refs]
with open(out_bom, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(bom_rows[0])
    for row in bom_rows[1:]:
        mine = {r.strip() for r in row[1].split(",")}
        row[1] = ",".join(sorted((r[0] for r in placed if base(r[0]) in mine), key=natural))
        w.writerow(row)
with open(out_cpl, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
    w.writerows(sorted(placed, key=lambda r: natural(r[0])))
PY
fi

# ------------------------------------------------------------------ export/
kc sch export pdf -o "export/$NAME-schematic.pdf" "$SCH"

kc pcb export pdf -o "export/$NAME-layout.pdf" --mode-multipage --ibt \
   -l "F.Cu,B.Cu${INNER:+,$INNER},F.SilkS,B.SilkS,F.Mask,B.Mask,F.Fab,B.Fab,F.CrtYd" \
   --cl Edge.Cuts "$PCB"

kc pcb export step -o "export/$NAME.step" -f --subst-models \
   --include-tracks --include-pads --include-zones --include-silkscreen "$PCB"

render -o "export/$NAME-3d-top.png"    --side top    --quality high -w 1920 -h 1080 "$PCB"
render -o "export/$NAME-3d-bottom.png" --side bottom --quality high -w 1920 -h 1080 "$PCB"
render -o "export/$NAME-3d-iso.png"    --side top    --quality high -w 1920 -h 1080 \
       --rotate '-45,0,45' --perspective --zoom 0.8 "$PCB"
if [ -f "$PANEL" ]; then
  render -o "export/$NAME-panel-top.png" --side top --quality high -w 1600 -h 1600 "$PANEL"
fi

echo "--- fab/";    ls -l fab
echo "--- export/"; ls -l export
