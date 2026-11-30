# 3D force sensor

Small I²C breakout for the Melexis **MLX90900** Tactaxis 3D tactile force sensor, with Qwiic / STEMMA QT connectors. KiCad 10.

![3D render](export/3dforcesensor-3d-iso.png)

## Layout

| Path | Content |
|---|---|
| `3dforcesensor.kicad_*` | KiCad project, schematic, PCB |
| `lib/` | Project library: MLX90900 and Qwiic symbols, footprints, STEP models |
| `fab/` | **Generated.** JLCPCB files: `*-gerbers.zip` (upload as is), `*-bom.csv`, `*-cpl.csv` |
| `export/` | **Generated.** 3D renders (PNG), board STEP, schematic PDF, layout PDF |
| `scripts/build-outputs.sh` | Builds `fab/` and `export/` |

`fab/` and `export/` are rebuilt by the GitHub Action on every push to `main` and committed back.
Every run (PRs too) also uploads them as a workflow artifact.

To build locally:

```sh
scripts/build-outputs.sh
# KiCad from Flatpak:
KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad" scripts/build-outputs.sh
```

## JLCPCB assembly

Add an `LCSC` field (e.g. `C14663`) to each symbol to fill the "JLCPCB Part #" column of the BOM.
Check part rotations in JLCPCB's placement preview; KiCad and JLCPCB rotation origins differ for some footprints.
