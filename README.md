# omniturn-cam

Conversational 2D lathe CAM for **OmniTurn** gang-tool CNC lathes (G4 control).
Developed on a Hardinge HLV-H retrofitted with the OmniTurn G4 control and CNC
package. Machine limits (max rpm, collet capacity, safe Z) are set in a
`machine.toml` profile, so other OmniTurn machines and retrofits can use it too.
Describe the part and the operations, fill-in-the-blank style, and get a program
the OmniTurn will load from a USB stick. The goal is to take a STEP model of a
turned part, pull its profile out automatically, and generate the program.

> ⚠️ **Prove out every program.** This software writes code that moves a
> machine. Run new programs on the F4 Verify screen, then single-block with the
> feed override turned down. It comes with NO WARRANTY (see LICENSE).

## How it works

The OmniTurn control already does most of the CAM work. It has contour roughing
cycles (G75 / G78) that take a finish contour as a subroutine and work out the
roughing passes themselves, plus tool nose radius comp and automatic
chamfers and radii. So omniturn-cam focuses on:

1. **Profile** – the half-section of the part as lines and arcs in X (diameter) / Z.
   Typed in now; extracted from STEP in phase 3.
2. **Job** – stock, which tool is at which T number, and an ordered list of
   operations (face, rough, finish, drill, axial pass, radial pass, cutoff).
3. **Post** – writes the program following the manual's formatting rules
   (no N numbers, no commas, two-digit G/M codes, X and Z after every tool call…)
   and checks the output with a built-in linter.

Arcs are entered as they look on the print (face on the right, X+ up). The post
converts them to the OmniTurn's G02/G03, whose X axis points down.

## Status

| Phase | What | State |
|---|---|---|
| 1 | Profile model, OmniTurn post, rules linter, backplot, tool library, TOML jobs | **working** |
| 2 | Fill-in-the-blank GUI (Okuma IGF style), tool library editor | **working** |
| 2b | Drawing STEP/DXF tool models in the backplot | planned |
| 3 | STEP import: find the turning axis, cut the half-section, build OD and ID shapes | **working** |
| 3b | STL / 3MF mesh import (e.g. 3D-print files), fitted back to lines and arcs | **working** |
| 4 | G33 threading (single/multi-start, angle infeed, pull-out, spring passes) | **working** |
| 5 | Collision checks against tool models, travel limits | planned |
| 6 | FreeCAD workbench: profile extraction + save to job **working**; programming screens inside FreeCAD | started |

## Install (Linux)

Step-by-step shop instructions: [SHOP-INSTALL.md](SHOP-INSTALL.md).

```bash
git clone https://github.com/legacybending-maker/omniture-CNC-program-maker
cd omniture-CNC-program-maker
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[all,dev]"          # GUI + STEP import (OpenCascade) + tests
omniturn-cam-gui                      # or: omniturn-cam gui examples/manual_g75.toml
```

## The programming screens

Like Okuma's IGF, you work through numbered steps with function keys along
the bottom:

| Key | Screen | What you fill in |
|---|---|---|
| F1 | Job & Blank | program name (8 chars max, becomes the file name), units, bar diameter, existing bore, a subroutine file to copy in below M30 (e.g. ZipLoader subs) |
| F2 | Part Shape | the contour as a table of lines and arcs, with a live preview. If an edit makes the shape invalid, a red notice says why and F5/F6 make no program until it's fixed (or **Undo changes** puts the last valid shape back) |
| F3 | Tool Plate | which library tool sits at which T number, and its D offset for nose radius comp |
| F4 | Processes | face, box rough (G74), rough (G75/G78), finish, drill/peck, thread (G33), tap / solid die, axial pass (box tool, releasing die head), radial pass, cutoff, call subroutine (M98), raw program lines |
| F5 | Check | backplot of the generated code plus the OmniTurn rules check |
| F6 | Program | the program text, **Save to USB stick** (writes `NAME.cnc` with DOS line endings) |
| F7 | Save job | saves the job as a `.toml` file you can reopen and edit |
| F8 | Tool library | add or edit tools, including screw-machine tooling |

When you add a process it picks a suitable tool from the plate and fills in
values from that tool's parameters. A die head with `pitch = 0.05` gives a
spindle-synced axial pass at .05 IPR.

![Part shape screen](docs/screenshots/2-shape.png)
![Processes screen](docs/screenshots/4-processes.png)
![Check screen](docs/screenshots/5-check.png)

Your tool library lives in `~/.config/omniturn-cam/tools.toml`. A starter
library is copied there the first time the program runs.

## Inch and metric

A job is either inch or metric (**F1 Units**, saved as `units` in the job
file; a job file without it is inch). Every number in the job (bar size,
shape, every process value) is stored and used in the job's units. The
program never converts them.

**Changing F1 Units on a job that already has values:**

| Changes | Stays exactly as typed |
|---|---|
| The unit labels next to every field (in → mm, in/rev → mm/rev, sfm → m/min) | Bar diameter, length and bore |
| Which section of machine.toml applies (`[inch]` or `[metric]`), so the limits, clearances and decimals come from the other section | Every point and radius of the shapes on F2 |
| The program header: G70 (inch) or G71 (metric), manual p2.37 | Every value in the processes on F4 |
| Starting values for processes you add **after** the change (metric: feeds like .08 mm/rev, lengths in mm) | Tool library values: nose radius, drill diameter, tap pitch, blade width |

So an inch job switched to metric still says `.003` for a feed, `-.5` for a
Z and `400` for a surface speed, now read as **.003 mm/rev**, **-.5 mm** and
**400 m/min**: the part comes out 25.4 times too small, and a CSS process
asks for about 80 times the spindle speed you meant (400 m/min on a diameter
that is now in mm), so in practice it runs at the CSS max RPM, or the
machine's top speed if that's blank. The other way round, the part comes out
25.4 times too big.

**The check won't save you here.** Small numbers are legal metric values, so
most of an unconverted job passes. Trying it on the example jobs: two posted
a complete program without a single error, and the other two were refused
only by chance (one feed fell below the metric minimum, one arc stopped
fitting at 3 decimals).

What to do instead:

- **Pick the units before you enter anything.** Changing units on an empty
  job is fine.
- **To switch a finished job,** convert every number yourself (inch × 25.4 =
  mm; mm ÷ 25.4 = inch) on F1, F2 and F4, or start a new job in the other
  units and re-import the model. Then check the backplot on F5 against the
  print.
- **Use a tool library in the job's units.** Tools have a units setting, but
  the program doesn't use it to convert anything: an inch nose radius of
  `.0156` in a metric job is taken as .0156 mm.

**Model import is the exception.** STEP, STL and 3MF files are converted to
the job's units at the moment you import them (the FreeCAD workbench and
`omniturn-cam step --units` the same way). A shape imported before you change
units isn't converted afterwards.

## Importing a STEP, STL or 3MF file

On **F2 Part Shape**, press **Import from model…** and pick the file.

STEP gives exact geometry. STL and 3MF (meshes, e.g. a PrusaSlicer project) also work: the
turning axis is found from the triangles and the outline is fitted back to lines and arcs,
typically within .002". Check mesh-imported sizes against the print. SolidWorks `.SLDPRT`
files can't be read outside SolidWorks: save them as STEP (AP214) first.

1. If the file has several solids (an assembly), choose one. You can also
   break a single part out of an assembly in FreeCAD and export just that
   body (File → Export → STEP).
2. The turning axis is found automatically, however the part sits in the
   model.
3. Check which end is the face (Z0) in the preview. Press **Flip** if it's
   the wrong end.
4. The OD becomes the shape `od`, and any bore or drilled hole becomes `id`.
   The OD is run out to the bar diameter at the back so G75/G78 have a
   closed area to rough. If the part is bigger than the bar set on F1, the
   bar size can be updated in the same step.

Flats, cross holes, hex and other features that aren't turned are listed
as notes. The shape is taken from the cut where the part is fullest, so
those features need their own operations. Fillets and arcs come in as arcs.
Chamfers come in as plain lines, not C words; the program is the same.

![STEP import](docs/screenshots/2-step-import.png)

From the command line:

```bash
omniturn-cam step part.step --flip --stock 0.75              # prints the shapes as TOML
omniturn-cam step part.step --flip --into myjob.toml         # adds them to a job file
```

## FreeCAD workbench

The same repository is a FreeCAD add-on (FreeCAD 1.0 or newer). It uses the
same code as the standalone app, through FreeCAD's own OpenCascade, so nothing
extra needs installing apart from `tomli-w`.

Install: clone the repo into FreeCAD's `Mod` folder (or, once it's listed, use
the Addon Manager, which also installs `tomli-w`):

```bash
cd ~/.local/share/FreeCAD/Mod          # FreeCAD 1.0/1.1; newer versions: ~/.local/share/FreeCAD/v<version>/Mod
git clone https://github.com/legacybending-maker/omniture-CNC-program-maker OmniTurnCAM
# then in FreeCAD's Python console, if it says tomli_w is missing:
#   import subprocess, sys; subprocess.run([sys.executable, "-m", "pip", "install", "--user", "tomli-w"])
```

Restart FreeCAD and pick **OmniTurn CAM** from the workbench list.

1. Select the turned part in the tree or click one of its faces (in an assembly,
   clicking a face picks that part). A Mesh object works too (an STL or 3MF
   brought in with File > Import, e.g. a 3D-print file): it goes through the
   same mesh import as the standalone app, so check its sizes against the
   print. A mesh with several parts in it is split into pieces, and clicking
   on one picks that piece.
2. **Extract turned profile.** The OD (orange) and ID (blue) are drawn on the
   part where it was cut. The task panel sets the units, which end is Z0, the
   bar diameter and the run-out, and lists the segments and anything that
   isn't turned. The profile is a normal parametric object: change the model
   and it follows; double-click it to change the settings.
3. **Save profile to job file.** A new file starts a job (8-character name, bar
   size, profiles); an existing job keeps its tools and operations and only
   gets new profiles. Open it in `omniturn-cam-gui` to program it.

![FreeCAD workbench](docs/screenshots/freecad-workbench.png)

How it fits together: `src/omniturn_cam/stepimport.py` does all the work and
never imports a CAD kernel; `kernels/ocp.py` (standalone) and
`kernels/freecad.py` (FreeCAD) each supply three things — list the solids,
describe each face, cut with a plane. `freecad_workbench/` is only the FreeCAD
front end. The STEP import tests run under both kernels and must agree:

```bash
pytest                                                    # OCP
PYTHONPATH=<freecad>/lib <freecad>/bin/python -m pytest   # FreeCAD kernel + workbench
```

## Command line

```bash
omniturn-cam post examples/manual_g75.toml --tools examples/tools.toml --plot out.png
omniturn-cam lint MANG75.cnc       # works on hand-written programs too
pytest
```

## Contributing

Changes go to `main` through a reviewed pull request; `main` is protected. Every
pull request runs lint, the whole suite as the standalone app (OCP + GUI,
Python 3.11 and 3.12) and again inside FreeCAD. The complete output of every
example job is checked line by line against `tests/golden/expected/`, so a
change to the G-code can't slip through unnoticed.

- [CONTRIBUTING.md](CONTRIBUTING.md): workflow, G-code change rules, review checklist
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the code fits together
- [docs/RELEASING.md](docs/RELEASING.md): versions and releases
- [CHANGELOG.md](CHANGELOG.md)

## Files

- `examples/tools.toml` – tool library. Screw-machine tooling (box tools,
  straddle knurls, die heads) are their own tool kinds. Each tool has an
  orientation: radial, axial, or perpendicular to the plate. A tool can point
  at a STEP/DXF model of itself.
- `examples/manual_g75.toml` – the manual's G75 example as a full job.
- `package.xml`, `freecad_workbench/` – the FreeCAD add-on (see above).
- `tests/data/*.step` – STEP parts the import tests use; rebuild them with
  `python tests/stepparts.py` after changing a part.
- `docs/omniturn-post-rules.md` – every formatting rule the post follows, with
  manual page references and the items still to verify on a machine.
- `tests/golden/` – golden jobs, the exact programs they produce, and
  `verified.toml`, the record of programs proved out on the machine.

## Things to verify on a real machine

Please open an issue with what your machine does:

- X and Z travel for your machine (set `x_travel` / `z_travel` in machine.toml)
- G33 on firmware older than the 2023 manual

## License

GPL-3.0-or-later. Free to use, modify and share; derivatives must stay open.
The OmniTurn manual is © OmniTurn and is not included. Get it from omniturn.com.
OmniTurn is a trademark of its owner; this project is not affiliated with it.
