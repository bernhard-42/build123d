"""
build123d topology

name: solid_sweep.py
by:   Gumyr
date: November 24, 2026

desc:
    The steps of sweeping a Solid along a path, which Solid.sweep puts
    together. Internal.

    The shell of the solid is split in two across the start of the path: by
    its central plane when it is a solid of revolution standing on the path,
    otherwise along its silhouette. The rim between the two parts is swept
    round the whole path by the kernel, which rounds any corner, and the part
    behind at the start, the swept faces and the part ahead at the end of the
    path are sewn into one solid.

    A solid that can't be split in two, as one with a part that hides another,
    is swept along a straight path from what is seen of it from behind and
    from ahead, see solid_sweep_seen.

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

from __future__ import annotations

import copy
from itertools import pairwise, permutations
from typing import TYPE_CHECKING

import numpy as np

from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert, BRepBuilderAPI_RoundCorner
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.Standard import Standard_Failure
from OCP.StdFail import StdFail_NotDone
from OCP.TopoDS import TopoDS

from build123d.build_enums import GeomType, Keep
from build123d.geometry import TOLERANCE, Axis, Plane, Vector

from .one_d import Edge, Wire, topo_explore_connected_faces
from .shape_core import Shape, ShapeList, SkipClean
from .silhouette import (
    Viewer,
    front_facing_fragments,
    split_by_silhouette,
    visible_regions,
)
from .two_d import Face, Shell
from .zero_d import Vertex

if TYPE_CHECKING:  # pragma: no cover
    from .three_d import Solid


def solid_sweep_path(path: Wire | Edge) -> Wire:
    """Check the path a Solid is to be swept along, and return it as a Wire

    Raises:
        TypeError: path is not an Edge or a Wire
        ValueError: path has no length
    """
    if isinstance(path, Edge):
        path = Wire([path])
    elif not isinstance(path, Wire):
        raise TypeError(
            f"A Solid is swept along an Edge or a Wire, not a {type(path).__name__}"
        )
    if path.is_empty or path.length < TOLERANCE:
        raise ValueError("The path to sweep a Solid along has no length")
    return path


def solid_sweep_stretches(path: Wire) -> list[Wire]:
    """The smooth stretches of a path, parted at each of its corners, see
    :meth:`Wire.corners`"""
    # where the corners are along the path; one at the start of a closed path
    # parts nothing
    cuts = {round(path.param_at_point(corner), 9) for corner in path.corners()}
    cuts -= {0.0, 1.0}
    return [path.trim(start, end) for start, end in pairwise([0.0, *sorted(cuts), 1.0])]


def check_solid_sweep_corner(solid: Solid, before: Wire, after: Wire) -> None:
    """Refuse a corner of the path that a Solid can't be swept round

    At a corner the solid turns on the spot, about the axis through the corner
    that is square to the path on both sides of it. The space it turns through
    is not built, so the solid has to be one the turn leaves as it was: a solid
    of revolution about that axis, as a cutter is on a path square to its own
    axis. What it sweeps along the path before and after the corner is then all
    that it sweeps.

    Args:
        solid (Solid): the solid, where it is at the corner
        before (Wire): the stretch of the path that ends at the corner
        after (Wire): the stretch that starts there

    Raises:
        ValueError: solid is not a solid of revolution about the axis of corner
    """
    corner, arriving, leaving = after @ 0, before % 1, after % 0
    axis = solid.axis_of_rotation
    if axis is None:
        found = "this one is not a solid of revolution"
    else:
        if _is_ball(solid, axis):
            # a ball turns about every line through its centre
            fits = abs(corner - axis.position) < TOLERANCE
        else:
            fits = (
                (corner - axis.position).cross(axis.direction).length < TOLERANCE
                and abs(axis.direction.dot(arriving)) < TOLERANCE
                and abs(axis.direction.dot(leaving)) < TOLERANCE
            )
        found = "" if fits else "the axis of this one is not there"
    if found:
        raise ValueError(
            f"The path has a corner at {corner:.6g}, where the solid turns on "
            "the spot. Only a solid of revolution about the axis of the corner, "
            "which passes through it square to the path on both sides, can be "
            f"swept round it, and {found}: fillet the path at the corner"
        )


def _is_ball(solid: Solid, axis: Axis) -> bool:
    """Whether a solid of revolution is a ball: all sphere about one centre"""
    centres = [
        sphere.position
        for face in solid.faces()
        if face.geom_type == GeomType.SPHERE
        and (sphere := face.axis_of_rotation) is not None
    ]
    return len(centres) == len(solid.faces()) and all(
        abs(centre - axis.position) < TOLERANCE for centre in centres
    )


def solid_sweep_stands(solid: Solid, path: Wire) -> bool:
    """Whether a Solid stands on a path: its central plane across the path is
    then its silhouette all along it

    A solid of revolution does when its axis passes through the start of the
    path and the path stays square to that axis, as a cutter does on a path
    in the plane square to its own axis. On a path that climbs, the ends of
    the solid swing out of the plane. A ball does on any path it is centred
    on.
    """
    axis = solid.axis_of_rotation
    if axis is None:
        return False
    if _is_ball(solid, axis):
        return abs(path @ 0 - axis.position) < TOLERANCE
    return (path @ 0 - axis.position).cross(axis.direction).length < TOLERANCE and all(
        abs(axis.direction.dot(edge % (step / 11))) < TOLERANCE
        for edge in path.edges()
        for step in range(12)
    )


def solid_sweep_split(
    solid: Solid, origin: Vector, direction: Vector, by_plane: bool
) -> tuple[ShapeList[Face], ShapeList[Face], Wire]:
    """The shell of a Solid split in two across a path

    A solid that stands on the path, see :func:`solid_sweep_stands`, is cut by
    the plane across the path, and the rim is the outline of the cut. Any other
    is split along its silhouette as seen along the path: the faces looking
    backward are behind, the rest, with any parallel to the path, are ahead.

    Args:
        solid (Solid): the solid, where it is on the path
        origin (Vector): the point of the path the solid is at
        direction (Vector): the direction of the path there
        by_plane (bool): cut the solid by the plane across the path

    Raises:
        ValueError: the rim is not one closed loop, or an edge of it lies along
            the path

    Returns:
        tuple[ShapeList[Face], ShapeList[Face], Wire]: the faces behind, the
        faces ahead, and the rim between them
    """
    if not by_plane:
        viewer = Viewer.along(direction)
        faces = split_by_silhouette(solid, viewer)[0].faces()
        behind = front_facing_fragments(faces, viewer)
        ahead = ShapeList(face for face in faces if face not in behind)
        return behind, ahead, solid_sweep_rim(behind, ahead, direction)

    def on_plane(face: Face) -> bool:
        return (
            face.is_planar is not None
            and abs((face.center() - origin).dot(direction)) < TOLERANCE
            and face.normal_at(face.center()).cross(direction).length < TOLERANCE
        )

    across = Plane(origin, z_dir=direction)
    halves: list[ShapeList[Face]] = []
    for keep in (Keep.BOTTOM, Keep.TOP):
        half = solid.split(across, keep=keep)
        halves.append(
            ShapeList(
                face
                for part in (half if isinstance(half, list) else [half])
                for face in part.faces()
            )
        )
    cuts = [face for face in halves[0] if on_plane(face)]
    if len(cuts) != 1 or cuts[0].inner_wires():
        raise ValueError(
            "The silhouette of the solid along the path must be one closed loop, "
            "and a solid with a hole through it or a void in it has more"
        )
    # an outline in fewer edges: the kernel can't round a corner with a circle
    # held as two arcs that both end on the axis of the corner
    rim = copy.copy(cuts[0]).clean().outer_wire()
    behind, ahead = (
        ShapeList(face for face in half if not on_plane(face)) for half in halves
    )
    return behind, ahead, rim


def solid_sweep_seen(
    solid: Solid, direction: Vector
) -> tuple[ShapeList[Face], list[Edge]]:
    """What is seen of a Solid from behind, looking along a direction, closed
    into a shell with a rim that can be swept

    Where a part of the solid hides another, the faces seen stop at an edge of
    the near part and start again at the line of its shadow on the far part.
    Seen along the direction the two lie one over the other, see
    :meth:`Edge.is_subset_of`. Neither is left in the rim, and the flat face
    between them, which runs along the direction, closes the step in the shell.

    Args:
        solid (Solid): the solid
        direction (Vector): the direction it is seen along

    Raises:
        ValueError: the faces seen are not joined to each other, or an edge and
            its shadow do not lie in a plane

    Returns:
        tuple[ShapeList[Face], list[Edge]]: the faces seen with those that
        close the steps between them, and the edges of their rim that sweep a
        surface along the direction
    """
    reach = solid.bounding_box().diagonal
    behind = Plane(solid.center() - direction * 2 * reach, z_dir=direction)
    screen = Face.make_rect(4 * reach, 4 * reach, behind)
    faces = visible_regions(screen, solid, direction)
    shell = Shell(faces)
    rim = [
        edge
        for edge in shell.edges()
        if len(topo_explore_connected_faces(edge, shell)) == 1
    ]
    # each edge as it is seen; one that lies along the direction is not
    flat = [
        (
            None
            if edge.geom_type == GeomType.LINE
            and (edge % 0).cross(direction).length < TOLERANCE
            else edge.project_to_shape(screen, -direction)[0]
        )
        for edge in rim
    ]

    def over(edge: Edge, point: Vector) -> Vector:
        """The point of edge in line with point along the direction"""
        line = Edge.make_line(
            point - direction * 4 * reach, point + direction * 4 * reach
        )
        return edge.distance_to_with_closest_points(line)[1]

    # the stretches of each edge that lie over or under another
    covered: list[list[tuple[float, float]]] = [[] for _ in rim]
    for (i, inner), (j, outer) in permutations(enumerate(rim), 2):
        seen_inner, seen_outer = flat[i], flat[j]
        if seen_inner is None or seen_outer is None:
            continue
        if not seen_inner.is_subset_of(seen_outer):
            continue
        if i > j and seen_outer.is_subset_of(seen_inner):
            continue  # the same two the other way round
        ends = [over(outer, inner @ at) for at in (0, 1)]
        low, high = sorted(outer.param_at_point(end) for end in ends)
        covered[i].append((0.0, 1.0))
        covered[j].append((low, high))
        joins = [
            Edge.make_line(end, inner @ at)
            for at, end in enumerate(ends)
            if abs(end - inner @ at) > TOLERANCE
        ]
        stretch = outer.trim(*ends)
        try:
            faces.append(Face(Wire([inner, stretch, *joins])))
        except ValueError:  # the kernel's shadow line is not quite flat
            faces.append(Face.make_surface_from_curves(inner, stretch))

    kept: list[Edge] = []
    for edge, seen, stretches in zip(rim, flat, covered):
        if seen is None:
            continue  # sweeps no surface
        at = 0.0
        for low, high in sorted(stretches) + [(1.0, 1.0)]:
            if low - at > TOLERANCE:
                kept.append(edge.trim(at, low))
            at = max(at, high)
    return faces, kept


def clean_solid_sweep(swept: Solid) -> Solid:
    """A swept Solid with the faces that were split put back together

    Its faces are split along the silhouette of the solid, by the seams and
    poles of their surfaces, and where the faces swept along two stretches of
    the path meet. Left in pieces, the two ends of a swept sphere or cone make
    a boolean with the result invalid.

    Cleaning can go too far. The kernel merges the faces of a sphere swept
    round a circle into one face with no edge, which every boolean then
    ignores, so a cleaned solid with such a face is not kept. Within a
    SkipClean context nothing is cleaned.
    """
    if not SkipClean.clean:
        return swept
    # the cleaned solid can need its tolerances put right to be valid
    tidied = copy.copy(swept).clean().fix()
    if tidied.is_valid and all(face.edges() for face in tidied.faces()):
        return tidied
    return swept


def solid_sweep_rim(
    start_cap: ShapeList[Face], end_cap: ShapeList[Face], direction: Vector
) -> Wire:
    """The rim a swept Solid leaves behind it: the edges between the faces that
    stay at the start of the path and those carried to its end

    The rim can be swept when it is one closed loop that meets itself nowhere,
    as the silhouette of a convex solid is. A solid with a hole through it, a
    void in it, or a part that hides another along the path has more.

    Raises:
        ValueError: the rim is not one closed loop
        ValueError: an edge of the rim lies along direction, and sweeps nothing
    """
    end_edges = set(end_cap.edges())
    rim_edges = [edge for edge in start_cap.edges() if edge in end_edges]
    not_one_loop = "The silhouette of the solid along the path must be one closed loop"

    # Round a loop every vertex is the end of two edges, or both ends of one
    ends: dict[Vertex, int] = {}
    for edge in rim_edges:
        vertices = list(edge.vertices())
        for vertex in vertices if len(vertices) > 1 else vertices * 2:
            ends[vertex] = ends.get(vertex, 0) + 1
    for vertex, count in ends.items():
        if count != 2:
            raise ValueError(
                f"{not_one_loop}, but it {'meets itself' if count > 2 else 'ends'} "
                f"at {Vector(vertex):.6g}"
            )
    rims = Wire.combine(rim_edges) if rim_edges else []
    if len(rims) != 1:
        raise ValueError(f"{not_one_loop}, found {len(rims)}")

    for edge in rim_edges:
        if all(
            (edge % at).cross(direction).length < 1e-6 for at in (0.0, 0.25, 0.5, 1.0)
        ):
            raise ValueError(
                "An edge of the silhouette of the solid lies along the path, at "
                f"{(edge @ 0.5):.6g}, and sweeps no surface"
            )

    # Seen along the path the rim is the outline of the solid, unless a part
    # of the solid hides another: the rim then crosses itself
    (rim,) = rims
    outline = _rim_aboard(rim, Plane((0, 0, 0), z_dir=direction))[:, :2]
    ahead = np.roll(outline, -1, axis=0)
    sides = ahead - outline

    def turn(first, second):
        return first[..., 0] * second[..., 1] - first[..., 1] * second[..., 0]

    # on which side of each segment the two ends of every other segment lie
    starts = turn(sides[:, None], outline[None, :] - outline[:, None])
    stops = turn(sides[:, None], ahead[None, :] - outline[:, None])
    apart = (np.abs(sides).max() ** 2 * 1e-9) ** 2
    across = starts * stops < -apart
    first, second = np.nonzero(across & across.T)
    count = len(outline)
    if np.any((second - first > 1) & ~((first == 0) & (second == count - 1))):
        raise ValueError(
            f"{not_one_loop}, but seen along the path it crosses itself: a part "
            "of the solid hides another"
        )
    return rim


def _rim_aboard(rim: Wire, frame: Plane) -> np.ndarray:
    """Points round the rim of a swept Solid, in order, in the coordinates of a
    frame of the path: x and y across the path and z along it"""
    return np.array(
        [
            tuple(frame.to_local_coords(edge @ (step / 8)))
            for edge in rim.order_edges()
            for step in range(8)
        ]
    )


def _rim_true_on_arc(rim: Wire, arc: Edge) -> bool:
    """Whether the kernel puts the faces it sweeps from rim along an arc of the
    path where rim goes

    Along an arc the kernel makes the face swept by a line of the rim a plane,
    cylinder or cone, and by an arc of the rim a plane or a torus, as if the
    rim lay across the start of the path. They are those surfaces only when the
    line is parallel or square to the axis of the arc or meets it, and the arc
    of the rim lies in a plane square to that axis, as the ends of a cutter
    standing on the path do, or in one through it. The rim of a solid can lie
    ahead of or behind the start of the path, and the face is then built off
    the rim: it misses the faces at the ends, or meets them and encloses a
    solid of the wrong shape.

    Args:
        rim (Wire): the rim, where it is at the start of arc
        arc (Edge): a circular edge of the path
    """
    axis = Axis(arc.geom_adaptor().Circle().Axis())
    for edge in rim.edges():
        if edge.geom_type == GeomType.LINE:
            direction = edge % 0
            across = direction.cross(axis.direction)
            parallel = across.length < 1e-9
            square = abs(direction.dot(axis.direction)) < 1e-9
            meets = abs((edge @ 0 - axis.position).dot(across)) < 1e-9
            if not (parallel or square or meets):
                return False
        elif edge.geom_type == GeomType.CIRCLE:
            circle = Axis(edge.geom_adaptor().Circle().Axis())
            square = circle.direction.cross(axis.direction).length < 1e-9
            through = (
                abs(circle.direction.dot(axis.direction)) < 1e-9
                and abs((circle.position - axis.position).dot(circle.direction)) < 1e-9
            )
            if not (square or through):
                return False
    return True


def solid_sweep_spine(rim: Wire, path: Wire, every_arc: bool) -> Wire:
    """The path as it is given to the kernel to sweep the rim of a Solid along

    An arc of the path along which the kernel would build the swept faces off
    the rim is given to it as a B-spline of the same shape, along which it fits
    a face to where each edge of the rim goes.

    Args:
        rim (Wire): the rim, where it is at the start of the path
        path (Wire): the path
        every_arc (bool): give every arc of the path as a B-spline
    """
    edges, frames = zip(*path._continuous_frames())
    home = frames[0].inverse()
    spine: list[Edge] = []
    for edge, frame in zip(edges, frames):
        if edge.geom_type == GeomType.CIRCLE and (
            every_arc or not _rim_true_on_arc(rim.moved(frame * home), edge)
        ):
            edge = Edge(TopoDS.Edge(BRepBuilderAPI_NurbsConvert(edge.wrapped).Shape()))
        spine.append(edge)
    return Wire(spine)


def sweep_solid_rim(rim: Wire, spine: Wire, cornered: bool) -> ShapeList[Face]:
    """The faces the rim of a Solid sweeps out along a spine

    Args:
        rim (Wire): the rim, where it is at the start of the spine
        spine (Wire): the path as it is given to the kernel
        cornered (bool): the spine has corners, which the kernel is to round by
            turning the rim about the axis of each

    Raises:
        RuntimeError: the kernel could not sweep rim along spine
    """
    # The rim is tied to the start of the spine. Left to place a section that
    # lies off the spine, as the rim does behind its start, the kernel may
    # start the sweep from another point of a spine that returns close by.
    spine_start = BRepTools_WireExplorer(spine.wrapped).CurrentVertex()
    builder = BRepOffsetAPI_MakePipeShell(spine.wrapped)
    try:
        if cornered:
            builder.SetTransitionMode(BRepBuilderAPI_RoundCorner)
        # pylint: disable-next=no-member
        builder.Add(rim.wrapped, spine_start, False, False)
        builder.Build()
        done = builder.IsDone()
    except (Standard_Failure, StdFail_NotDone) as error:
        raise RuntimeError("Unable to sweep the silhouette along the path") from error
    if not done:
        raise RuntimeError("Unable to sweep the silhouette along the path")
    return Shape.cast(builder.Shape()).faces()
