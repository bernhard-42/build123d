"""
Surface patch documentation examples

name: surface_patch.py
by:   Gumyr
date: December 13th 2026

desc:
    Every code example of the "Closing an opening with a surface" how-to
    guide lives here, between pairs of ``# [name]`` markers that the page
    includes with ``literalinclude``, and this script also renders the SVG
    images the page embeds. The main example is built in builder and in
    algebra mode and the two are checked against each other, as are the
    claims the page makes. Run it from its own directory; the images are
    written to ``assets/surface_patch``.

license:

    Copyright 2026 Gumyr

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this file except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    Unless required by applicable law or agreed to in writing, software
    distributed under the License is distributed on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
    See the License for the specific language governing permissions and
    limitations under the License.

"""

# pylint: disable=redefined-outer-name, wildcard-import, unused-wildcard-import

from pathlib import Path

from build123d import *
from build123d.geometry import VectorLike
from build123d.topology import Shape

OUTPUT = Path("assets/surface_patch")
OUTPUT.mkdir(parents=True, exist_ok=True)

VIEW = (0.6, -1, 0.7)

# ---------------------------------------------------------------------------
# Rendering helpers: parallel projections written as SVG line drawings with
# hidden lines dotted and chosen shapes picked out in a second colour,
# laid out as one or more labelled panels.
# ---------------------------------------------------------------------------

# a panel: visible edges, hidden edges, highlighted edges and a label, all
# drawn in the plane of the page
Panel = tuple[list[Edge], list[Edge], list[Edge], str | None]


def seen(
    scene: Shape,
    view: VectorLike,
    highlight: Shape | None = None,
    label: str | None = None,
    hidden: bool = True,
) -> Panel:
    """The scene seen from far away along view, hidden lines dotted, with the
    highlighted shape's edges picked out."""
    view = Vector(view).normalized()
    up = (0, 1, 0) if abs(view.Z) > 0.99 else (0, 0, 1)
    look_at = scene.center()
    visible, concealed = scene.drawing_view(look_at + view * 1000, up, look_at=look_at)
    picked: list[Edge] = []
    if highlight is not None:
        picked = list(
            highlight.drawing_view(look_at + view * 1000, up, look_at=look_at).visible
        )
    return list(visible), list(concealed) if hidden else [], picked, label


def cut_through(
    plane: Plane,
    shapes: list[Shape],
    patch: Shape,
    label: str,
    removed: Shape | None = None,
) -> Panel:
    """The shapes where the plane cuts them, drawn as they lie on the page,
    with the patch picked out and a face that was removed dotted."""

    def on_page(shape: Shape) -> list[Edge]:
        return [plane.to_local_coords(edge) for edge in shape.intersect(plane).edges()]

    outline = [edge for shape in shapes for edge in on_page(shape)]
    return outline, on_page(removed) if removed else [], on_page(patch), label


def write_layout(
    panels: list[Panel], name: str, gap_fraction: float = 0.15, stacked: bool = False
) -> None:
    """Lay the panels out side by side, or one under another, label them, and
    write the SVG."""
    extents = [
        Compound(children=visible + concealed + picked).bounding_box()
        for visible, concealed, picked, _ in panels
    ]
    gap = gap_fraction * max(bb.size.X for bb in extents)
    font_size = 0.06 * max(max(bb.size.X, bb.size.Y) for bb in extents)

    layers: dict[str, list[Shape]] = {
        "Visible": [],
        "Hidden": [],
        "Result": [],
        "Text": [],
    }
    cursor = 0.0
    for (visible, concealed, picked, label), bb in zip(panels, extents):
        if stacked:
            shift = Pos(-bb.center().X, cursor - bb.max.Y, 0)
            label_at = (0.0, cursor - bb.size.Y - 1.5 * font_size)
            cursor -= bb.size.Y + 4 * font_size
        else:
            shift = Pos(cursor - bb.min.X, -bb.min.Y, 0)
            label_at = (cursor + bb.size.X / 2, -1.5 * font_size)
            cursor += bb.size.X + gap
        layers["Visible"] += [shift * edge for edge in visible]
        layers["Hidden"] += [shift * edge for edge in concealed]
        layers["Result"] += [shift * edge for edge in picked]
        if label:
            layers["Text"].append(Pos(*label_at) * Text(label, font_size))

    scene = Compound(children=[s for shapes in layers.values() for s in shapes])
    scale = 100 / max(scene.bounding_box().size.X, scene.bounding_box().size.Y)
    svg = ExportSVG(scale=scale, margin=5)
    svg.add_layer("Visible")
    svg.add_layer("Hidden", line_color=0x636363, line_type=LineType.ISO_DOT)
    svg.add_layer("Result", line_color=0x1E4FA3, line_weight=0.7)
    svg.add_layer("Text", fill_color="black", line_color=None)
    for layer, shapes in layers.items():
        if shapes:
            svg.add_shape(drawing_order(shapes), layer)
    svg.write(OUTPUT / f"{name}.svg")


def drawing_order(shapes: list[Shape]) -> list[Shape]:
    """Shapes sorted by where they lie, so the SVG comes out the same every
    run: a boolean hands its edges back in an order that depends on memory
    addresses, which would otherwise churn the committed images."""

    def key(shape: Shape) -> tuple:
        if isinstance(shape, Edge):
            ends = sorted(
                (round(shape.position_at(t).X, 4), round(shape.position_at(t).Y, 4))
                for t in (0.0, 1.0)
            )
            middle = shape.position_at(0.5)
            return (*ends, round(middle.X, 4), round(middle.Y, 4))
        centre = shape.center()
        return (round(centre.X, 4), round(centre.Y, 4), round(shape.area, 6))

    pieces = [
        piece
        for shape in shapes
        for piece in (shape.faces() if isinstance(shape, Compound) else [shape])
    ]
    return sorted(pieces, key=key)


def same(first: Shape, second: Shape) -> bool:
    """Do the builder and algebra versions of an example make the same shape?
    A fitted surface comes out the same only to the kernel's tolerance."""
    box_1, box_2 = first.bounding_box(), second.bounding_box()
    return (
        abs(first.volume - second.volume) < 1e-3
        and abs(first.area - second.area) < 1e-3
        and (box_1.min - box_2.min).length < 1e-3
        and (box_1.max - box_2.max).length < 1e-3
    )


def scene(*shapes: Shape) -> Compound:
    """Several shapes as one, to draw them together."""
    return Compound(children=list(shapes))


# ---------------------------------------------------------------------------
# a bar of soap: a rim swept round an outline, the opening it leaves closed
# top and bottom, and the faces made into a solid
# ---------------------------------------------------------------------------
# [soap]
length, width, thickness = 100 * MM, 60 * MM, 20 * MM
crown = (length / 2, width / 2, thickness / 2)

with BuildPart() as soap:
    with BuildLine():
        perimeter = FilletPolyline(
            (0, 0), (length, 0), (length, width), (0, width), (0, 0), radius=10 * MM
        )
    with BuildSketch(perimeter.location_at(0, x_dir=(-1, 0, 0))):
        with BuildLine():
            edge_arc = EllipticalCenterArc(
                (0, 0), width / 2, thickness / 2, start_angle=320, arc_size=80
            )
            Line(edge_arc @ 0, edge_arc @ 1)
        make_face()
    ring = sweep(mode=Mode.PRIVATE)

    # the curved outside of the ring is the rim of the soap
    rim = (
        ring.faces()
        .filter_by(GeomType.CYLINDER, reverse=True)
        .filter_by(GeomType.PLANE, reverse=True)
    )
    insert(rim)

    top_hole = rim.edges().group_by(Axis.Z)[-1]
    top = patch_surface(top_hole, ContinuityLevel.C1, surface_points=[crown])
    mirror(top, Plane.XY)
    make_solid()
# [soap]

builder_soap = soap.part

# [soap_algebra]
length, width, thickness = 100 * MM, 60 * MM, 20 * MM
crown = (length / 2, width / 2, thickness / 2)

perimeter = FilletPolyline(
    (0, 0), (length, 0), (length, width), (0, width), (0, 0), radius=10 * MM
)
edge_arc = EllipticalCenterArc(
    (0, 0), width / 2, thickness / 2, start_angle=320, arc_size=80
)
profile = perimeter.location_at(0, x_dir=(-1, 0, 0)) * make_face(
    [edge_arc, Line(edge_arc @ 0, edge_arc @ 1)]
)
ring = sweep(profile, perimeter)

# the curved outside of the ring is the rim of the soap
rim = (
    ring.faces()
    .filter_by(GeomType.CYLINDER, reverse=True)
    .filter_by(GeomType.PLANE, reverse=True)
)

top_hole = rim.edges().group_by(Axis.Z)[-1]
top = patch_surface(top_hole, ContinuityLevel.C1, surface_points=[crown], support=rim)
bottom = mirror(top, Plane.XY).face()
soap = make_solid(rim + [top, bottom])
# [soap_algebra]

assert same(builder_soap, soap) and soap.is_valid and len(soap.solids()) == 1
assert len(rim) == 8 and len(top_hole) == 8
# eight rim faces and the two patches
assert len(soap.faces()) == 10
# the patch passes through the point it was given
assert top.distance_to(Vertex(*crown)) < 1e-2
write_layout(
    [
        seen(scene(*rim), VIEW, scene(*top_hole), "the rim", hidden=False),
        seen(soap, VIEW, None, "the soap", hidden=False),
    ],
    "soap",
)

# ---------------------------------------------------------------------------
# how the patch meets the faces round the opening: the end of a post
# ---------------------------------------------------------------------------
# [post]
post = Cylinder(10, 30, align=(Align.CENTER, Align.CENTER, Align.MIN))
side = post.faces().filter_by(GeomType.CYLINDER)[0]
base, flat_end = post.faces().filter_by(GeomType.PLANE).sort_by(Axis.Z)
end_hole = flat_end.edges()
tip = (0, 0, 38)

creased = patch_surface(
    end_hole, ContinuityLevel.C0, surface_points=[tip], support=side
)
dome = patch_surface(end_hole, ContinuityLevel.C1, surface_points=[tip], support=side)
# [post]

rim_point = end_hole[0] @ 0.5


def angle_between(patch: Face, face: Face) -> float:
    """The angle at which the patch leaves the face, at the opening."""
    angle = patch.normal_at(rim_point).get_angle(face.normal_at(rim_point))
    return min(angle, 180 - angle)


assert creased.is_valid and dome.is_valid
# C0 only joins the patch to the side; C1 has it leave along the side
assert angle_between(creased, side) > 20
assert angle_between(dome, side) < 0.1
for patch in (creased, dome):
    assert patch.distance_to(Vertex(*tip)) < 1e-2
write_layout(
    [
        cut_through(Plane.XZ, [side, base], creased, "ContinuityLevel.C0"),
        cut_through(Plane.XZ, [side, base], dome, "ContinuityLevel.C1"),
    ],
    "continuity",
    gap_fraction=0.6,
)

# ---------------------------------------------------------------------------
# which faces the patch is matched to
# ---------------------------------------------------------------------------
# [support]
blister = patch_surface(
    end_hole, ContinuityLevel.C1, surface_points=[tip], support=flat_end
)
# [support]

assert blister.is_valid
# it leaves the opening lying flat, as the end it replaces did
assert angle_between(blister, flat_end) < 0.1
assert angle_between(blister, side) > 89

# an edge selected from a solid is between two of its faces
try:
    patch_surface(end_hole, ContinuityLevel.C1, surface_points=[tip])
    raise AssertionError("expected the faces to match to be asked for")
except ValueError as error:
    assert "on 2 of the faces to match" in str(error)

# edges selected from an open surface are each on one of its faces
open_rim = Shell(rim)
assert patch_surface(
    open_rim.edges().group_by(Axis.Z)[-1], ContinuityLevel.C1, surface_points=[crown]
).is_valid

# a Wire made from the edges no longer knows the faces they came from
try:
    patch_surface(Wire(end_hole), ContinuityLevel.C1, surface_points=[tip])
    raise AssertionError("expected the faces to match to be asked for")
except ValueError as error:
    assert "on none of the faces to match" in str(error)
assert patch_surface(
    Wire(end_hole), ContinuityLevel.C1, surface_points=[tip], support=side
).is_valid

# in a builder the pending faces are the ones matched
with BuildPart() as pending_check:
    insert([side, base])
    kept_out = patch_surface(
        end_hole, ContinuityLevel.C1, surface_points=[tip], mode=Mode.PRIVATE
    )
    assert len(pending_check.pending_faces) == 2
    patch_surface(end_hole, ContinuityLevel.C1, surface_points=[tip])
    assert len(pending_check.pending_faces) == 3
    try:
        patch_surface(top_hole, ContinuityLevel.C1)
        raise AssertionError("expected an opening that is not on the pending faces")
    except ValueError as error:
        assert "on none of the faces to match" in str(error)
    make_solid()
assert kept_out.is_valid and pending_check.part.is_valid

write_layout(
    [
        cut_through(Plane.XZ, [side, base], dome, "support=side"),
        cut_through(Plane.XZ, [side, base], blister, "support=flat_end", flat_end),
    ],
    "support",
    gap_fraction=0.6,
)

# ---------------------------------------------------------------------------
# points the patch is pulled through
# ---------------------------------------------------------------------------
# [points]
free = patch_surface(top_hole, ContinuityLevel.C1, support=rim)
raised = patch_surface(
    top_hole,
    ContinuityLevel.C1,
    surface_points=[(length / 2, width / 2, 16)],
    support=rim,
)
# [points]

# left to itself the patch rises well above the rim
assert abs(free.bounding_box().max.Z - 17.81) < 0.05
# a point near that height gives an even crown, with the point at the top
assert abs(raised.bounding_box().max.Z - 16) < 0.05
# a point well below it pulls the middle down into a hollow: the patch
# rises to 12.5 on its way to the point at 10
assert abs(top.bounding_box().max.Z - 12.5) < 0.05
# the opening itself is flat, at the height the rim was cut off
assert all(abs(edge.center().Z - 6.43) < 0.01 for edge in top_hole)
# more than one point can be given
off_centre = [(length / 4, width / 2, 15), (3 * length / 4, width / 2, 15)]
twice = patch_surface(
    top_hole, ContinuityLevel.C1, surface_points=off_centre, support=rim
)
assert all(twice.distance_to(Vertex(*point)) < 1e-2 for point in off_centre)
across = Plane.YZ.offset(length / 2)
write_layout(
    [
        cut_through(across, list(rim), free, "no points"),
        cut_through(across, list(rim), raised, "through a point at Z = 16"),
        cut_through(across, list(rim), top, "through a point at Z = 10"),
    ],
    "points",
    stacked=True,
)

# ---------------------------------------------------------------------------
# from faces to a solid
# ---------------------------------------------------------------------------
# [solid]
rounded_post = make_solid([side, base, dome])
# [solid]

assert rounded_post.is_valid and len(rounded_post.solids()) == 1
assert len(rounded_post.faces()) == 3
assert rounded_post.volume > post.volume

# faces that leave an opening are refused
try:
    make_solid([side, base])
    raise AssertionError("expected an open set of faces to be refused")
except ValueError as error:
    assert "closed shell" in str(error)

# a flat opening needs no patch
assert same(make_solid([side, base, Face(Wire(end_hole))]), post)

write_layout(
    [
        seen(scene(side, base), VIEW, scene(*end_hole), "the faces", hidden=False),
        seen(rounded_post, VIEW, None, "the solid", hidden=False),
    ],
    "solid",
    gap_fraction=0.6,
)

# ---------------------------------------------------------------------------
# constraints the kernel cannot meet
# ---------------------------------------------------------------------------
# curvature made to match as well
for hole, point, faces in ((end_hole, tip, side), (top_hole, crown, rim)):
    try:
        patch_surface(hole, ContinuityLevel.C2, surface_points=[point], support=faces)
        raise AssertionError("expected no surface to be found")
    except RuntimeError as error:
        assert "Error building non-planar face" in str(error)

# walls that meet at a sharp corner, each to be left along
case = Box(40, 30, 20)
walls = case.faces().filter_by(Axis.Z, reverse=True)
case_hole = case.edges().group_by(Axis.Z)[-1]
try:
    patch_surface(
        case_hole, ContinuityLevel.C1, surface_points=[(0, 0, 18)], support=walls
    )
    raise AssertionError("expected no surface to be found")
except RuntimeError as error:
    assert "Error building non-planar face" in str(error)
# asking only that the patch joins the walls is met
assert patch_surface(
    case_hole, ContinuityLevel.C0, surface_points=[(0, 0, 18)], support=walls
).is_valid
