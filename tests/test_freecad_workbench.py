"""FreeCAD workbench, without the GUI. Runs only under FreeCAD's Python:

PYTHONPATH=/path/to/freecad/lib  /path/to/freecad/bin/python -m pytest tests/test_freecad_workbench.py
"""

import sys
import tomllib
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
import Part  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "freecad_workbench"))

from omniturn_freecad.export import job_name, save_profiles  # noqa: E402
from omniturn_freecad.feature import is_profile, make_profile, profiles_of  # noqa: E402

from omniturn_cam.job import profile_to_dict  # noqa: E402
from omniturn_cam.meshimport import import_mesh  # noqa: E402
from omniturn_cam.stepimport import import_step  # noqa: E402

DATA = ROOT / "tests" / "data"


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


def _on_part(prof, src):
    """Every vertex of the drawn profile lies on the part, both in global coordinates."""

    def containers(obj):  # placement of the containers an object sits in
        pl, parent = App.Placement(), obj.getParentGeoFeatureGroup()
        while parent is not None:
            pl = parent.Placement.multiply(pl)
            parent = parent.getParentGeoFeatureGroup()
        return pl

    solid_g = Part.getShape(src).Solids[0].transformGeometry(containers(src).toMatrix())
    for v in prof.Shape.Vertexes:  # Shape vertices already include prof's own placement
        p = containers(prof).multVec(v.Point)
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


# ----------------------------------------------------------------------------- Mesh objects (issue #12)
MESH_TOL = 0.0025  # inch: what a mesh import holds against the exact CAD outline (as in test_meshimport.py)


def add_mesh(doc, name, deflection=0.002):
    """A Mesh object made from one of the STEP fixtures, the way an imported
    STL/3MF arrives in FreeCAD: triangles only, no solid behind them.

    MeshPart.meshFromShape tessellates finely (0.002 mm, like a CAD STL
    export) so the mesh is a fair stand-in for a real print file.
    """
    import Mesh
    import MeshPart

    shape = Part.Shape()
    shape.read(str(DATA / f"{name}.step"))
    obj = doc.addObject("Mesh::Feature", f"{name}_mesh")
    obj.Mesh = Mesh.Mesh(MeshPart.meshFromShape(Shape=shape, LinearDeflection=deflection, AngularDeflection=0.05))
    return obj


def test_mesh_object_matches_the_standalone_stl_import(doc, tmp_path):
    """The point of issue #12: a Mesh object gives the same profile as the
    standalone app reading the same triangles from an STL file. Both go
    through meshimport.import_mesh_body; this catches the workbench handing
    over the points in another frame or another order that changes the fit.
    """
    src = add_mesh(doc, "bush")
    stl = tmp_path / "bush.stl"
    src.Mesh.write(str(stl))
    prof = make_profile(src)
    prof.Flip = True
    prof.RunOutToStock = False
    doc.recompute()
    assert is_profile(prof) and prof.OD and prof.ID
    # The mesh warning must reach the operator in FreeCAD too: mesh sizes are
    # only as good as the mesh, and the operator has to check them.
    assert any("mesh" in w for w in prof.Warnings)
    got, data = profiles_of(prof)
    want = import_mesh(stl, flip=True)
    # STL stores float32 corners, so the file round trip moves points by
    # ~1e-6 mm; the profiles agree far inside the mesh tolerance, not to the bit.
    for side in ("od", "id"):
        a, b = got[side], getattr(want, side)
        assert len(a.segments) == len(b.segments)
        assert [type(x) for x in a.segments] == [type(x) for x in b.segments]
        ends = lambda prof: [prof.start] + [seg.end for seg in prof.segments]  # noqa: E731
        for pa, pb in zip(ends(a), ends(b), strict=True):
            assert pa.x == pytest.approx(pb.x, abs=1e-5) and pa.z == pytest.approx(pb.z, abs=1e-5)
    assert data["max_dia"] == pytest.approx(want.max_dia, abs=1e-5)


def test_imported_stl_gives_exactly_the_standalone_profile(doc, tmp_path):
    """An STL opened with File > Import gives the standalone app's profile to
    the last digit, for both ends of the part (issue #46).

    Mesh.insert (what File > Import runs) renumbers the points and turns each
    triangle's corners round. Before meshimport._weld put every mesh in one
    canonical order, that moved where the line/arc fit split a corner, so the
    same file gave two slightly different profiles in the two front ends. The
    test above builds the mesh in memory, which keeps FreeCAD's own order and
    so can't see this; this one goes through a real file import.
    """
    import Mesh

    stl = tmp_path / "bush.stl"
    add_mesh(doc, "bush").Mesh.write(str(stl))
    Mesh.insert(str(stl), doc.Name)
    src = doc.Objects[-1]
    prof = make_profile(src)
    prof.RunOutToStock = False
    for flip in (False, True):
        prof.Flip = flip
        doc.recompute()
        got, _ = profiles_of(prof)
        want = import_mesh(stl, flip=flip)
        # profile_to_dict is what a job file stores, so equal dicts mean the
        # two front ends would write the same shape into the job.
        assert profile_to_dict(got["od"]) == profile_to_dict(want.od)
        assert profile_to_dict(got["id"]) == profile_to_dict(want.id)


def test_mesh_object_agrees_with_the_exact_step_profile(doc):
    """Against the exact solid, a mesh is good to MESH_TOL (the same promise
    test_meshimport.py makes for STL files): sizes, and a bore found."""
    src = add_mesh(doc, "bush")
    prof = make_profile(src)
    prof.Flip = True
    prof.RunOutToStock = False
    doc.recompute()
    exact = import_step(DATA / "bush.step", flip=True, kernel="freecad")
    for flip in (True, False):  # a mesh's axis may point either way; take the end that matches
        prof.Flip = flip
        doc.recompute()
        got, data = profiles_of(prof)
        if abs(got["od"].start.x - exact.od.start.x) < MESH_TOL:
            break
    assert data["max_dia"] == pytest.approx(exact.max_dia, abs=MESH_TOL)
    assert data["length"] == pytest.approx(exact.length, abs=MESH_TOL)
    assert "id" in got and got["id"].start.x == pytest.approx(exact.id.start.x, abs=MESH_TOL)


def _on_solid(prof, solid, tol):
    """Every vertex of the drawn profile lies within tol (mm) of the solid,
    both in global coordinates (see _on_part)."""

    def containers(obj):
        pl, parent = App.Placement(), obj.getParentGeoFeatureGroup()
        while parent is not None:
            pl = parent.Placement.multiply(pl)
            parent = parent.getParentGeoFeatureGroup()
        return pl

    for v in prof.Shape.Vertexes:
        p = containers(prof).multVec(v.Point)
        assert solid.distToShape(Part.Vertex(p))[0] < tol


def test_mesh_profile_is_drawn_on_the_mesh_in_a_moved_container(doc):
    """The profile must be drawn where the mesh is, through the mesh's own
    Placement and its App::Part's, or the operator sees it floating off the
    part and can't check it by eye."""
    asm = doc.addObject("App::Part", "Assembly")
    asm.Placement = App.Placement(App.Vector(100, 50, -20), App.Rotation(App.Vector(0, 1, 1), 70))
    src = add_mesh(doc, "manual")
    asm.addObject(src)
    src.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation(App.Vector(1, 0, 0), 90))
    prof = make_profile(src)
    prof.RunOutToStock = False
    doc.recompute()
    assert prof in asm.Group and prof.OD
    # The exact solid, moved the same way, stands in for "the mesh surface".
    solid = Part.Shape()
    solid.read(str(DATA / "manual.step"))
    solid.Placement = asm.Placement.multiply(src.Placement)
    _on_solid(prof, solid, 0.05)  # mm: mesh fit tolerance plus the mesh's own chord error


def test_mesh_pieces_are_picked_like_solids(doc):
    """A mesh of two parts: SolidIndex picks a piece, largest first, and a bad
    index is a warning on the object, not an exception that stops recompute."""
    src = add_mesh(doc, "two")
    prof = make_profile(src, solid_index=5)
    doc.recompute()
    assert prof.Shape.isNull() and "out of range" in prof.Warnings[0]
    sizes = []
    for i in (0, 1):
        prof.SolidIndex = i
        doc.recompute()
        assert not prof.Shape.isNull(), prof.Warnings
        sizes.append(prof.MaxDiameter.Value)
    # the two fixtures are different parts, so the pieces give different profiles
    assert sizes[0] != pytest.approx(sizes[1])


def test_a_mesh_that_isnt_turned_is_flagged(doc):
    """A square block isn't a turned part. The core's mesh import still cuts
    it (the same as reading the block from an STL in the standalone app) but
    says how much of it isn't turned; that warning must reach the operator in
    FreeCAD, or a wrong pick looks like a good profile."""
    import Mesh

    src = doc.addObject("Mesh::Feature", "box")
    src.Mesh = Mesh.createBox(10, 20, 30)
    prof = make_profile(src)
    doc.recompute()
    assert any("isn't turned" in w for w in prof.Warnings)


def test_an_empty_mesh_gives_a_warning_not_an_error(doc):
    """An empty Mesh object (a failed import) is a message on the profile,
    and the document still recomputes."""
    import Mesh

    src = doc.addObject("Mesh::Feature", "empty")
    src.Mesh = Mesh.Mesh()
    prof = make_profile(src)
    doc.recompute()
    assert prof.Shape.isNull() and "empty mesh" in prof.Warnings[0] and not prof.OD


def test_save_mesh_profile_to_job(doc, tmp_path):
    """The hand-off to omniturn-cam is the same for a mesh as for a solid."""
    pytest.importorskip("tomli_w")
    src = add_mesh(doc, "bush")
    prof = make_profile(src)
    prof.Flip = True
    doc.recompute()
    job = tmp_path / "bush.toml"
    assert "Started job" in save_profiles(prof, job)
    data = tomllib.loads(job.read_text())
    assert set(data["profile"]) == {"od", "id"}


def test_job_name():
    assert job_name("Push to Draw-14 solid 3") == "PUSHTODR"
    assert job_name("###") == "PART"
