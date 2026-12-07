# FreeCAD workbench: design decisions and findings

> General architecture, layering rules and the workflow live in
> [ARCHITECTURE.md](ARCHITECTURE.md), [CONTRIBUTING.md](../CONTRIBUTING.md) and
> [CLAUDE.md](../CLAUDE.md); they are the source of truth. This doc keeps the
> FreeCAD-specific decisions and test findings. Open work is tracked as GitHub
> issues, not here.

Goal: ship omniturn-cam as a FreeCAD add-on as well as the standalone app, from the same repo and the same core code. That's the quickest way to get it in front of people, since FreeCAD's only lathe CAM (dubstar-04 Turning Addon) is a proof of concept stuck on 0.21.

**Status (2026-11-13):** merged to `main` in PR #1. CI runs the full suite inside conda-forge FreeCAD on every PR (the `FreeCAD workbench` job).

## Layout
- `src/omniturn_cam/kernels/`: the only kernel-specific code, three calls each: `read_solids(path)`, `faces(solid)`, `section(solid, origin, normal)`. `ocp.py` = cadquery-ocp (standalone app); `freecad.py` = FreeCAD Part. `kernels.get()` picks OCP, then FreeCAD, so the CLI also runs under FreeCAD's Python.
- `stepimport.finish_loop()` is shared by STEP and mesh import; both pass `axis`/`radial` so results know where the cut lies (the workbench draws the profile from that).
- Mesh objects (#12): `meshimport.import_mesh_body()` is the one entry for a mesh already in memory, used by the STL/3MF file import and by the workbench. The workbench reads `Mesh.Topology` (points already moved by the object's Placement, in its container's frame, like `Part.getShape`) and splits it with `meshimport.mesh_components()`; `SolidIndex` then picks a piece, largest first. Every mesh goes through `meshimport._weld`'s canonical order (points sorted, each triangle starting at its lowest point) before it's cut, because FreeCAD renumbers points and turns triangle corners on import and the fit depended on that order (#46). `mesh_components` also checks the data (finite (x, y, z) points, triangles naming points that exist) and raises `StepImportError` otherwise.
- `freecad_workbench/`: FreeCAD front end only (Init/InitGui, `omniturn_freecad`: feature, view provider, task panel, commands, export, icons). Adds `../src` to sys.path so workbench and core always come from the same checkout. Uses FreeCAD's `PySide` shim, never PySide6 (enforced by `tests/test_layering.py`).
- `package.xml` at the repo root, so the repo is the add-on (classic "DirMod" layout; FreeCAD ≥ 1.0 because the core needs Python 3.11 `tomllib`). Python dependency: `tomli_w`, installed by the Addon Manager.

## Decisions
- **Own workbench, not inside FreeCAD's CAM (Path) workbench.** CAM's Job/ToolController/toolbit model is mill-centred and its API changes between releases; box tools and die heads don't fit it. A bridge can come later if CAM gets real lathe support.
- **Keep the FreeCAD layer thin**, so FreeCAD API changes (e.g. Qt5→Qt6, `Circle.Center` deprecated in 26.3) only touch a few files.
- **The profile is a parametric FeaturePython object** ("Turned profile"): links to the source solid, recomputes when the model changes, saves with the .FCStd. Properties: Source, SolidIndex, Units, Flip, StockDiameter, RunOutToStock; read-only results OD/ID/Warnings/MaxDiameter/PartLength.
- **The profile goes in the same container as the part** (App::Part), so it's drawn on the part and moves with it. A feature inside a PartDesign Body means the whole Body.
- **The task panel edits the object live**, with the document's undo transaction as Cancel; the 3D view is the preview.
- **Mesh objects use the core's mesh import, not a solid made from the mesh.** Part > Convert to solid gives thousands of flat faces with no cylinders, which the STEP path would refuse as not turned; the mesh path is built for triangles (axis from normals, arcs refitted), and using it keeps FreeCAD and the standalone app giving the same answer.
- **Clicking a mesh picks the nearest piece by `PickedPoints`.** FreeCAD's mesh view gives no sub-element name for a click (no "Face<n>"), so the click point is taken back through the containers' placements and matched to the nearest piece's vertices. Not yet tried in the real GUI.
- **Hand-off is the job TOML file**: a new file starts a job (8-char name, bar size, profiles); an existing job keeps its tools/ops and only gets new profiles (`job.merge_profiles`, shared with the CLI `--into`).

## Found while testing on "Push to Draw-14.STEP" (12 solids)

(The STEP file itself isn't in the repo; ask Jeff for it.)

- 3 solids are coil springs (82–92 % free-form surface). The OCP section **hung** on one of them. The core now refuses any solid that is more than 50 % free-form, with a clear message, before trying to cut it.
- A fully turned part gets 1 cut instead of 12 (the 12-angle search only runs when flats or cross holes are found). The whole assembly imports in ~10 s.
- Both kernels give identical profiles on all 12 solids.
- PTD Nozzle: the ID opens out behind the .1875 orifice at the default Z0 end, so it would be bored from the other end. The undercut warning catches Z turning back toward the face, but not a bore that gets bigger behind a smaller hole. Since issue #4 import warns about that too and suggests Flip; `tests/data/nozzle.step` is a fixture shaped like it.

## Tests
- STEP fixtures in `tests/data/` (rebuild: `python tests/stepparts.py`); `test_stepimport.py` runs once per available kernel.
- `test_freecad_workbench.py`: the object against the standalone import, placements, App::Part containers, PartDesign Body, stock run-out and units, bad solid index, new/existing job export, save + reopen. Mesh objects: same profile as the standalone STL import of the same triangles, and an STL brought in with `Mesh.insert` (File > Import) gives exactly the standalone profile (#46), within mesh tolerance of the exact STEP profile, drawn on the mesh inside a moved App::Part, pieces of a two-part mesh, a block that isn't turned (warning), an empty mesh (warning), export to a job.
- Found while writing them: a square block meshed in FreeCAD still gets a profile, with a "45% isn't turned" warning. The mesh import warns rather than refuses; whether it should refuse is a separate question for the core.
- Real-GUI check (FreeCAD 26.3 under Xvfb): workbench activates, Extract Profile → task panel → Flip → OK → Save to job all work. Screenshot in `docs/screenshots/freecad-workbench.png`.

## Open work (GitHub issues)
- #6 Try the workbench on the shop laptop's FreeCAD (needs machine check)
- #7 Submit to the FreeCAD-addons index
- #8 Programming screens inside FreeCAD
- `package.xml` maintainer email is a GitHub noreply placeholder; change if wanted.
