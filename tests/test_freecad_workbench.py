"""FreeCAD workbench, without the GUI. Runs only under FreeCAD's Python:

PYTHONPATH=/path/to/freecad/lib  /path/to/freecad/bin/python -m pytest tests/test_freecad_workbench.py
"""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
import Mesh  # noqa: E402
import MeshPart  # noqa: E402
import Part  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "freecad_workbench"))

from omniturn_freecad.export import job_name, save_profiles  # noqa: E402
from omniturn_freecad.feature import can_extract, is_profile, make_profile, profiles_of  # noqa: E402

from omniturn_cam.geometry import Arc  # noqa: E402
from omniturn_cam.job import profile_to_dict  # noqa: E402
from omniturn_cam.meshimport import FIT_TOL, import_mesh  # noqa: E402
from omniturn_cam.stepimport import import_step  # noqa: E402

DATA = ROOT / "tests" / "data"
# inch: how close a mesh import must come to the exact CAD outline. The same
# allowance tests/test_meshimport.py gives the standalone mesh import, since
# it's the same code; a mesh only holds the shape to its facets.
MESH_TOL = 0.0025


@pytest.fixture
def doc():
    d = App.newDocument("OmniTurnTest")
    name = d.Name
    yield d
    if name in App.listDocuments():  # a test may already have closed it
        App.closeDocument(name)


def add_step(doc, name):
    shape = Part.Shape()
    shape.read(str(DATA / f"{name}.step"))
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def test_profile_object_matches_standalone_import(doc):
    src = add_step(doc, "bush")
    prof = make_profile(src)
    prof.Flip = True
    prof.RunOutToStock = False
    doc.recompute()
    assert is_profile(prof) and not prof.Warnings
    got, data = profiles_of(prof)
    want = import_step(DATA / "bush.step", flip=True, kernel="freecad")
    assert profile_to_dict(got["od"]) == profile_to_dict(want.od)
    assert profile_to_dict(got["id"]) == profile_to_dict(want.id)
    assert prof.OD[0].startswith("start  X0.5600  Z0.0000")
    assert prof.MaxDiameter.Value == pytest.approx(25.4)
    assert prof.PartLength.Value == pytest.approx(1.25 * 25.4)


def test_profile_is_drawn_on_the_part_even_when_moved(doc):
    src = add_step(doc, "moved")
    prof = make_profile(src)
    prof.Flip = True
    doc.recompute()
    # every vertex of the drawn profile lies on the part's surface
    solid = src.Shape.Solids[0]
    for v in prof.Shape.Vertexes:
        assert solid.distToShape(Part.Vertex(v.Point))[0] < 1e-4
    assert len(prof.Shape.Edges) == len(prof.OD) - 1  # one edge per segment (first line is the start)
    assert any(isinstance(e.Curve, Part.Circle) for e in prof.Shape.Edges)  # the bead stays an arc


def _containers(obj):
    """Placement of the containers an object sits in (App::Part inside App::Part...)."""
    pl, parent = App.Placement(), obj.getParentGeoFeatureGroup()
    while parent is not None:
        pl = parent.Placement.multiply(pl)
        parent = parent.getParentGeoFeatureGroup()
    return pl


def _on_part(prof, src):
    """Every vertex of the drawn profile lies on the part, both in global coordinates."""
    solid_g = Part.getShape(src).Solids[0].transformGeometry(_containers(src).toMatrix())
    for v in prof.Shape.Vertexes:  # Shape vertices already include prof's own placement
        p = _containers(prof).multVec(v.Point)
        assert solid_g.distToShape(Part.Vertex(p))[0] < 1e-4


def test_profile_follows_placement(doc):
    src = add_step(doc, "manual")
    src.Placement = App.Placement(App.Vector(40, -15, 7), App.Rotation(App.Vector(1, 2, 0), 35))
    prof = make_profile(src)
    prof.RunOutToStock = False  # the run-out goes out to the bar, off the part by design
    doc.recompute()
    assert prof.OD and not prof.Warnings
    _on_part(prof, src)


def test_profile_goes_in_the_parts_container(doc):
    asm = doc.addObject("App::Part", "Assembly")
    asm.Placement = App.Placement(App.Vector(100, 50, -20), App.Rotation(App.Vector(0, 1, 1), 70))
    src = add_step(doc, "bush")
    asm.addObject(src)
    src.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation(App.Vector(1, 0, 0), 90))
    prof = make_profile(src)
    prof.RunOutToStock = False
    doc.recompute()
    assert prof in asm.Group and prof.ID
    _on_part(prof, src)
    # moving the assembly moves the profile with it, no recompute needed
    asm.Placement.Base += App.Vector(0, 0, 30)
    _on_part(prof, src)


def test_feature_inside_a_body_means_the_body(doc):
    asm = doc.addObject("App::Part", "Assembly")
    asm.Placement.Base = App.Vector(0, 80, 0)
    body = doc.addObject("PartDesign::Body", "Body")
    asm.addObject(body)
    body.BaseFeature = add_step(doc, "manual")  # Body gets a BaseFeature object inside it
    doc.recompute()
    inner = [o for o in body.Group if o.isDerivedFrom("PartDesign::Feature")][0]
    prof = make_profile(inner)
    prof.RunOutToStock = False
    doc.recompute()
    assert prof.Source is body and prof in asm.Group and prof not in body.Group
    _on_part(prof, body)


def test_stock_runout_and_units(doc):
    src = add_step(doc, "manual")
    prof = make_profile(src)
    prof.Flip = True
    prof.StockDiameter = 1.0 * 25.4
    doc.recompute()
    assert prof.OD[-1] == "line   X1.0000  Z-1.0000"
    prof.Units = "metric"
    doc.recompute()
    assert prof.OD[-1] == "line   X25.400  Z-25.400"


def test_springs_and_bad_index_give_warnings_not_errors(doc):
    src = add_step(doc, "two")
    prof = make_profile(src, solid_index=5)
    doc.recompute()
    assert prof.Shape.isNull() and "out of range" in prof.Warnings[0]
    prof.SolidIndex = 1
    doc.recompute()
    assert not prof.Shape.isNull() and prof.ID


def test_save_to_new_and_existing_job(doc, tmp_path):
    pytest.importorskip("tomli_w")
    src = add_step(doc, "bush")
    prof = make_profile(src)
    prof.Flip = True
    doc.recompute()
    job = tmp_path / "bush.toml"
    assert "Started job BUSH" in save_profiles(prof, job)
    data = tomllib.loads(job.read_text())
    assert data["job"]["name"] == "BUSH" and data["stock"]["diameter"] == 1.0
    assert set(data["profile"]) == {"od", "id"}
    # an existing job keeps everything but the profiles
    job.write_text(job.read_text().replace('name = "BUSH"', 'name = "KEEPME"'))
    prof.Flip = False
    doc.recompute()
    assert "Added od, id" in save_profiles(prof, job)
    data2 = tomllib.loads(job.read_text())
    assert data2["job"]["name"] == "KEEPME" and data2["profile"] != data["profile"]


def test_document_round_trip(doc, tmp_path):
    src = add_step(doc, "manual")
    prof = make_profile(src)
    prof.Flip = True
    doc.recompute()
    od, name = list(prof.OD), prof.Name
    path = str(tmp_path / "part.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(path)
    try:
        p2 = d2.getObject(name)
        assert is_profile(p2) and list(p2.OD) == od
        p2.Flip = False
        d2.recompute()
        assert list(p2.OD) != od
    finally:
        App.closeDocument(d2.Name)


def test_job_name():
    assert job_name("Push to Draw-14 solid 3") == "PUSHTODR"
    assert job_name("###") == "PART"


# ----------------------------------------------------------------------------- meshes (issue #12)
# Customers sometimes only have a 3D-print file (STL / 3MF). FreeCAD imports
# those as Mesh objects, not solids, and Extract Profile has to take them
# through the core's mesh import: the same code the standalone app runs on
# the same file. These tests build their meshes from the STEP fixtures, so the
# exact CAD outline is there to compare against.


def tessellate(name):
    """The solid in tests/data/<name>.step and a mesh of it, as fine as a CAD
    program's STL export (the same settings as tests/stepparts.py write_stl)."""
    shape = Part.Shape()
    shape.read(str(DATA / f"{name}.step"))
    # Keyword arguments, because meshFromShape picks its mesher by which ones
    # it's given. Relative=False means LinearDeflection is in mm.
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.002, AngularDeflection=0.05, Relative=False)
    return shape, mesh


def add_mesh(doc, name):
    """A Mesh object of tests/data/<name>.step, plus the exact solid it came from."""
    shape, mesh = tessellate(name)
    obj = doc.addObject("Mesh::Feature", f"{name}_mesh")
    obj.Mesh = mesh
    return obj, shape.Solids[0]


def deviation(a, b):
    """Largest distance (inch) from any point on outline a to outline b, both ways.

    The mesh fit can split an outline into different segments than the CAD
    model has (a chamfer end a little off, a bead in two arcs), so comparing
    segment lists would fail on harmless differences. Comparing the shapes
    point by point checks what matters at the machine: where the tool goes.
    """
    pa = np.array(a.polyline(2.0)) * [1, 0.5]  # (z, diameter) -> (z, radius)
    pb = np.array(b.polyline(2.0)) * [1, 0.5]

    def dense(p):  # a point every .002" along the outline, so no gap hides a bump
        out = [p[0]]
        for q in p[1:]:
            n = max(1, int(np.linalg.norm(q - out[-1]) / 0.002))
            out.extend(out[-1] + (q - out[-1]) * k / n for k in range(1, n + 1))
        return np.array(out)

    pa, pb = dense(pa), dense(pb)
    d = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2)
    return max(d.min(1).max(), d.min(0).max())


def best_flip(doc, prof, ref):
    """Recompute with both settings of Flip and keep the one closer to ref.

    Which end of a mesh's axis counts as "forward" comes from the triangles,
    not from how the CAD model was drawn, so the face can land at either end.
    The operator sorts that out with the Flip box; the test does the same."""
    results = []
    for flip in (True, False):
        prof.Flip = flip
        doc.recompute()
        got, _ = profiles_of(prof)
        results.append((deviation(got["od"], ref.od), flip))
    prof.Flip = min(results)[1]
    doc.recompute()
    return profiles_of(prof)[0]


def test_mesh_object_gives_the_same_profile_as_the_standalone_app(doc, tmp_path):
    """An STL opened in FreeCAD gives exactly the profile the standalone app
    gives for the same file. If the two front ends drifted apart, a job made in
    one and checked in the other would disagree about the part."""
    _, mesh = tessellate("bush")
    stl = tmp_path / "bush.stl"
    mesh.write(str(stl))
    Mesh.insert(str(stl), doc.Name)  # what File > Import does with an STL
    src = doc.Objects[-1]
    prof = make_profile(src)
    prof.RunOutToStock = False
    for flip in (False, True):
        prof.Flip = flip
        doc.recompute()
        got, data = profiles_of(prof)
        want = import_mesh(stl, flip=flip)
        assert profile_to_dict(got["od"]) == profile_to_dict(want.od)
        assert profile_to_dict(got["id"]) == profile_to_dict(want.id)
    assert data["solid"] == "bush mesh"
    assert any("mesh" in w for w in prof.Warnings)  # "check the sizes against the print"


def test_3mf_in_freecad_matches_the_standalone_import(doc, tmp_path):
    """3MF: the item transform puts the part 150 mm off the origin, the way a
    slicer saves it. FreeCAD keeps mesh points as 32-bit floats and the file
    has them as text, so the points differ by about .000003 mm and the two
    can't be bit-identical. The line/arc fit may end a segment anywhere within
    its tolerance (meshimport.FIT_TOL) of the mesh, and a tiny change in the
    input can move that choice, so two fits of nearly the same points agree to
    within twice that tolerance, not better."""
    _, mesh = tessellate("bush")
    mesh.Placement = App.Placement(App.Vector(150, 120, 0), App.Rotation())
    path = tmp_path / "bush.3mf"
    mesh.write(str(path))
    Mesh.insert(str(path), doc.Name)
    prof = make_profile(doc.Objects[-1])
    prof.RunOutToStock = False
    prof.Flip = True
    doc.recompute()
    got, _ = profiles_of(prof)
    want = import_mesh(path, flip=True)
    both_fits = 2 * FIT_TOL / 25.4  # inch
    assert deviation(got["od"], want.od) < both_fits
    assert deviation(got["id"], want.id) < both_fits


def test_mesh_profile_matches_the_step_profile(doc):
    """The mesh of a part gives (within a mesh's accuracy) the profile the exact
    STEP model gives: OD and ID, diameter and length."""
    src, _ = add_mesh(doc, "bush")
    prof = make_profile(src)
    prof.RunOutToStock = False
    ref = import_step(DATA / "bush.step", flip=True, kernel="freecad")
    got = best_flip(doc, prof, ref)
    assert deviation(got["od"], ref.od) < MESH_TOL
    assert deviation(got["id"], ref.id) < MESH_TOL
    assert prof.MaxDiameter.Value == pytest.approx(25.4, abs=MESH_TOL * 25.4)
    assert prof.PartLength.Value == pytest.approx(1.25 * 25.4, abs=MESH_TOL * 25.4)


def test_mesh_profile_is_drawn_on_the_part_and_follows_placement(doc):
    """The orange/blue profile has to sit on the mesh in the 3D view, or the
    operator can't see which end is the face. Here the mesh is moved and turned
    and sits in a moved App::Part, like a part in an assembly."""
    asm = doc.addObject("App::Part", "Assembly")
    asm.Placement = App.Placement(App.Vector(100, 50, -20), App.Rotation(App.Vector(0, 1, 1), 70))
    src, solid = add_mesh(doc, "manual")
    asm.addObject(src)
    src.Placement = App.Placement(App.Vector(40, -15, 7), App.Rotation(App.Vector(1, 2, 0), 35))
    prof = make_profile(src)
    prof.RunOutToStock = False  # the run-out goes out to the bar, off the part by design
    doc.recompute()
    assert prof.OD and prof in asm.Group

    # The reference is the exact solid the mesh was made from, moved the same
    # way. Its shell (the surface, not the solid) is what we measure to: a
    # point inside a solid is 0 from the solid, so that check couldn't fail.
    shell = solid.Shells[0].transformGeometry(_containers(src).multiply(src.Placement).toMatrix())

    def off_surface(p):
        return shell.distToShape(Part.Vertex(_containers(prof).multVec(p)))[0]

    for v in prof.Shape.Vertexes:
        assert off_surface(v.Point) < FIT_TOL  # mm
    # ...and the check can fail: the middle of the axis is deep inside the part.
    mid = sum((v.Point for v in prof.Shape.Vertexes), App.Vector()) * (1 / len(prof.Shape.Vertexes))
    assert off_surface(mid) > 1.0
    assert any(isinstance(e.Curve, Part.Circle) for e in prof.Shape.Edges)  # the bead stays an arc
    got, _ = profiles_of(prof)
    assert any(isinstance(s, Arc) for s in got["od"].segments)


def test_mesh_bad_index_gives_a_warning_not_an_error(doc):
    """A mesh object is one body. A SolidIndex left over from a multi-solid
    part must show up in Warnings, not crash the recompute."""
    src, _ = add_mesh(doc, "bush")
    prof = make_profile(src, solid_index=1)
    doc.recompute()
    assert prof.Shape.isNull() and "out of range" in prof.Warnings[0]
    prof.SolidIndex = 0
    doc.recompute()
    assert not prof.Shape.isNull() and prof.ID


def test_extract_takes_solids_and_meshes_only(doc):
    """What the Extract command will accept from the selection."""
    solid = add_step(doc, "bush")
    mesh, _ = add_mesh(doc, "bush")
    empty = doc.addObject("Mesh::Feature", "Empty")  # no triangles: nothing to cut
    prof = make_profile(solid)
    doc.recompute()
    assert can_extract(solid) and can_extract(mesh)
    assert not can_extract(empty)
    assert not can_extract(prof)  # a profile is made of edges; extracting from it makes no sense
    assert not can_extract(doc.addObject("App::FeaturePython", "NoShape"))


def test_mesh_profile_saves_to_a_job_and_with_the_document(doc, tmp_path):
    """The rest of the workbench doesn't care where the profile came from:
    Save to job works, and the profile recomputes after the .FCStd is reopened
    (the mesh is stored in the document, not re-read from the STL)."""
    pytest.importorskip("tomli_w")
    src, _ = add_mesh(doc, "bush")
    prof = make_profile(src)
    prof.Flip = True
    doc.recompute()
    job = tmp_path / "bush.toml"
    save_profiles(prof, job)
    data = tomllib.loads(job.read_text())
    assert set(data["profile"]) == {"od", "id"} and "bush_mesh mesh" in data["job"]["description"]

    od, name = list(prof.OD), prof.Name
    path = str(tmp_path / "part.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    d2 = App.openDocument(path)
    try:
        p2 = d2.getObject(name)
        p2.touch()  # force a real recompute from the stored mesh
        d2.recompute()
        assert is_profile(p2) and list(p2.OD) == od
    finally:
        App.closeDocument(d2.Name)
