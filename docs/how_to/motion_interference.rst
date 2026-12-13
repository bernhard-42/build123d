.. _motion_interference:

####################################
Checking a motion for interference
####################################

A part that moves needs more room than it takes up standing still.
:func:`~operations_generic.sweep`, given a part where it would otherwise be
given a sketch, returns the space the part passes through as it follows a
path, as one solid. Whether anything is in the way is then a question for
the usual tools: ``&`` finds what two parts have in common, and
``distance_to`` the gap between them.

Nothing is sampled. Looking at a part at a number of positions along its
move finds a clash only if one of the positions happens to fall in it; the
swept solid holds every position at once.

.. list-table::
    :header-rows: 1
    :widths: 50 50

    * - To
      - use
    * - find the space a moving part passes through
      - ``sweep(part, path)``
    * - check it against a part that stands still
      - ``sweep(part, path) & other``
    * - measure how nearly it misses
      - ``sweep(part, path).distance_to(other)``
    * - check two parts that move at the same time
      - sweep one along its move as the other sees it
    * - leave out holes that do not matter to the check
      - ``Solid.without_holes()``
    * - take a tool round a path with corners
      - a tool that is round about its own axis
    * - take a part that does not turn round a corner
      - sweep each straight leg on its own

In the pictures the thing each section is about is drawn in blue.

**********
The parts
**********

.. image:: /how_to/assets/motion_interference/parts.svg
    :align: center

.. tab-set::

    .. tab-item:: Builder
        :sync: builder

        .. literalinclude:: /how_to/motion_interference.py
            :language: build123d
            :start-after: [parts]
            :end-before: [parts]

    .. tab-item:: Algebra
        :sync: algebra

        .. literalinclude:: /how_to/motion_interference.py
            :language: build123d
            :start-after: [parts_algebra]
            :end-before: [parts_algebra]

A bracket is carried 100 mm along X, under a stop that stands still. While
it travels, a pusher comes down across its track. ``carry`` and ``push`` are
the two moves, each a line from where a point of the part starts to where
that point ends up. At the start the pusher is above the bracket and well to
one side of it, and it is not obvious whether the two will meet.

The checks that follow are the same in both modes and are written for the
parts themselves: in builder mode those are ``bracket.part``, ``stop.part``
and ``pusher.part``.

******************************
A part that stands still
******************************

.. image:: /how_to/assets/motion_interference/fixed.svg
    :align: center

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [fixed]
    :end-before: [fixed]

``carried`` is the space the bracket passes through, and ``pushed`` the
space the pusher does. Along a straight path the result is exactly that
space, whatever the shape of the part. Only the direction and the length of
a straight path count, not where it is drawn. The holes of the bracket that
run along the move are still open in the result; those that run across it
have been filled by the material that follows them.

``carried & stop`` is what the two have in common, which here is nothing:
an empty result is false, so ``if carried & stop:`` asks whether the
bracket hits the stop. ``distance_to`` says by how much it misses: the
bracket passes 2 mm under the stop.

Where there is a clash, the part in common shows where and how much:

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [fixed_hit]
    :end-before: [fixed_hit]

A stop 4 mm lower is in the way of the upright. ``clash.volume`` is 480,
and ``clash`` can be shown with the parts to see where they meet.

*****************************************
Two parts that move at the same time
*****************************************

.. image:: /how_to/assets/motion_interference/shared.svg
    :align: center

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [shared]
    :end-before: [shared]

The space the bracket passes through and the space the pusher passes
through overlap. That says the two parts use the same space, not that they
are in it at the same time. Had the two not overlapped, the parts could
never meet, however their moves were timed, and that is often all a check
needs to show.

To settle whether they do meet, look at the move as the pusher sees it:

.. image:: /how_to/assets/motion_interference/together.svg
    :align: center

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [together]
    :end-before: [together]

When the two parts start together and finish together, each as far through
its move as the other at every moment, the bracket as seen from the pusher
travels along one straight line: its own move less the pusher's. Sweeping
the bracket along that line, with the pusher left where it starts, is the
check against a part that stands still over again, and it is as exact.

Here ``hit`` is not empty: the two parts meet, and ``hit`` is the part of
the pusher that the bracket would pass through, the end of its finger. The
same two parts looked at where they start, where they finish and at three
moments between have nothing in common at any of the five.

A part that waits while the other moves, or two moves of different lengths
of time, are checked a stage at a time: each stage in which both parts move
steadily has its own straight line.

**************************
A part with holes in it
**************************

.. image:: /how_to/assets/motion_interference/holes.svg
    :align: center

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [holes]
    :end-before: [holes]

Mounting holes rarely matter to whether two parts collide, and they cost
something: every hole adds faces to the part, each of which the sweep has to
carry along the path, and on a path that is not straight a part with a hole
through it cannot be swept at all.
:meth:`Solid.without_holes <topology.Solid.without_holes>` returns the part
with its holes filled in: every hole that opens on a face, whether it goes
through the part or stops in it, and any void inside. It is a method of a
``Solid``, which ``bracket.solid()`` gives for a part made of one.

The result holds the whole of the part, so a check made with it misses no
clash, and here it finds the same one. It can report a clash that the part
itself would not have: leave the holes in a part that something is meant to
pass through.

A slot or a notch cut through an edge of a part is not a hole in a face, and
is left as it is.

*****************************
A path with corners
*****************************

.. image:: /how_to/assets/motion_interference/corners.svg
    :align: center

.. tab-set::

    .. tab-item:: Builder
        :sync: builder

        .. literalinclude:: /how_to/motion_interference.py
            :language: build123d
            :start-after: [nozzle]
            :end-before: [nozzle]

    .. tab-item:: Algebra
        :sync: algebra

        .. literalinclude:: /how_to/motion_interference.py
            :language: build123d
            :start-after: [nozzle_algebra]
            :end-before: [nozzle_algebra]

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [corners]
    :end-before: [corners]

A nozzle lays a bead round three sides of a part, past a clamp. A cutter, a
nozzle or a probe is round about its own axis, and that is what lets it
follow a path with corners in it: at a corner it turns on the spot, which
takes up no more room when the tool's axis passes through the corner and
stands square to the path on both sides of it. The path is drawn through
the point of the tool that is on its axis, here the tip.

The nozzle has a bore through it, so it is swept without its holes; in
builder mode that is ``nozzle.part.solid().without_holes()``, and the path
is ``bead.line``.

The swept solid is exactly the space the nozzle passes through. Its tip
goes by the clamp, 5 mm from it, but the nozzle is wider than that from
7.5 mm above the tip, and ``clash`` is the part of the clamp it would have
to pass through.

**********************
A path that bends
**********************

On a path that bends, a part is carried the way a carriage follows a
track: it turns as the path turns. The result holds the outline the part
presents along the path, swept the length of the path, with the part itself
at each end. The corners of a long part swing wider than that outline on a
bend, and the room they take is not in the result: a bar 8 long and 2
square taken round a bend of radius 20 passes through about a fifth more
space than the result holds. For a part that is short against the radius
of the bend the difference is small, but a check that must not miss a clash
should not rest on it.

Two things are swept exactly. One is a tool standing on a path that stays
square to its axis, as above. The other is a ball centred on the path,
whatever the path, so a ball that holds the part gives a check that errs on
the safe side:

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [ball]
    :end-before: [ball]

Sweep ``ball`` along the path its centre takes. If the swept ball clears
everything, so does the part.

A part that keeps facing the same way as it goes round a corner, as one
carried on a pair of slides does, makes two straight moves, and each is
swept on its own:

.. literalinclude:: /how_to/motion_interference.py
    :language: build123d
    :start-after: [legs]
    :end-before: [legs]

**************************
Things that go wrong
**************************

* Parts that only touch have nothing in common, so ``&`` gives an empty
  result for them. Use ``distance_to`` where a gap matters, and compare it
  with the clearance that is wanted.
* Two swept solids that overlap show that two parts use the same space, not
  that they collide. Check the one as the other sees it, as above.
* On a path that is not straight, a part with a hole through it, a void in
  it, or a shape that hides part of itself as seen along the path, raises
  ``ValueError``. Remove the holes with ``Solid.without_holes()``, or sweep
  a ball that holds the part.
* A path with a corner raises ``ValueError`` for a part that is not round
  about the axis of the corner. Sweep each straight leg on its own, or
  fillet the path.
* A part with a great many faces is slow to sweep along a straight path
  that runs askew to them, since every face is carried the length of the
  path. Removing the holes is usually what brings the number down.
* Only the path and the part are given. The options that turn a sketch as
  it is swept, such as ``frame`` and ``binormal``, raise ``ValueError``
  with a part.

********
See also
********

* :ref:`sweeping` sweeps a sketch along a path to make a part.
* :ref:`assembly` checks the parts of an assembly against one another
  where they stand, with
  :meth:`~topology.Compound.do_children_intersect`.
* :ref:`moving_objects` places a part at a position along its move.
* :ref:`drawing_lines_and_curves` draws a path.
* :meth:`Solid.sweep <topology.Solid.sweep>` and
  :meth:`Solid.without_holes <topology.Solid.without_holes>` in the
  reference; :func:`~operations_generic.sweep` is the operation that calls
  the first.
