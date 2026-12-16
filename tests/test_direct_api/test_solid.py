"""
build123d imports

name: test_solid.py
by:   Gumyr
date: January 22, 2025

desc:
    This python module contains tests for the build123d project.

license:

    Copyright 2025 Gumyr

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this file except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    Unless required by applicable law or agreed to in writing, software
    distributed on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
    See the License for the specific language governing permissions and
    limitations under the License.

"""

import math
import unittest

# Mocks for testing failure cases
from unittest.mock import MagicMock, patch

from build123d.build_enums import GeomType, Kind, SweepFrame, Until
from build123d.geometry import Axis, Location, Plane, Pos, Rot, Vector
from build123d.objects_curve import Spline
from build123d.objects_part import Box, Torus
from build123d.objects_sketch import Circle, Rectangle
from build123d.topology import (
    ShapeList,
    Compound,
    DraftAngleError,
    Edge,
    Face,
    Shell,
    SkipClean,
    Solid,
    Vertex,
    Wire,
)
import build123d
from nanocct.BRepOffsetAPI import BRepOffsetAPI_DraftAngle
from nanocct.StdFail import StdFail_NotDone
from nanocct.TopAbs import TopAbs_Orientation
import nanocct.TopoDS as TopoDS
from nanocct.TopoDS import TopoDS_Shape


class TestSolid(unittest.TestCase):
    def test_make_solid(self):
        box_faces = Solid.make_box(1, 1, 1).faces()
        box_shell = Shell(box_faces)
        box = Solid(box_shell)
        self.assertAlmostEqual(box.area, 6, 5)
        self.assertAlmostEqual(box.volume, 1, 5)
        self.assertTrue(box.is_valid)

    def test_axis_of_rotation(self):
        cylinder = Solid.make_cylinder(1.5, 6)
        rim = cylinder.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[0]
        sphere = Solid.make_sphere(3)
        tilted = Rot(40, 25, 0) * sphere  # the axis of its sphere is not along Z
        slab = Pos(-5, -5, 0) * Solid.make_box(10, 10, 10)
        across = Pos(-5, 0, 3) * (Rot(0, 90, 0) * Solid.make_cylinder(0.4, 10))
        boss = Pos(0.5, 0, 6) * Solid.make_cylinder(0.5, 2)
        placed = Pos(3, -2, 1) * Rot(30, 50, 70)
        along_z = {
            "a cylinder": cylinder,
            # the torus of the fillet has its axis the other way from the cylinder
            "a bull nose": cylinder.fillet(0.5, [rim]),
            "a cone": Solid.make_cone(2, 1, 4),
            "a torus": Solid.make_torus(5, 1),
            "a dome": (tilted & slab).solid(),
            "a lens": (tilted & Pos(0, 0, 4) * sphere).solid(),
        }
        for name, solid in along_z.items():
            for where in (Location(), placed):
                with self.subTest(solid=name, placed=where is placed):
                    axis = (where * solid).axis_of_rotation
                    expected = Axis.Z.located(where)
                    self.assertTrue(axis.is_coaxial(expected, allow_opposite=True))

        # a ball turns about every line through its centre
        ball = (placed * tilted).axis_of_rotation
        self.assertAlmostEqual(ball.position, placed.position, 6)

        not_revolved = {
            "a box": Solid.make_box(1, 2, 3),
            "a cylinder with a hole across it": (cylinder - across).solid(),
            "a cylinder with a boss off its axis": (cylinder + boss).solid(),
            "a wedge": Solid.make_wedge(2, 2, 2, 0.5, 0.5, 1.5, 1.5),
            "nothing": Solid(),
        }
        for name, solid in not_revolved.items():
            with self.subTest(solid=name):
                self.assertIsNone(solid.axis_of_rotation)

    def test_interior_point(self):
        ball = Pos(1, 2, 3) * Solid.make_sphere(2)
        self.assertAlmostEqual(ball.interior_point(), ball.center(), 6)

        # the centre of each of these is outside its material
        leg = Pos(0, 0, 0) * Solid.make_box(10, 1, 5)
        box = Solid.make_box(10, 10, 10)
        outside_centre = {
            "a ring": Solid.make_torus(5, 1),
            "an angle": (leg + Solid.make_box(1, 10, 5)).solid(),
            "a hollow box": (box - Pos(1, 1, 1) * Solid.make_box(8, 8, 8)).solid(),
            "a thin shell": (
                box - Pos(0.01, 0.01, 0.01) * Solid.make_box(9.98, 9.98, 9.98)
            ).solid(),
        }
        for name, solid in outside_centre.items():
            with self.subTest(solid=name):
                self.assertFalse(solid.is_inside(solid.center()))
                self.assertTrue(solid.is_inside(solid.interior_point()))

        # half way through the wall, from the largest face
        pipe = (Solid.make_cylinder(5, 20) - Solid.make_cylinder(4, 20)).solid()
        within = pipe.interior_point()
        self.assertAlmostEqual(math.hypot(within.X, within.Y), 4.5, 5)

        with patch.object(Solid, "intersect", return_value=ShapeList()):
            with self.assertRaisesRegex(RuntimeError, "point inside"):
                pipe.interior_point()

    def test_find_intersection_points(self):
        """Deprecated, but to give what it always has until it is removed"""
        with self.assertWarnsRegex(DeprecationWarning, "use intersect"):
            hits = Solid.make_box(2, 2, 2).find_intersection_points(
                Axis((1, 1, 0), (0, 0, -1))
            )
        self.assertEqual(len(hits), 2)
        for hit, expected in zip(
            hits, [((1, 1, 2), (0, 0, 1)), ((1, 1, 0), (0, 0, -1))]
        ):
            for actual, target in zip(hit, expected):
                self.assertAlmostEqual(actual, target, 5)

    def test_an_open_shell_is_refused(self):
        """A shell that is not closed encloses nothing, so there is no solid
        to make from it"""
        box_faces = Solid.make_box(1, 1, 1).faces().sort_by(Axis.Z)
        without_its_top = Shell(box_faces[:5])
        self.assertFalse(without_its_top.is_manifold)
        with self.assertRaisesRegex(ValueError, "not closed"):
            Solid(without_its_top)
        with self.assertRaisesRegex(ValueError, "not closed"):
            Solid(Shell(box_faces[0]))

    def test_extrude(self):
        v = Edge.extrude(Vertex(1, 1, 1), (0, 0, 1))
        self.assertAlmostEqual(v.length, 1, 5)

        e = Face.extrude(Edge.make_line((2, 1), (2, 0)), (0, 0, 1))
        self.assertAlmostEqual(e.area, 1, 5)

        w = Shell.extrude(
            Wire([Edge.make_line((1, 1), (0, 2)), Edge.make_line((1, 1), (1, 0))]),
            (0, 0, 1),
        )
        self.assertAlmostEqual(w.area, 1 + math.sqrt(2), 5)

        f = Solid.extrude(Face.make_rect(1, 1), (0, 0, 1))
        self.assertAlmostEqual(f.volume, 1, 5)

        s = Compound.extrude(
            Shell(
                Solid.make_box(1, 1, 1)
                .locate(Location((-2, 1, 0)))
                .faces()
                .sort_by(Axis((0, 0, 0), (1, 1, 1)))[-2:]
            ),
            (0.1, 0.1, 0.1),
        )
        self.assertAlmostEqual(s.volume, 0.2, 5)

        with self.assertRaises(ValueError):
            Solid.extrude(Solid.make_box(1, 1, 1), (0, 0, 1))

    def test_extrude_taper(self):
        a = 1
        rect = Face.make_rect(a, a)
        flipped = -rect
        for direction in [Vector(0, 0, 2), Vector(0, 0, -2)]:
            for taper in [10, -10]:
                offset_amt = -direction.length * math.tan(math.radians(taper))
                for face in [rect, flipped]:
                    with self.subTest(
                        f"{direction=}, {taper=}, flipped={face==flipped}"
                    ):
                        taper_solid = Solid.extrude_taper(face, direction, taper)
                        # V = 1/3 × h × (a² + b² + ab)
                        h = Vector(direction).length
                        b = a + 2 * offset_amt
                        v = h * (a**2 + b**2 + a * b) / 3
                        self.assertAlmostEqual(taper_solid.volume, v, 5)
                        bbox = taper_solid.bounding_box()
                        size = max(1, b) / 2
                        if direction.Z > 0:
                            self.assertAlmostEqual(bbox.min, (-size, -size, 0), 1)
                            self.assertAlmostEqual(bbox.max, (size, size, h), 1)
                        else:
                            self.assertAlmostEqual(bbox.min, (-size, -size, -h), 1)
                            self.assertAlmostEqual(bbox.max, (size, size, 0), 1)

    def test_extrude_taper_with_hole(self):
        rect_hole = Face.make_rect(1, 1).make_holes([Wire.make_circle(0.25)])
        direction = Vector(0, 0, 0.5)
        taper = 10
        taper_solid = Solid.extrude_taper(rect_hole, direction, taper)
        offset_amt = -direction.length * math.tan(math.radians(taper))
        hole = taper_solid.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1]
        self.assertAlmostEqual(hole.radius, 0.25 - offset_amt, 5)

    def test_extrude_taper_with_hole_flipped(self):
        rect_hole = Face.make_rect(1, 1).make_holes([Wire.make_circle(0.25)])
        direction = Vector(0, 0, 1)
        taper = 10
        taper_solid_t = Solid.extrude_taper(rect_hole, direction, taper, True)
        taper_solid_f = Solid.extrude_taper(rect_hole, direction, taper, False)
        hole_t = taper_solid_t.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1]
        hole_f = taper_solid_f.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1]
        self.assertGreater(hole_t.radius, hole_f.radius)

    def test_extrude_taper_hole_through_wall(self):
        # The hole widens as the walls close in and breaks through them part
        # way up, which the draft builds as an invalid solid
        rect_hole = Face.make_rect(20, 12).make_holes([Wire.make_circle(3)])
        taper_solid = Solid.extrude_taper(rect_hole, (0, 0, 5), 20)
        self.assertTrue(taper_solid.is_valid)
        self.assertAlmostEqual(taper_solid.volume, 687.89, 1)

    def test_extrude_taper_oblique(self):
        rect = Face.make_rect(2, 1)
        rect_hole = rect.make_holes([Wire.make_circle(0.25)])
        o_rect_hole = rect_hole.moved(Location((0, 0, 0), (1, 0.1, 0), 77))
        taper0 = Solid.extrude_taper(rect_hole, (0, 0, 1), 5)
        taper1 = Solid.extrude_taper(o_rect_hole, o_rect_hole.normal_at(), 5)
        self.assertAlmostEqual(taper0.volume, taper1.volume, 5)

    def test_extrude_taper_follows_direction(self):
        # Issues #553, #987: the winding of the profile must not set the direction
        points = [(0, 0), (0, -20), (-10, -21), (-11, 0)]
        for outline in (points, points[::-1]):
            profile = Face(Wire.make_polygon(outline))
            for direction in ((0, 0, 5), (0, 0, -5)):
                with self.subTest(normal=profile.normal_at().Z, direction=direction):
                    box = Solid.extrude_taper(profile, direction, 1).bounding_box()
                    self.assertAlmostEqual(box.max.Z - box.min.Z, 5, 5)
                    self.assertAlmostEqual(box.center().Z, direction[2] / 2, 5)

    def test_extrude_taper_keeps_planar_sides(self):
        tapered = Solid.extrude_taper(Face.make_rect(10, 10), (0, 0, 5), -10)
        self.assertTrue(all(f.geom_type == GeomType.PLANE for f in tapered.faces()))

    def test_extrude_taper_star(self):
        # Issue #568: three thin bars crossing at the origin, widening taper
        bar = Rectangle(100, 1)
        star = (bar + bar.rotate(Axis.Z, 60) + bar.rotate(Axis.Z, 120)).face()
        tapered = Solid.extrude_taper(star, (0, 0, -2), -15)
        self.assertTrue(tapered.is_valid)
        self.assertGreater(tapered.volume, star.area * 2)

    def test_extrude_taper_curved_profile(self):
        # The sides of an ellipse cannot be drafted, so it is lofted
        ellipse = Face(Wire(Edge.make_ellipse(8, 4)))
        tapered = Solid.extrude_taper(ellipse, (0, 0, 5), 10)
        self.assertTrue(tapered.is_valid)
        self.assertLess(tapered.volume, ellipse.area * 5)
        self.assertAlmostEqual(tapered.bounding_box().max.Z, 5, 5)

        holed = ellipse.make_holes([Wire.make_circle(1)])
        tapered_holed = Solid.extrude_taper(holed, (0, 0, 5), 10)
        self.assertTrue(tapered_holed.is_valid)
        self.assertLess(tapered_holed.volume, tapered.volume)

    def test_extrude_taper_draft_falls_back_to_loft(self):
        # A cross with rounded inner corners, as cut for a Phillips recess,
        # cannot be drafted at this angle but can be lofted
        cross = (Rectangle(5.3, 5.3 / 6) + Rectangle(5.3 / 6, 5.3)).face()
        inner = ShapeList(cross.vertices()).sort_by_distance((0, 0, 0))[:4]
        recess = cross.fillet_2d(5.3 / 3, inner)
        tapered = Solid.extrude_taper(recess, (0, 0, -3.27), 20)
        self.assertTrue(tapered.is_valid)
        self.assertAlmostEqual(tapered.bounding_box().min.Z, -3.27, 5)

    def test_extrude_taper_collapsing_profile(self):
        # Issue #567: a 15 degree taper over 2 closes up the 1 wide arms
        cross = (Rectangle(10, 1) + Rectangle(1, 10)).face()
        self.assertTrue(Solid.extrude_taper(cross, (0, 0, 2), 10).is_valid)
        with self.assertRaisesRegex(RuntimeError, "may collapse the profile"):
            Solid.extrude_taper(cross, (0, 0, 2), 15)

    def test_extrude_linear_with_rotation(self):
        # Face
        base = Face.make_rect(1, 1)
        twist = Solid.extrude_linear_with_rotation(
            base, center=(0, 0, 0), normal=(0, 0, 1), angle=45
        )
        self.assertAlmostEqual(twist.volume, 1, 5)
        top = twist.faces().sort_by(Axis.Z)[-1].rotate(Axis.Z, 45)
        bottom = twist.faces().sort_by(Axis.Z)[0]
        intersect = top.translate((0, 0, -1)).intersect(bottom)
        area = sum(f.area for f in intersect.faces())
        self.assertAlmostEqual(area, 1, 5)
        # Wire
        base = Wire.make_rect(1, 1)
        twist = Solid.extrude_linear_with_rotation(
            base, center=(0, 0, 0), normal=(0, 0, 1), angle=45
        )
        self.assertAlmostEqual(twist.volume, 1, 5)
        top = twist.faces().sort_by(Axis.Z)[-1].rotate(Axis.Z, 45)
        bottom = twist.faces().sort_by(Axis.Z)[0]
        intersect = top.translate((0, 0, -1)).intersect(bottom)
        area = sum(f.area for f in intersect.faces())
        self.assertAlmostEqual(area, 1, 5)

    def test_make_loft_is_deprecated(self):
        """Solid.make_loft still works, as Solid.loft, but warns."""
        sections = [Wire.make_rect(2, 2), Wire.make_circle(1, Plane((0, 0, 1)))]
        with self.assertWarnsRegex(DeprecationWarning, "use Solid.loft"):
            old = Solid.make_loft(sections)
        self.assertIsInstance(old, Solid)
        self.assertAlmostEqual(old.volume, Solid.loft(sections).volume, 5)

    def test_loft(self):
        loft = Solid.loft([Wire.make_rect(2, 2), Wire.make_circle(1, Plane((0, 0, 1)))])
        self.assertAlmostEqual(loft.volume, (4 + math.pi) / 2, 1)

        with self.assertRaises(ValueError):
            Solid.loft([Wire.make_rect(1, 1)])

    def test_loft_with_vertices(self):
        loft = Solid.loft(
            [Vertex(0, 0, -1), Wire.make_rect(1, 1.5), Vertex(0, 0, 1)], True
        )
        self.assertAlmostEqual(loft.volume, 1, 5)

        with self.assertRaises(ValueError):
            Solid.loft([Wire.make_rect(1, 1), Vertex(0, 0, 1), Wire.make_rect(1, 1)])

        with self.assertRaises(ValueError):
            Solid.loft([Vertex(0, 0, 1), Vertex(0, 0, 2)])

        with self.assertRaises(ValueError):
            Solid.loft(
                [
                    Vertex(0, 0, 1),
                    Wire.make_rect(1, 1),
                    Vertex(0, 0, 2),
                    Vertex(0, 0, 3),
                ]
            )

        # two vertices, but not one at each end of the list
        with self.assertRaisesRegex(ValueError, "beginning and end of the list"):
            Solid.loft([Vertex(0, 0, 1), Vertex(0, 0, 2), Wire.make_rect(1, 1)])

    def test_extrude_until(self):
        square = Face.make_rect(1, 1)
        box = Solid.make_box(4, 4, 1, Plane((-2, -2, 3)))
        extrusion = Solid.extrude_until(square, box, (0, 0, 1), Until.LAST)
        self.assertAlmostEqual(extrusion.volume, 4, 5)

        square = Face.make_rect(1, 1)
        box = Solid.make_box(4, 4, 1, Plane((-2, -2, -3)))
        extrusion = Solid.extrude_until(square, box, (0, 0, 1), Until.PREVIOUS)
        self.assertAlmostEqual(extrusion.volume, 2, 5)

    def test_sweep(self):
        path = Edge.make_spline([(0, 0), (3, 5), (7, -2)])
        section = Wire.make_circle(1, Plane(path @ 0, z_dir=path % 0))
        area = Face(section).area
        swept = Solid.sweep(section, path)
        self.assertAlmostEqual(swept.volume, path.length * area, 0)

    def test_hollow_sweep(self):
        path = Edge.make_line((0, 0, 0), (0, 0, 5))
        section = (Rectangle(1, 1) - Rectangle(0.1, 0.1)).faces()[0]
        swept = Solid.sweep(section, path)
        self.assertAlmostEqual(swept.volume, 5 * (1 - 0.1**2), 5)

    def test_sweep_multi(self):
        f0 = Face.make_rect(1, 1)
        f1 = Pos(X=10) * Circle(1).face()
        path = Spline((0, 0), (10, 0), tangents=((0, 0, 1), (0, 0, -1)))
        guide = Edge.make_line((0, 1), (10, 1))
        swept = Solid.sweep_multi([f0, f1], path, guide=guide)
        self.assertAlmostEqual(swept.volume, 23.775, 2)

        path = Spline((0, 0), (10, 0), tangents=((0, 0, 1), (1, 0, 0)))
        swept = Solid.sweep_multi([f0, f1], path, normal=Vector(5, 0, 1))
        self.assertAlmostEqual(swept.volume, 20.75, 2)

    def test_sweep_binormal(self):
        # Along a path that lies flat, a section that stays upright is the
        # section that follows the path: a quarter of a torus
        path = Edge.make_circle(10, start_angle=0, end_angle=90)
        section = (path ^ 0) * Circle(1).face()
        quarter_torus = math.pi * 1**2 * path.length
        swept = Solid.sweep(section, path, binormal=(0, 0, 1))
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(swept.volume, quarter_torus, 5)
        through = Solid.sweep_multi(
            [section, (path ^ 1) * Circle(1).face()], path, binormal=(0, 0, 1)
        )
        self.assertAlmostEqual(through.volume, quarter_torus, 5)

    def test_sweep_deprecated_parameters(self):
        # Until v1.0.0 is_frenet and mode do what they did, with a warning
        path = Edge.make_helix(10, 25, 10)
        ends = [
            (path ^ 0) * Rectangle(6, 1).face(),
            (path ^ 1) * Rectangle(6, 1).face(),
        ]
        level = Solid.sweep(ends[0], path, frame=SweepFrame.FRENET).bounding_box().size
        rolled = Solid.sweep(ends[0], path).bounding_box().size
        self.assertGreater((level - rolled).length, 1)
        with self.assertWarnsRegex(DeprecationWarning, "frame=SweepFrame.FRENET"):
            swept = Solid.sweep(ends[0], path, is_frenet=True)
        self.assertLess((swept.bounding_box().size - level).length, 1e-5)
        with self.assertWarnsRegex(DeprecationWarning, "frame=SweepFrame.FRENET"):
            swept = Solid.sweep_multi(ends, path, is_frenet=True)
        self.assertLess((swept.bounding_box().size - level).length, 1e-5)

        # a direction given as mode was the normal: every slice is the section
        jog = Edge.make_spline([(0, 0), (20, 8)], tangents=[(1, 0), (1, 0)])
        square = Plane.YZ * Rectangle(2, 2).face()
        with self.assertWarnsRegex(DeprecationWarning, "mode is deprecated"):
            swept = Solid.sweep(square, jog, mode=Vector(1, 0, 0))
        self.assertAlmostEqual(swept.volume, 2 * 2 * 20, 5)

        # and a curve given as mode was the guide: a quarter turn of twist
        axis = Edge.make_bezier((0, 0, 0), (0, 0, 40))
        quarter_turn = Edge.make_helix(160, 40, 5)
        with self.assertWarnsRegex(DeprecationWarning, "mode is deprecated"):
            swept = Solid.sweep(Rectangle(6, 3).face(), axis, mode=quarter_turn)
        top = swept.faces().sort_by(Axis.Z)[-1].bounding_box().size
        self.assertAlmostEqual(top.X, 3, 3)
        self.assertAlmostEqual(top.Y, 6, 3)

    def test_sweep_tolerance(self):
        # A circle swept along a helix encloses its area times the path length
        path = Edge.make_helix(5, 20, 10)
        section = (path ^ 0) * Circle(1).face()
        exact = math.pi * path.length

        swept = Solid.sweep(section, path, frame=SweepFrame.FRENET)
        loose = Solid.sweep(section, path, frame=SweepFrame.FRENET, tolerance=1e-2)
        self.assertAlmostEqual(swept.volume, exact, 5)
        self.assertGreater(abs(loose.volume - exact), 1e-3)

        sections = [section, (path ^ 1) * Circle(1).face()]
        swept = Solid.sweep_multi(sections, path, frame=SweepFrame.FRENET)
        loose = Solid.sweep_multi(
            sections, path, frame=SweepFrame.FRENET, tolerance=1e-2
        )
        self.assertAlmostEqual(swept.volume, exact, 5)
        self.assertGreater(abs(loose.volume - exact), 1e-3)

    def test_extrude_linear_with_rotation_tolerance(self):
        # Twisting a section about its centre leaves the volume unchanged
        square = Rectangle(2, 2).face()
        twist = Solid.extrude_linear_with_rotation(square, (0, 0, 0), (0, 0, 10), 90)
        loose = Solid.extrude_linear_with_rotation(
            square, (0, 0, 0), (0, 0, 10), 90, tolerance=1e-2
        )
        self.assertAlmostEqual(twist.volume, 40, 5)
        self.assertGreater(abs(loose.volume - 40), 1e-3)

    def test_sweep_solid(self):
        ball = Solid.make_sphere(3).volume
        box = Pos(-1, -1, -1) * Solid.make_box(2, 2, 2)
        line = Edge.make_line((0, 0, 0), (10, 0, 0))
        arc = Edge.make_tangent_arc((10, 0, 0), (1, 0, 0), (20, 10, 0))
        helix = Edge.make_helix(1.5, 10, 3)
        oval = Solid.extrude(Face(Wire([Edge.make_ellipse(3, 2)])), (0, 0, 2))
        cases = {
            # a sphere sweeps out a tube closed by its two halves, on any path
            "sphere on a line and arc": (
                Solid.make_sphere(3),
                Wire([line, arc]),
                ball + math.pi * 3**2 * (line.length + arc.length),
            ),
            # the sides of an aligned box are parallel to the travel
            "box on a line": (box, line, 8 + 4 * line.length),
            # a turned box has a six sided silhouette that isn't flat
            "turned box on a line": (
                Rot(0, 0, 45) * box,
                line,
                8 + 2 * math.sqrt(8) * line.length,
            ),
            # the silhouette of a cone starts at its apex
            "cone, on its side, on a line": (
                Solid.make_cone(2, 0, 4),
                line,
                math.pi * 2**2 * 4 / 3 + 2 * 4 * line.length,
            ),
            # the section rolls as it follows a helix
            "box on a helix": (
                helix.location_at(0) * Pos(-0.5, -0.5, -0.5) * Solid.make_box(1, 1, 1),
                helix,
                1 + helix.length,
            ),
            # the edges of the box sweep planes and cylinders round the arc
            "box on a line and arc": (
                box,
                Wire([line, arc]),
                8 + 4 * (line.length + arc.length),
            ),
            # rolled about the path, they sweep neither
            "rolled box on a line and arc": (
                Rot(20, 0, 0) * box,
                Wire([line, arc]),
                8 + 4 * (line.length + arc.length),
            ),
            # a break in the curve of the path that is no corner
            "sphere on a path with a knot": (
                Solid.make_sphere(3),
                Edge.make_bspline(
                    [(0, 0, 0), (5, 0, 0), (10, 0, 0)], [0, 0, 1, 2, 2], 1
                ),
                ball + math.pi * 3**2 * 10,
            ),
            # each half of the sphere lies beside the silhouette almost all over
            "sphere leaning a degree from the path": (
                Rot(1, 0, 0) * Solid.make_sphere(3),
                line,
                ball + math.pi * 3**2 * line.length,
            ),
            # along a straight path a solid can have a hole through it
            "torus, seen through its hole, on a line": (
                Rot(0, 90, 0) * Solid.make_torus(3, 1),
                line,
                2 * math.pi**2 * 3 + math.pi * (4**2 - 2**2) * line.length,
            ),
            # the silhouette of an oval is neither lines nor arcs
            "oval on a line and arc": (
                oval,
                Wire([line, arc]),
                oval.volume + 4 * 2 * (line.length + arc.length),
            ),
        }
        for name, (solid, path, volume) in cases.items():
            with self.subTest(name):
                swept = Solid.sweep(solid, path)
                self.assertTrue(swept.is_valid)
                self.assertAlmostEqual(swept.volume, volume, 2)

        # seen through its hole a torus has two silhouettes, which only a
        # straight path can take
        bend = Wire([line, arc])
        with self.assertRaisesRegex(ValueError, "one closed loop, found 2"):
            Solid.sweep(Rot(0, 90, 0) * Solid.make_torus(3, 1), bend)

        # a reversed wire is followed from where it starts all the same
        reversed_bend = Wire(TopoDS.Wire(bend.wrapped.Reversed()))
        self.assertLess(
            abs(
                Solid.sweep(box, reversed_bend).center()
                - Solid.sweep(box, bend).center()
            ),
            1e-6,
        )

        # a box would have to turn on the spot at a corner
        corner = Wire.make_polygon([(0, 0, 0), (10, 0, 0), (10, 10, 0)], close=False)
        with self.assertRaisesRegex(ValueError, r"corner at \(10, 0, 0\)"):
            Solid.sweep(box, corner)

        # the arguments that shape the sweep of a cross section don't apply
        with self.assertRaises(ValueError):
            Solid.sweep(box, line, is_frenet=True)

    def test_sweep_solid_is_whole(self):
        # The faces split along the silhouette are put back together. Left in
        # pieces, the halves of the sphere made a cut with the result invalid
        line = Edge.make_line((0, 0, 0), (10, 0, 0))
        swept = Solid.sweep(Solid.make_sphere(3), line)
        self.assertEqual(len(swept.faces()), 3)
        block = Pos(5, 0, 0) * Solid.make_box(20, 10, 10, Plane((-10, -5, -5)))
        cut = block - swept
        self.assertTrue(cut.is_valid)
        self.assertAlmostEqual(cut.volume, block.volume - swept.volume, 5)

    def test_sweep_solid_ahead_of_the_path(self):
        # The end of a cylinder lying along the path is a circle behind the
        # start of the path. Along an arc the kernel sweeps that circle into a
        # torus, which it isn't: the faces missed the ends, or met them round a
        # solid of the wrong volume
        radius, length = 1.5, 4
        pill = Pos(-length / 2, 0, 0) * Rot(0, 90, 0) * Solid.make_cylinder(1.5, 4)
        line = Edge.make_line((0, 0, 0), (30, 0, 0))
        turn = Edge.make_tangent_arc((30, 0, 0), (1, 0, 0), (30, 16, 0))
        back = Edge.make_line((30, 16, 0), (0, 16, 0))
        arc = Edge.make_tangent_arc((0, 0, 0), (1, 0, 0), (20, 20, 0))
        for name, path in (("arc", arc), ("hairpin", Wire([line, turn, back]))):
            with self.subTest(name):
                swept = Solid.sweep(pill, path)
                self.assertTrue(swept.is_valid)
                self.assertAlmostEqual(
                    swept.volume, math.pi * radius**2 * (length + path.length), 1
                )
        # only round the turn is the result not made of cylinders
        self.assertEqual(len(swept.faces().filter_by(GeomType.CYLINDER)), 2)
        self.assertEqual(len(swept.faces().filter_by(GeomType.BSPLINE)), 1)

        # faces that don't close are swept again with every arc as a B-spline
        with patch(
            "build123d.topology.solid_sweep._rim_true_on_arc", return_value=True
        ) as trusted:
            swept = Solid.sweep(pill, arc)
        trusted.assert_called()
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(
            swept.volume, math.pi * radius**2 * (length + arc.length), 1
        )

    def test_sweep_solid_round_corners(self):
        # A solid of revolution about the axis of a corner turns there without
        # sweeping anything, as a cutter does on a path square to its axis.
        # Each is made from its half section, in the XZ plane.
        def turned(*edges):
            half = Face(Wire(edges))
            return Solid.revolve(half, 360, Axis.Z), half.area

        def lines(*points):
            return [
                Edge.make_line((start[0], 0, start[1]), (end[0], 0, end[1]))
                for start, end in zip(points, points[1:])
            ]

        def arc(*points):
            return Edge.make_three_point_arc(*((x, 0, z) for x, z in points))

        side = lines((1.5, 6), (0, 6), (0, 0))
        root = math.sqrt
        cutters = {
            "flat": (Solid.make_cylinder(1.5, 6), 9),
            "ball end": turned(
                arc((0, 0), (1.5 * root(0.5), 1.5 - 1.5 * root(0.5)), (1.5, 1.5)),
                *lines((1.5, 1.5), (1.5, 6)),
                *side,
            ),
            "vee": turned(*lines((0, 0), (1.5, 1.5), (1.5, 6)), *side),
            "bull nose": turned(
                *lines((0, 0), (1, 0)),
                arc((1, 0), (1 + 0.5 * root(0.5), 0.5 - 0.5 * root(0.5)), (1.5, 0.5)),
                *lines((1.5, 0.5), (1.5, 6)),
                *side,
            ),
            "curved": turned(
                Edge.make_spline([(0, 0, 0), (1.2, 0, 2), (1.5, 0, 6)]), *side
            ),
            "dome": turned(
                arc((1.5, 0), (1.5 * root(0.5), 1.5 * root(0.5)), (0, 1.5)),
                *lines((0, 1.5), (0, 0), (1.5, 0)),
            ),
            "lens": turned(
                arc((0, 1), (1, root(3) - 1), (root(3), 0)),
                arc((root(3), 0), (1, 1 - root(3)), (0, -1)),
                *lines((0, -1), (0, 1)),
            ),
            "ball": (Solid.make_sphere(1.5), math.pi * 1.5**2 / 2),
        }
        # At each height the cutter covers the ground within its radius of
        # the path, an area that is quadratic in the radius. Summed over the
        # height, the radius gives the half section and its square the volume.
        # At a corner turning through an angle the two passes overlap inside
        # it and the cutter rounds the outside of it.
        ell = Wire.make_polygon([(0, 0), (10, 0), (10, 8)], close=False)
        rectangle = Wire.make_polygon([(0, 0), (12, 0), (12, 8), (0, 8)], close=True)
        # a curve given as six short lines, each turning 15 degrees
        step = math.radians(15)
        chords = Wire.make_polygon(
            [(20 * math.sin(k * step), 20 - 20 * math.cos(k * step)) for k in range(7)],
            close=False,
        )
        slight = math.pi + 5 * (step / 2 - math.tan(step / 2))
        for name, (cutter, half) in cutters.items():
            squared = cutter.volume / math.pi
            for path_name, path, volume in (
                ("L", ell, 36 * half + (1.25 * math.pi - 1) * squared),
                ("rectangle", rectangle, 80 * half + (math.pi - 4) * squared),
                ("chords", chords, 2 * chords.length * half + slight * squared),
            ):
                with self.subTest(cutter=name, path=path_name):
                    swept = Solid.sweep(cutter, path)
                    self.assertTrue(swept.is_valid)
                    self.assertAlmostEqual(swept.volume, volume, 3)

        # a closed path that starts part way along a side sweeps the same
        flat, half = cutters["flat"]
        midway = Wire.make_polygon(
            [(4, 0), (12, 0), (12, 8), (0, 8), (0, 0)], close=True
        )
        swept = Solid.sweep(Pos(4, 0, 0) * flat, midway)
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(
            swept.volume, 80 * half + (math.pi - 4) * flat.volume / math.pi, 3
        )

    def test_sweep_solid_round_a_closed_path(self):
        # Round a closed path the solid ends where it started, so the swept
        # faces close on themselves and there is nothing at either end
        circle = Pos(0, 15, 0) * Edge.make_circle(15, start_angle=270, end_angle=630)
        swept = Solid.sweep(Solid.make_sphere(3), circle)
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(swept.volume, 2 * math.pi**2 * 15 * 3**2, 3)
        # one face of a torus, with the edges a boolean needs to find it
        self.assertEqual(len(swept.faces()), 1)
        self.assertGreater(len(swept.edges()), 0)
        stock = Pos(-20, -5, -5) * Solid.make_box(40, 40, 10)
        self.assertAlmostEqual((stock - swept).volume, stock.volume - swept.volume, 3)

        # a cutter round a slot, from one of its sides and from one of its ends
        slot = [
            Edge.make_line((0, 0, 0), (20, 0, 0)),
            Edge.make_tangent_arc((20, 0, 0), (1, 0, 0), (20, 10, 0)),
            Edge.make_line((20, 10, 0), (0, 10, 0)),
            Edge.make_tangent_arc((0, 10, 0), (-1, 0, 0), (0, 0, 0)),
        ]
        for name, edges in (("from a side", slot), ("from an end", slot[::-1])):
            with self.subTest(name):
                path = Wire(edges)
                cutter = Pos(*(path @ 0)) * Solid.make_cylinder(1.5, 6)
                swept = Solid.sweep(cutter, path)
                self.assertTrue(swept.is_valid)
                self.assertAlmostEqual(swept.volume, 3 * path.length * 6, 3)
                # the top and bottom, two sides and two ends, inside and out
                self.assertEqual(len(swept.faces()), 10)
                self.assertEqual(len(swept.faces().filter_by(GeomType.CYLINDER)), 4)

        # a solid that does not hold its own centre: an angle section
        angle = (Rectangle(4, 4) - Pos(0.5, 0.5) * Rectangle(3, 3)).face()
        slab = Plane.YZ * Solid.extrude(angle, (0, 0, 0.2))
        self.assertFalse(slab.is_inside(slab.center()))
        ring = Pos(0, 20, 0) * Edge.make_circle(20, start_angle=270, end_angle=630)
        swept = Solid.sweep(slab, ring)
        self.assertTrue(swept.is_valid)
        about = 20 - (Plane.YZ * angle).center().Y
        self.assertAlmostEqual(swept.volume, angle.area * 2 * math.pi * about, delta=1)

    def test_sweep_solid_cleans_unless_told_not_to(self):
        # the faces of the solid that were split are put back together
        ball, line = Solid.make_sphere(1), Edge.make_line((0, 0, 0), (5, 0, 0))
        self.assertEqual(len(Solid.sweep(ball, line).faces()), 3)
        with SkipClean():
            self.assertGreater(len(Solid.sweep(ball, line).faces()), 3)

    def test_sweep_solid_that_hides_itself(self):
        # seen askew, one arm of a C hides part of the other
        cee = Solid.extrude(
            (Rectangle(4, 4) - Pos(1, 0) * Rectangle(3, 2)).face(), (0, 0, 2)
        )
        travel = Vector(6, 5, 4)
        swept = Solid.sweep(cee, Edge.make_line((0, 0, 0), travel))
        self.assertTrue(swept.is_valid)
        # every line along the path enters the C through a face that looks
        # backward, so those faces extruded, with the C at the end, fill the sweep
        backward = [face for face in cee.faces() if face.normal_at().dot(travel) < 0]
        filled = (Pos(*travel) * cee).fuse(
            *[Solid.extrude(face, travel) for face in backward]
        )
        self.assertAlmostEqual(swept.volume, filled.volume, 4)
        self.assertAlmostEqual(swept.volume, 166.72, 4)

        # the shadow of a straight edge on a curved face
        hook = Solid.extrude((Circle(2) - Pos(1, 0) * Circle(1.3)).face(), (0, 0, 2))
        swept = Solid.sweep(hook, Edge.make_line((0, 0, 0), travel))
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(swept.volume, 116.651, delta=0.01)

        # only along a straight path
        with self.assertRaisesRegex(ValueError, "hides another"):
            Solid.sweep(cee, Edge.make_spline([(0, 0, 0), (6, 5, 4), (12, 5, 2)]))

    def test_sweep_solid_refuses_what_it_cannot_build(self):
        ball = Solid.make_sphere(3)
        line = Edge.make_line((0, 0, 0), (10, 0, 0))
        arc = Edge.make_tangent_arc((0, 0, 0), (1, 0, 0), (20, 10, 0))
        ell = Wire.make_polygon([(0, 0, 0), (10, 0, 0), (10, 8, 0)], close=False)
        cutter = Solid.make_cylinder(1.5, 6)
        taper = Solid.make_loft(
            [Wire.make_rect(4, 4), Wire.make_circle(1, Plane.XY.offset(4))]
        )
        coils = Pos(-20, 0, 0) * Edge.make_helix(4, 12, 20)
        refused = {
            "a Part": (Box(2, 2, 2), line, ValueError, "not a Box holding one"),
            "a path that is a Face": (
                ball,
                Face.make_rect(2, 2),
                TypeError,
                "an Edge or a Wire",
            ),
            "a path with no length": (
                ball,
                Edge.make_line((0, 0, 0), (1e-9, 0, 0)),
                ValueError,
                "no length",
            ),
            # at a corner only a solid of revolution about its axis can turn
            "a corner and a tapered solid": (
                taper,
                ell,
                ValueError,
                r"corner at \(10, 0, 0\).*not a solid of revolution",
            ),
            "a corner and a cutter with a hole across it": (
                cutter - Pos(-2, 0, 3) * Rot(0, 90, 0) * Solid.make_cylinder(0.5, 4),
                ell,
                ValueError,
                "not a solid of revolution",
            ),
            "a corner and a ball beside the path": (
                Pos(0, 1, 0) * ball,
                ell,
                ValueError,
                "the axis of this one is not there",
            ),
            # the cutter would have to lean to follow the path up
            "a corner where the path leaves the plane": (
                cutter,
                Wire.make_polygon([(0, 0, 0), (10, 0, 0), (10, 8, 3)], close=False),
                ValueError,
                "the axis of this one is not there",
            ),
            # a torus lying flat stands on the path, and is cut in two rings
            "a solid with a hole through it": (
                Solid.make_torus(3, 1),
                arc,
                ValueError,
                "one closed loop, and a solid with a hole through it",
            ),
            # the foot of a tapered side runs along the path
            "an edge along the path": (taper, arc, ValueError, "lies along the path"),
        }
        for name, (solid, path, error, message) in refused.items():
            with self.subTest(name):
                with self.assertRaisesRegex(error, message):
                    Solid.sweep(solid, path)

        # a ball 2 across follows a helix with its coils 4 apart
        small = Solid.make_sphere(1)
        swept = Solid.sweep(small, coils)
        self.assertTrue(swept.is_valid)
        self.assertAlmostEqual(
            swept.volume, small.volume + math.pi * coils.length, delta=0.5
        )

        # where the kernel fails to sweep, or sweeps faces that don't close
        with patch(
            "build123d.topology.solid_sweep.BRepOffsetAPI_MakePipeShell"
        ) as builder:
            builder.return_value.IsDone.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Unable to sweep"):
                Solid.sweep(ball, arc)
            builder.return_value.Build.side_effect = StdFail_NotDone
            with self.assertRaisesRegex(RuntimeError, "Unable to sweep"):
                Solid.sweep(ball, arc)
        with patch("build123d.topology.three_d.sweep_solid_rim", return_value=[]):
            with self.assertRaisesRegex(RuntimeError, "do not close"):
                Solid.sweep(ball, arc)

    def test_sweep_refuses_a_degenerate_profile(self):
        # The boundary of a sphere or cone face has an edge collapsed to a point,
        # which crashes or hangs the kernel's sweep
        path = Edge.make_circle(30, start_angle=0, end_angle=90)
        sphere_face = Solid.make_sphere(3).faces()[0]
        cone_face = Solid.make_cone(3, 0, 5).faces().filter_by(GeomType.CONE)[0]
        for face in (sphere_face, cone_face):
            with self.subTest(face.geom_type):
                with self.assertRaisesRegex(ValueError, "degenerate edge"):
                    Solid.sweep(face, path)
                with self.assertRaisesRegex(ValueError, "degenerate edge"):
                    Solid.sweep(face.outer_wire(), path)
                with self.assertRaisesRegex(ValueError, "degenerate edge"):
                    Solid.sweep_multi([face, Pos(0, 30, 0) * face], path)
                with self.assertRaisesRegex(ValueError, "degenerate edge"):
                    Solid.extrude_linear_with_rotation(face, (0, 0, 0), (0, 0, 10), 90)

    def test_sweep_warns_when_invalid(self):
        # The kernel reports success for a sweep that folds over itself
        path = Wire.make_polygon([(0, 20), (20, 20), (20, 0)], close=False)
        section = Plane(origin=(0, 20, 0), z_dir=(1, 0, 0)) * Face.make_rect(10, 10)
        with self.assertWarnsRegex(UserWarning, "sweep created an invalid solid"):
            folded = Solid.sweep(section, path)
        self.assertFalse(folded.is_valid)

        arc = Edge.make_circle(5, start_angle=0, end_angle=180)
        profiles = [
            Plane(origin=arc @ u, z_dir=arc % u) * Face.make_rect(30, 30)
            for u in (0, 1)
        ]
        with self.assertWarnsRegex(UserWarning, "sweep_multi created an invalid"):
            Solid.sweep_multi(profiles, arc)

    def test_constructor(self):
        with self.assertRaises(TypeError):
            Solid(foo="bar")

    def test_offset_3d(self):
        with self.assertRaises(ValueError):
            Solid.make_box(1, 1, 1).offset_3d(None, 0.1, kind=Kind.TANGENT)

    def test_revolve(self):
        r = Solid.revolve(
            Face.make_rect(1, 1, Plane((10, 0, 0))).wire(), 180, axis=Axis.Y
        )
        self.assertEqual(len(r.faces()), 6)

    def test_from_bounding_box(self):
        cyl = Solid.make_cylinder(0.001, 10).locate(Location(Plane.isometric))
        cyl2 = Solid.make_cylinder(1, 10).locate(Location(Plane.isometric))

        rbb = Solid.from_bounding_box(cyl.bounding_box())
        obb = Solid.from_bounding_box(cyl.oriented_bounding_box())
        obb2 = Solid.from_bounding_box(cyl2.oriented_bounding_box())

        self.assertAlmostEqual(rbb.volume, (10**3) * (3**0.5) / 9, 0)
        self.assertTrue(rbb.volume > obb.volume)
        self.assertAlmostEqual(obb2.volume, 40, 4)

    def test_without_holes(self):
        box = Pos(-5, -5, 0) * Solid.make_box(10, 10, 4)
        drill = Pos(0, 0, -1) * Solid.make_cylinder(1, 10)
        tube = Pos(0, 0, 4) * Solid.make_cylinder(2, 3) - drill
        shaft = Solid.make_cylinder(3, 10)
        across = (
            Pos(0, 0, 5) * Rot(90, 0, 0) * Pos(0, 0, -10) * Solid.make_cylinder(1, 20)
        )
        boss = box + Pos(0, 0, 4) * Solid.make_cylinder(2, 3)
        foot = boss.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[0]
        rounded = boss.fillet(0.5, [foot])
        pocket = Pos(0, 0, 3) * Solid.make_cylinder(3, 5)
        post = Pos(0, 0, 3) * Solid.make_cylinder(1, 3)
        cases = {
            "through hole": (box - drill, 400),
            "blind hole": (box - Pos(0, 0, 2) * drill, 400),
            "void": (box - Pos(-1, -1, 1) * Solid.make_box(2, 2, 2), 400),
            # what stands on a face is kept, and the hole in it filled
            "tube standing on a face": (box + tube, 400 + math.pi * 4 * 3),
            "boss with a filleted foot": (rounded, rounded.volume),
            "post taller than its pocket": (box - pocket + post, 400 + math.pi * 2),
            "hole through a curved face": (shaft - across, math.pi * 90),
        }
        for name, (holed, volume) in cases.items():
            with self.subTest(name):
                holed.label = name
                filled = holed.without_holes()
                self.assertTrue(filled.is_valid)
                self.assertEqual(len(filled.shells()), 1)
                self.assertAlmostEqual(filled.volume, volume, 5)
                self.assertEqual(filled.label, name)

        # A notch cuts through an edge: no face has a hole in it
        notched = box - Pos(4, -1, -1) * Solid.make_box(4, 2, 10)
        self.assertIs(notched.without_holes(), notched)

        # One end of the hole opens on the seam of the shaft
        with self.assertRaisesRegex(ValueError, "do not close"):
            (shaft - Rot(0, 0, 90) * across).without_holes()
        with self.assertRaisesRegex(ValueError, "empty"):
            Solid().without_holes()


class TestOffsetOrientation(unittest.TestCase):
    """An outward offset with openings comes back as a forward solid.

    OCCT returns it with inward faces under a REVERSED flag, which volume and
    validity checks accept but the fillet builder does not.
    """

    def test_offset_cup_can_be_filleted(self):
        cone = Solid.make_cone(22.5, 33.75, 40)
        cup = cone.offset_3d(
            cone.faces().sort_by(Axis.Z)[-1:], 3, kind=Kind.INTERSECTION
        )
        self.assertEqual(cup.wrapped.Orientation(), TopAbs_Orientation.TopAbs_FORWARD)
        self.assertGreater(cup.volume, 0)
        rim = cup.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[0]
        rounded = cup.fillet(1, [rim])
        self.assertTrue(rounded.is_valid)
        self.assertAlmostEqual(rounded.volume, cup.volume, delta=cup.volume / 100)
        self.assertLess(rounded.volume, cup.volume)

    def test_offset_box_both_ways_and_kinds(self):
        box = Solid.make_box(30, 20, 10)
        top = box.faces().sort_by(Axis.Z)[-1:]
        for amount in (2, -2):
            for kind in (Kind.ARC, Kind.INTERSECTION):
                with self.subTest(amount=amount, kind=kind):
                    shelled = box.offset_3d(top, amount, kind=kind)
                    self.assertEqual(
                        shelled.wrapped.Orientation(), TopAbs_Orientation.TopAbs_FORWARD
                    )
                    self.assertGreater(shelled.volume, 0)
                    # the sharp edges around the opening fillet on every variant
                    rim = shelled.edges().filter_by(GeomType.LINE).group_by(Axis.Z)[-1]
                    rounded = shelled.fillet(0.5, rim)
                    self.assertTrue(rounded.is_valid)
                    self.assertLess(rounded.volume, shelled.volume)


class TestSolidThicken(unittest.TestCase):
    def test_offset_failure(self):
        offset_builder = MagicMock()
        offset_builder.Shape.side_effect = StdFail_NotDone("not done")
        with patch(
            "build123d.topology.three_d.BRepOffset_MakeOffset",
            return_value=offset_builder,
        ):
            with self.assertRaisesRegex(RuntimeError, "Error applying thicken"):
                Solid.thicken(Face.make_rect(1, 1), 1)

    def test_offset_failure_gives_the_kernel_reason(self):
        # A degree 1 surface with a ridge along it, which the kernel refuses
        # to offset, and a distance of zero
        points = [
            [Vector(x, y, 3 if y == 5 else 2) for y in (0, 5, 10)] for x in (0, 5, 10)
        ]
        creased = Face.make_surface_from_array_of_points(points, min_deg=1, max_deg=1)
        with self.assertRaisesRegex(RuntimeError, "crease.*BRepOffset_C0Geometry"):
            Solid.thicken(creased, 0.5)
        with self.assertRaisesRegex(ValueError, "crease.*BRepOffset_C0Geometry"):
            creased.offset(0.5)
        with self.assertRaisesRegex(RuntimeError, "crease.*BRepOffset_C0Geometry"):
            Solid.extrude(creased, (0, 0, -2)).offset_3d([], 0.5)
        with self.assertRaisesRegex(RuntimeError, "zero.*BRepOffset_NullOffset"):
            Solid.make_box(1, 1, 1).offset_3d([], 0)

    def test_null_kernel_result_raises(self):
        # Issue #1516: the kernel can report success and return a null shape,
        # on which any method segfaults; each offset path raises instead
        builder = MagicMock()
        builder.Shape.return_value = TopoDS_Shape()
        box = Solid.make_box(1, 1, 1)
        with patch(
            "build123d.topology.three_d.BRepOffsetAPI_MakeThickSolid",
            return_value=builder,
        ):
            with self.assertRaisesRegex(RuntimeError, "offset Error"):
                box.offset_3d([], -0.1)
            with self.assertRaisesRegex(RuntimeError, "hollow Error"):
                box.hollow([], -0.1)
        with patch(
            "build123d.topology.three_d.BRepOffset_MakeOffset",
            return_value=builder,
        ):
            with self.assertRaisesRegex(RuntimeError, "Error applying thicken"):
                Solid.thicken(Face.make_rect(1, 1), 1)

    def test_unshelled_thick_solid_raises(self):
        # Issue #1624: shelling a tapered rounded extrusion past where the
        # inner corner radius collapses causes OCCT to return an unshelled
        # solid with IsDone() instead of failing
        rect = Wire.make_rect(40, 30)
        rounded = Face(rect.fillet_2d(3.2, rect.vertices()))
        tapered = Solid.extrude_taper(rounded, (0, 0, 80), 1.0)
        opening = tapered.faces().sort_by(Axis.Z)[:1]
        for kind in (Kind.ARC, Kind.INTERSECTION):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(RuntimeError, "offset Error"):
                    tapered.offset_3d(opening, -2.0, kind=kind)
                with self.assertRaisesRegex(RuntimeError, "hollow Error"):
                    tapered.hollow(opening, -2.0, kind=kind)


class TestSolidDraft(unittest.TestCase):

    def setUp(self):
        # Create a simple box to test draft
        self.box: Solid = Box(10, 10, 10).solid()
        self.sides = self.box.faces().filter_by(Axis.Z, reverse=True)
        self.bottom_face: Face = self.box.faces().sort_by(Axis.Z)[0]
        self.neutral_plane = Plane(self.bottom_face)

    def test_successful_draft(self):
        """Test that a draft operation completes successfully on a planar face"""
        drafted = self.box.draft(self.sides, self.neutral_plane, 5)
        self.assertIsInstance(drafted, Solid)
        self.assertNotEqual(drafted.volume, self.box.volume)

    def test_unsupported_geometry(self):
        """Test that a ValueError is raised on unsupported face geometry"""
        # Create toroidal face to simulate unsupported geometry
        torus = Torus(5, 1).solid()
        with self.assertRaises(ValueError) as cm:
            torus.draft([torus.faces()[0]], self.neutral_plane, 5)
        self.assertIn("unsupported geometry type", str(cm.exception))

    @patch("build123d.topology.three_d.BRepOffsetAPI_DraftAngle")
    def test_adddone_failure_raises_draftangleerror(self, mock_draft_api):
        """Test that failure of AddDone() raises DraftAngleError"""
        mock_builder = MagicMock()
        mock_builder.AddDone.return_value = False
        mock_builder.ProblematicShape.return_value = "BadShape"
        mock_draft_api.return_value = mock_builder

        with self.assertRaises(DraftAngleError) as cm:
            self.box.draft(self.sides, self.neutral_plane, 5)
        self.assertEqual(cm.exception.face, self.sides[0])
        self.assertEqual(cm.exception.problematic_shape, "BadShape")
        self.assertIn("Draft could not be added", str(cm.exception))

    @patch.object(
        build123d.topology.three_d.BRepOffsetAPI_DraftAngle,
        "Build",
        side_effect=StdFail_NotDone,
    )
    def test_build_failure_raises_draftangleerror(self, mock_draft_api):
        """Test that Build() failure raises DraftAngleError"""

        with self.assertRaises(DraftAngleError) as cm:
            self.box.draft(self.sides, self.neutral_plane, 5)
        self.assertIsNone(cm.exception.face)
        self.assertEqual(
            cm.exception.problematic_shape, cm.exception.problematic_shape
        )  # Not None
        self.assertIn("Draft build failed", str(cm.exception))

    def test_draftangleerror_contents(self):
        """Test that DraftAngleError stores face and problematic shape"""
        err = DraftAngleError("msg", face="face123", problematic_shape="shape456")
        self.assertEqual(str(err), "msg")
        self.assertEqual(err.face, "face123")
        self.assertEqual(err.problematic_shape, "shape456")


if __name__ == "__main__":
    unittest.main()
