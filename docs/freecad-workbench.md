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
- `stepimport.finish_loop()` is shared by STEP and mesh import; STEP passes `axis`/`radial` so results know where the cut lies (the workbench draws the profile from that).
- `freecad_workbench/`: FreeCAD front end only (Init/InitGui, `omniturn_freecad`: feature, view provider, task panel, commands, export, icons). Adds `../src` to sys.path so workbench and core always come from the same checkout. Uses FreeCAD's `PySide` shim, never PySide6 (enforced by `tests/test_layering.py`).
- `package.xml` at the repo root, so the repo is the add-on (classic "DirMod" layout; FreeCAD ≥ 1.0 because the core needs Python 3.11 `tomllib`). Python dependency: `tomli_w`, installed by the Addon Manager.

## Decisions
- **Own workbench, not inside FreeCAD's CAM (Path) workbench.** CAM's Job/ToolController/toolbit model is mill-centred and its API changes between releases; box tools and die heads don't fit it. A bridge can come later if CAM gets real lathe support.
- **Keep the FreeCAD layer thin**, so FreeCAD API changes (e.g. Qt5→Qt6, `Circle.Center` deprecated in 26.3) only touch a few files.
- **The profile is a parametric FeaturePython object** ("Turned profile"): links to the source solid, recomputes when the model changes, saves with the .FCStd. Properties: Source, SolidIndex, Units, Flip, StockDiameter, RunOutToStock; read-only results OD/ID/Warnings/MaxDiameter/PartLength.
- **The profile goes in the same container as the part** (App::Part), so it's drawn on the part and moves with it. A feature inside a PartDesign Body means the whole Body.
- **The task panel edits the object live**, with the document's undo transaction as Cancel; the 3D view is the preview.
- **Hand-off is the job TOML file**: a new file starts a job (8-char name, bar size, profiles); an existing job keeps its tools/ops and only gets new profiles (`job.merge_profiles`, shared with the CLI `--into`).
- **Mesh objects (STL/3MF) go through the core's mesh import** (issue #12): `feature._mesh_body` hands `Mesh.Topology` to `meshimport.mesh_from_triangles` and `import_mesh_body`, the same code the standalone app runs on a file. `Topology` already includes the mesh object's own Placement, like `Part.getShape` does for a solid, so the profile is drawn the same way for both. One Mesh object is one body (SolidIndex 0), like one STL file in the standalone app; splitting a mesh into its separate pieces was left out because a stray sliver would show up as a "part".

## Found while adding mesh support (issue #12)

- FreeCAD keeps the points and triangle order of an STL but renumbers points and turns each triangle's corners round. The mesh section walks the outline from the lowest-numbered edge and the greedy line/arc fit depends on where it starts, so the same STL gave a profile about .00005" different on the test bushing (up to ~.003" at the bead end of the moved manual part). Fixed in the core: every mesh is put in one canonical order (`meshimport._weld`), and an STL now gives an identical profile in both front ends.
- FreeCAD stores mesh points as 32-bit floats. A 3MF (text coordinates) therefore differs by ~.000003 mm between FreeCAD and the standalone reader, and the fit can move a segment end by up to its tolerance in response; the tests allow twice `FIT_TOL` there.
- A mesh of something that isn't turned (a box) gives a profile plus the "isn't turned" warning rather than a refusal, and numpy prints a divide-by-zero warning during the cut. That is the core mesh import's existing behaviour, the same in the standalone app; not changed here.
- Mesh recompute takes about 0.4 s for a 70,000-facet mesh, fast enough for the task panel's live preview.

## Found while testing on "Push to Draw-14.STEP" (12 solids)

(The STEP file itself isn't in the repo; ask Jeff for it.)

- 3 solids are coil springs (82–92 % free-form surface). The OCP section **hung** on one of them. The core now refuses any solid that is more than 50 % free-form, with a clear message, before trying to cut it.
- A fully turned part gets 1 cut instead of 12 (the 12-angle search only runs when flats or cross holes are found). The whole assembly imports in ~10 s.
- Both kernels give identical profiles on all 12 solids.
- PTD Nozzle: the ID opens out behind the .1875 orifice at the default Z0 end, so it would be bored from the other end. The undercut warning catches Z turning back toward the face, but not a bore that gets bigger behind a smaller hole (issue #4).

## Tests
- STEP fixtures in `tests/data/` (rebuild: `python tests/stepparts.py`); `test_stepimport.py` runs once per available kernel.
- `test_freecad_workbench.py`: the object against the standalone import, placements, App::Part containers, PartDesign Body, stock run-out and units, bad solid index, new/existing job export, save + reopen. Meshes (tessellated from the STEP fixtures with `MeshPart`): an imported STL identical to the standalone import, a 3MF with an item transform, the profile against the exact STEP outline, drawn on a moved mesh in a moved App::Part, bad index, which objects Extract accepts, job export and save + reopen.
- `test_meshimport.py` (standalone suite): a renumbered mesh gives the identical profile; `axis`/`radial` put the profile back on the part; bad triangle data is refused.
- Real-GUI check (FreeCAD 26.3 under Xvfb): workbench activates, Extract Profile → task panel → Flip → OK → Save to job all work. Screenshot in `docs/screenshots/freecad-workbench.png`.

## Open work (GitHub issues)
- #6 Try the workbench on the shop laptop's FreeCAD (needs machine check)
- #7 Submit to the FreeCAD-addons index
- #8 Programming screens inside FreeCAD
- `package.xml` maintainer email is a GitHub noreply placeholder; change if wanted.
