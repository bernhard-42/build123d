"""
Motion interference documentation examples

name: motion_interference.py
by:   Gumyr
date: December 13th 2026

desc:
    Every code example of the "Checking a motion for interference" how-to
    guide lives here, between pairs of ``# [name]`` markers that the page
    includes with ``literalinclude``, and this script also renders the SVG
    images the page embeds. The parts are built in builder and in algebra
    mode and the two are checked against each other, as are the claims the
    page makes. Run it from its own directory; the images are written to
    ``assets/motion_interference``.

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

from math import pi
from pathlib import Path

from build123d import *
from build123d.geometry import VectorLike
from build123d.topology import Shape

OUTPUT = Path("assets/motion_interference")
OUTPUT.mkdir(parents=True, exist_ok=True)

VIEW = (0.55, -1, 0.6)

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


def flat(shape: Shape, label: str | None = None) -> Panel:
    """A planar result drawn as it lies on the page."""
    return list(shape.edges()), [], [], label


def write_layout(panels: list[Panel], name: str, gap_fraction: float = 0.15) -> None:
    """Lay the panels out side by side, label them, and write the SVG."""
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
    bottom = min(bb.min.Y for bb in extents)
    for (visible, concealed, picked, label), bb in zip(panels, extents):
        shift = Pos(cursor - bb.min.X, 0, 0)
        layers["Visible"] += [shift * edge for edge in visible]
        layers["Hidden"] += [shift * edge for edge in concealed]
        layers["Result"] += [shift * edge for edge in picked]
        if label:
            centre = cursor + bb.size.X / 2
            layers["Text"].append(
                Pos(centre, bottom - 1.5 * font_size) * Text(label, font_size)
            )
        cursor += bb.size.X + gap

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
    """Do the builder and algebra versions of an example make the same shape?"""
    box_1, box_2 = first.bounding_box(), second.bounding_box()
    return (
        abs(first.volume - second.volume) < 1e-6
        and abs(first.area - second.area) < 1e-6
        and (box_1.min - box_2.min).length < 1e-6
        and (box_1.max - box_2.max).length < 1e-6
    )


def scene(*shapes: Shape) -> Compound:
    """Several shapes as one, to draw them together."""
    return Compound(children=list(shapes))


# ---------------------------------------------------------------------------
# the parts: a bracket that is carried, a stop that stands still and a
# pusher that moves at the same time as the bracket
# ---------------------------------------------------------------------------

# [parts]
with BuildPart() as bracket:
    with BuildSketch(Plane.XZ):
        Rectangle(30, 6, align=Align.MIN)
        Rectangle(6, 30, align=Align.MIN)
    extrude(amount=12, both=True)
    with Locations((0, -6, 20), (0, 6, 20)):
        Cylinder(4, 20, rotation=(0, 90, 0), mode=Mode.SUBTRACT)
    with Locations((20, -6, 0), (20, 6, 0)):
        Cylinder(3, 20, mode=Mode.SUBTRACT)

with BuildPart() as stop:
    with Locations((50, 0, 32)):
        Box(10, 40, 6, align=(Align.CENTER, Align.CENTER, Align.MIN))

with BuildPart() as pusher:
    with BuildSketch(Plane.YZ.offset(65)):
        with Locations((46, 64)):
            Rectangle(30, 8, align=Align.MIN)
            Rectangle(8, 26, align=(Align.MIN, Align.MAX))
    extrude(amount=10)

carry = Line((0, 0, 0), (100, 0, 0))
push = Line((70, 50, 51), (70, -10, 36))
# [parts]

builder_parts = (bracket.part, stop.part, pusher.part)

# [parts_algebra]
angle = Rectangle(30, 6, align=Align.MIN) + Rectangle(6, 30, align=Align.MIN)
bracket = extrude(Plane.XZ * angle, 12, both=True)
bracket -= [Pos(0, y, 20) * Rot(0, 90, 0) * Cylinder(4, 20) for y in (-6, 6)]
bracket -= [Pos(20, y, 0) * Cylinder(3, 20) for y in (-6, 6)]

stop = Pos(50, 0, 32) * Box(10, 40, 6, align=(Align.CENTER, Align.CENTER, Align.MIN))

arm = Rectangle(30, 8, align=Align.MIN) + Rectangle(8, 26, align=(Align.MIN, Align.MAX))
pusher = extrude(Plane.YZ.offset(65) * Pos(46, 64) * arm, 10)

carry = Line((0, 0, 0), (100, 0, 0))
push = Line((70, 50, 51), (70, -10, 36))
# [parts_algebra]

for built, written in zip(builder_parts, (bracket, stop, pusher)):
    assert same(built, written) and written.is_valid
# at the start the pusher is above the bracket and to one side of it
assert pusher.bounding_box().min.Z > bracket.bounding_box().max.Z
assert pusher.bounding_box().min.Y > bracket.bounding_box().max.Y
write_layout(
    [seen(scene(bracket, stop, pusher, carry, push), VIEW, scene(carry, push))],
    "parts",
)

# ---------------------------------------------------------------------------
# the space a moving part passes through, against a part that stands still
# ---------------------------------------------------------------------------

# [fixed]
carried = sweep(bracket, carry)
pushed = sweep(pusher, push)

clash = carried & stop  # nothing: the bracket passes under the stop
gap = carried.distance_to(stop)  # 2.0, the least it clears the stop by
# [fixed]

assert carried.is_valid and pushed.is_valid
assert not clash and not pushed & stop
assert abs(gap - 2) < 1e-6 and abs(pushed.distance_to(stop) - 10) < 1e-6
# a straight move is given by its direction and length: where the line is
# drawn does not matter
elsewhere = sweep(bracket, Pos(5, -40, 80) * Line((0, 0, 0), (100, 0, 0)))
assert same(carried, elsewhere)
# what the sweep holds is every position of the part along the move
for step in range(5):
    there = Pos(*(carry @ (step / 4))) * bracket
    assert abs((there & carried).volume - bracket.volume) < 1e-3
# the holes that run along the move stay open, those across it are filled
assert abs(carried.volume - (130 * 24 * 6 + 106 * (24 * 24 - 2 * pi * 16))) < 0.01
write_layout([seen(scene(carried, stop), VIEW, scene(bracket))], "fixed")

# a stop that hangs lower is hit, and the part in common shows where
# [fixed_hit]
low_stop = Pos(0, 0, -4) * stop
clash = carried & low_stop  # the top 2 mm of the upright, where it meets the stop
# [fixed_hit]

assert clash and abs(clash.volume - 10 * 24 * 2) < 1e-3

# ---------------------------------------------------------------------------
# two parts that move at the same time
# ---------------------------------------------------------------------------

# [shared]
shared = carried & pushed  # the space both parts pass through
# [shared]

assert shared and shared.volume > 1000
write_layout([seen(scene(carried, pushed), VIEW, shared)], "shared")

# looking at the parts at a few moments of the move can miss a clash
moments = [
    (Pos(*(carry @ (step / 4) - carry @ 0)) * bracket)
    & (Pos(*(push @ (step / 4) - push @ 0)) * pusher)
    for step in range(5)
]
assert not any(moments)

# [together]
# how the bracket moves as the pusher sees it
travel = (carry @ 1 - carry @ 0) - (push @ 1 - push @ 0)
approach = Line((0, 0, 0), travel)

hit = sweep(bracket, approach) & pusher  # where the bracket meets the pusher
# [together]

assert hit and abs(hit.volume - 185) < 1e-3
# what they have in common is the end of the pusher's finger
assert hit.bounding_box().max.Z < pusher.bounding_box().min.Z + 10
write_layout(
    [seen(scene(sweep(bracket, approach), pusher), (0.75, -1, 0.5), hit)], "together"
)

# ---------------------------------------------------------------------------
# a part with holes in it
# ---------------------------------------------------------------------------

# [holes]
plain = bracket.solid().without_holes()

hit = sweep(plain, approach) & pusher
# [holes]

with_holes, without = sweep(bracket, approach), sweep(plain, approach)
assert hit and abs(hit.volume - 185) < 1e-3
assert (
    len(plain.faces()) == 8 and abs(plain.volume - 2 * 30 * 6 * 24 + 6 * 6 * 24) < 1e-6
)
assert len(without.faces()) < len(with_holes.faces()) / 2
# the bracket without its holes holds the whole of the bracket
assert abs((plain & bracket).volume - bracket.volume) < 1e-6
write_layout(
    [
        seen(with_holes, VIEW, bracket, label="bracket", hidden=False),
        seen(
            without, VIEW, plain, label="bracket.solid().without_holes()", hidden=False
        ),
    ],
    "holes",
)

# ---------------------------------------------------------------------------
# a path with corners: a nozzle taken round a bead
# ---------------------------------------------------------------------------

# [nozzle]
with BuildPart() as nozzle:
    with BuildSketch(Plane.XZ):
        Polygon((1, 0), (2, 0), (6, 10), (6, 30), (1, 30), align=None)
    revolve(axis=Axis.Z)

with BuildPart() as clamp:
    with Locations((65, 20, 0)):
        Box(8, 16, 14, align=(Align.MIN, Align.CENTER, Align.MIN))

with BuildLine() as bead:
    Polyline((0, 0), (60, 0), (60, 40), (0, 40))
# [nozzle]

builder_parts = (nozzle.part, clamp.part)
builder_bead = bead.line

# [nozzle_algebra]
half = Plane.XZ * Polygon((1, 0), (2, 0), (6, 10), (6, 30), (1, 30), align=None)
nozzle = revolve(half, Axis.Z)

clamp = Pos(65, 20, 0) * Box(8, 16, 14, align=(Align.MIN, Align.CENTER, Align.MIN))

bead = Polyline((0, 0), (60, 0), (60, 40), (0, 40))
# [nozzle_algebra]

for built, written in zip(builder_parts, (nozzle, clamp)):
    assert same(built, written) and written.is_valid
assert abs(sum(edge.length for edge in builder_bead.edges()) - bead.length) < 1e-6

# with its bore the nozzle is refused on a path that is not straight
try:
    sweep(nozzle, bead)
    raise AssertionError("the nozzle was swept with its bore")
except ValueError as error:
    assert "a solid with a hole through it" in str(error)

# [corners]
body = nozzle.solid().without_holes()
dispensed = sweep(body, bead)

clash = dispensed & clamp  # the tip passes the clamp, the body does not
# [corners]

assert dispensed.is_valid and clash and abs(clash.volume - 84) < 1e-3
# the path drawn in a builder is taken the same way
assert same(dispensed, sweep(body, builder_bead))
# the nozzle is 5 from the clamp, and that wide 7.5 above its tip
assert abs(clash.bounding_box().min.Z - 7.5) < 0.01
# a clamp no taller than the tip is cleared
low_clamp = Pos(66, 20, 0) * Box(8, 16, 5, align=(Align.MIN, Align.CENTER, Align.MIN))
assert (
    not dispensed & low_clamp and abs(dispensed.distance_to(low_clamp) - 1.857) < 1e-3
)
write_layout([seen(scene(dispensed, clamp), (0.7, -1, 0.7), clash)], "corners")

# ---------------------------------------------------------------------------
# a path that bends
# ---------------------------------------------------------------------------

# a ball centred on the path sweeps exactly the space it passes through
bend = TangentArc((0, 0), (30, 30), tangent=(1, 0))
# [ball]
box = bracket.bounding_box()
ball = Pos(*box.center()) * Sphere(box.diagonal / 2)
# [ball]
assert abs((ball & bracket).volume - bracket.volume) < 1e-6
tube = sweep(Sphere(5), bend)
assert abs(tube.volume - (4 / 3 * pi * 5**3 + pi * 5**2 * bend.length)) < 0.01

# a part that keeps facing the same way round a corner is swept one straight
# leg at a time
# [legs]
legs = Polyline((0, 0, 0), (60, 0, 0), (60, 40, 0)).edges()
swept_legs = [sweep(Pos(*(leg @ 0)) * bracket, leg) for leg in legs]
clear = not any(swept & stop for swept in swept_legs)
# [legs]
assert clear and len(swept_legs) == 2 and all(leg.is_valid for leg in swept_legs)
