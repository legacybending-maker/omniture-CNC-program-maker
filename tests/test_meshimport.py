"""Mesh (STL / 3MF) import compared with the exact STEP import of the same parts."""

import numpy as np
import pytest

pytest.importorskip("OCP")

import stepparts as sp  # noqa: E402

from omniturn_cam.geometry import Arc  # noqa: E402
from omniturn_cam.job import profile_to_dict  # noqa: E402
from omniturn_cam.meshimport import FIT_TOL, import_mesh, import_mesh_body, mesh_from_triangles, read_mesh  # noqa: E402
from omniturn_cam.modelimport import import_model  # noqa: E402
from omniturn_cam.stepimport import StepImportError, import_step  # noqa: E402

TOL = 0.0025  # inch: what a mesh import holds against the exact CAD outline (arcs within ~.002")


def deviation(a, b):
    """Largest distance (inch) from any point on outline a to outline b, both ways."""
    pa = np.array(a.polyline(2.0)) * [1, 0.5]  # (z, diameter) -> (z, radius)
    pb = np.array(b.polyline(2.0)) * [1, 0.5]

    def dense(p):
        out = [p[0]]
        for q in p[1:]:
            n = max(1, int(np.linalg.norm(q - out[-1]) / 0.002))
            out.extend(out[-1] + (q - out[-1]) * k / n for k in range(1, n + 1))
        return np.array(out)

    pa, pb = dense(pa), dense(pb)
    d = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2)
    return max(d.min(1).max(), d.min(0).max())


def best_end(path, ref):
    """Mesh axis direction is arbitrary: compare whichever end-for-end import is closer."""
    results = [import_model(path, flip=f) for f in (True, False)]
    return min(results, key=lambda r: deviation(r.od, ref.od))


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    d = tmp_path_factory.mktemp("mesh")
    return {
        "manual_step": sp.write(d / "manual.step", sp.manual_part()),
        "bush_step": sp.write(d / "bush.step", sp.bushing()),
        "manual_stl": sp.write_stl(d / "manual.stl", sp.manual_part()),
        "manual_ascii": sp.write_stl(d / "manual_ascii.stl", sp.manual_part(), ascii=True),
        "moved_stl": sp.write_stl(d / "moved.stl", sp.move(sp.manual_part(), 10, -5, 30, (1, 1, 0), 63)),
        "bush_3mf": sp.write_3mf(d / "bush.3mf", sp.bushing()),
    }


@pytest.mark.parametrize("mesh", ["manual_stl", "manual_ascii", "moved_stl"])
def test_stl_outline_matches_step(parts, mesh):
    ref = import_step(parts["manual_step"], flip=True)
    r = best_end(parts[mesh], ref)
    assert deviation(r.od, ref.od) < TOL
    assert abs(r.max_dia - ref.max_dia) < TOL and abs(r.length - ref.length) < TOL
    bead = [s for s in r.od.segments if isinstance(s, Arc)]
    assert bead and all(abs(a.radius - 0.0935) < TOL and a.direction == "ccw" for a in bead)
    assert any("mesh" in w for w in r.warnings)
    assert not any("isn't turned" in w for w in r.warnings)


def test_3mf_with_item_transform_gives_od_and_id(parts):
    ref = import_step(parts["bush_step"], flip=True)
    r = best_end(parts["bush_3mf"], ref)
    assert deviation(r.od, ref.od) < TOL
    assert r.id is not None and deviation(r.id, ref.id) < TOL


def test_solidworks_part_files_get_a_clear_message(tmp_path):
    p = tmp_path / "part.SLDPRT"
    p.write_bytes(b"\x7f\xa2\xc4\xe9")
    with pytest.raises(StepImportError, match="STEP"):
        import_model(p)


# ----------------------------------------------------------------------------- meshes from memory (issue #12)
# The FreeCAD workbench hands the core triangles it already has in memory
# (mesh_from_triangles + import_mesh_body) instead of a file name. These tests
# hold that path to the file path, without needing FreeCAD.


@pytest.mark.parametrize("turn", ["all by one", "all by two", "at random"])
def test_mesh_numbering_doesnt_change_the_profile(parts, turn):
    """The same triangles, numbered and ordered differently, give the same
    profile to the last digit. FreeCAD renumbers points and turns triangle
    corners round when it loads an STL; before the canonical form in
    meshimport._weld that moved a chamfer end on the bushing by about .00005",
    so the same file gave two different profiles in the two front ends.

    The moved manual part is used because it shows the problem for every
    reordering tried (it has the bead arc, where the fit is most sensitive);
    some meshes and orderings happen not to, which would let a broken
    _weld through."""
    path = parts["moved_stl"]
    body = read_mesh(path)[0]
    # A fixed seed, so a failure can be reproduced exactly.
    rng = np.random.default_rng(1)
    order = rng.permutation(len(body.vertices))  # new number -> old number
    new_number = np.argsort(order)  # old number -> new number
    tris = new_number[body.triangles]
    # Turn the triangles' corners round (b, c, a): same facet, same winding.
    # One number per triangle, as a column ([:, None] makes it (m, 1)), so
    # take_along_axis gets an (m, 3) table of column numbers.
    steps = {"all by one": np.ones(len(tris), int), "all by two": np.full(len(tris), 2)}
    shift = steps.get(turn, rng.integers(0, 3, len(tris)))[:, None]
    tris = np.take_along_axis(tris, (shift + np.arange(3)) % 3, axis=1)
    renumbered = mesh_from_triangles("manual", body.vertices[order].tolist(), tris.tolist())
    for flip in (False, True):
        want = import_mesh(path, flip=flip)
        got = import_mesh_body(renumbered, flip=flip)
        assert profile_to_dict(got.od) == profile_to_dict(want.od)


def test_mesh_import_says_where_the_cut_is(parts):
    """ImportResult.axis/radial put every profile point back on the part, so the
    FreeCAD workbench can draw the profile on the mesh. Checked against the
    exact solid the mesh came from, moved off the world axes."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer

    shape = sp.move(sp.manual_part(), 10, -5, 30, (1, 1, 0), 63)  # same as moved_stl
    # The shell is the surface. A point inside a solid is 0 from the solid,
    # so measuring to the solid could never fail.
    shell = TopExp_Explorer(shape, TopAbs_SHELL).Current()

    def off_surface(point):
        v = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
        return BRepExtrema_DistShapeShape(shell, v).Value()

    for flip in (False, True):
        r = import_mesh(parts["moved_stl"], flip=flip)
        assert r.axis is not None
        corners = [r.od.start] + [s.end for s in r.od.segments]
        for p in corners:
            assert off_surface(r.to_model(p.x, p.z)) < FIT_TOL  # mm
        # ...and the check can fail: 1 mm in front of the face is 1 mm off the part.
        assert off_surface(r.to_model(r.od.start.x, r.od.start.z + 1 / 25.4)) > 0.9


@pytest.mark.parametrize(
    ("points", "triangles", "message"),
    [
        ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], "no triangles"),
        ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 3)], "don't exist"),
        ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, -1, 2)], "don't exist"),
        ([(0, 0, 0), (1, 0, float("nan")), (0, 1, 0)], [(0, 1, 2)], "NaN"),
        ([(0, 0), (1, 0), (0, 1), (1, 1), (2, 2), (3, 3)], [(0, 1, 2)], r"\(x, y, z\)"),
        ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1)], "three point numbers"),
        ([(0, 0, 0), (1, 0, 0), "abc"], [(0, 1, 2)], "can't be read"),
    ],
)
def test_bad_mesh_data_is_refused_with_a_clear_message(points, triangles, message):
    """Triangles from another program are checked before any maths runs on
    them. A NaN would otherwise poison the axis fit without raising, and six
    (x, y) pairs must not quietly become four (x, y, z) points."""
    with pytest.raises(StepImportError, match=message):
        mesh_from_triangles("part", points, triangles)
