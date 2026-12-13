.. _surface_patch:

###################################
Closing an opening with a surface
###################################

A shape built from faces is often left with an opening: the top of a rim
that was swept round an outline, the end of a post that is to be rounded
over. A flat face across it would meet the faces round it at a crease, where
it can be made at all. :func:`~operations_part.patch_surface` fits a surface
across the opening that meets those faces as smoothly as is asked, and
:func:`~operations_part.make_solid` turns faces that close into a solid.

In the pictures the thing each section is about is drawn in blue.

**************
A bar of soap
**************

.. image:: /how_to/assets/surface_patch/soap.svg
    :align: center

.. tab-set::

    .. tab-item:: Builder
        :sync: builder

        .. literalinclude:: /how_to/surface_patch.py
            :language: build123d
            :start-after: [soap]
            :end-before: [soap]

    .. tab-item:: Algebra
        :sync: algebra

        .. literalinclude:: /how_to/surface_patch.py
            :language: build123d
            :start-after: [soap_algebra]
            :end-before: [soap_algebra]

The soap starts as its rim. A sliver bounded by an arc of an ellipse is
swept round an outline with rounded corners, and of the ring that makes only
the curved outside faces are kept. They leave an opening above and another
below.

``top_hole`` is the upper opening: the eight edges of the rim that lie
highest. ``patch_surface`` closes it with a surface that leaves the opening
along the faces of the rim, which is what ``ContinuityLevel.C1`` asks for,
and that passes through ``crown``. A mirrored copy closes the lower opening,
and ``make_solid`` makes the ten faces into a solid.

The two modes differ in who keeps track of the faces. In builder mode
``insert`` puts the rim among the builder's pending faces, ``patch_surface``
matches the patch to the pending faces and adds the patch to them, ``mirror``
adds the copy, and ``make_solid()`` uses them all up. In algebra mode the
faces to match are given as ``support``, and ``make_solid`` is given the
list of faces.

The examples that follow name the faces they use, as algebra mode does. The
same calls can be made in a ``BuildPart``.

**************************************
How the patch meets its neighbours
**************************************

.. image:: /how_to/assets/surface_patch/continuity.svg
    :align: center

.. literalinclude:: /how_to/surface_patch.py
    :language: build123d
    :start-after: [post]
    :end-before: [post]

The end of a post is to be closed over. ``end_hole`` is the edge round its
flat end, and both patches pass through ``tip``, 8 mm above it. The picture
cuts the post down the middle.

With ``ContinuityLevel.C0`` the patch only joins the side: the two share the
edge and meet there at a crease. With ``ContinuityLevel.C1`` the patch also
leaves the edge in the direction the side arrives at it, so the one runs
into the other with no crease. ``C1`` is what a part that should look like
one piece wants, and ``C0`` is for a crease that is meant.

**********************************
Which faces the patch matches
**********************************

.. image:: /how_to/assets/surface_patch/support.svg
    :align: center

.. literalinclude:: /how_to/surface_patch.py
    :language: build123d
    :start-after: [support]
    :end-before: [support]

An edge of a solid lies between two faces, and which of them the patch is
matched to changes its shape. The edge round the end of the post is shared
by the side and by the flat end. Matched to the side, the patch is the dome
of the last section. Matched to the flat end, dotted in the picture, it
leaves the edge lying flat and rises to the tip in the middle.

The faces to match are looked for in this order:

* the faces given as ``support``, which can be one face or several;
* in a ``BuildPart`` where none are given, the builder's pending faces;
* otherwise, the faces of the object the edges were selected from.

Each edge of the opening must be on exactly one of them. Edges selected from
an open surface, such as a ``Shell`` of the rim of the soap, are each on one
of its faces and need nothing more. Edges selected from a solid, or from one
of its faces, are each on two, and ``patch_surface`` raises ``ValueError``
until the faces to match are given.

In a ``BuildPart`` the patch joins the pending faces. With
``mode=Mode.PRIVATE`` it is returned and the builder is left as it was,
which is the way to try a patch, or to make one that is used somewhere
else.

**************************************
Setting the height with points
**************************************

.. image:: /how_to/assets/surface_patch/points.svg
    :align: center

.. literalinclude:: /how_to/surface_patch.py
    :language: build123d
    :start-after: [points]
    :end-before: [points]

The picture cuts the soap across the middle. Its opening is flat, at
Z = 6.4, and the faces of the rim are still climbing where the opening cuts
them off. With no points the patch takes the shape the edges and the
continuity leave it: ``free`` carries on from the rim and rises to Z = 17.8,
more than 11 mm above the opening.

``surface_points`` gives points the surface must pass through. A point near
the height the patch would reach anyway, as in ``raised``, sets the crown
without changing the character of the surface. A point well below that
height does not flatten the patch. The surface still leaves the rim
climbing and has to come back down to the point, which leaves a hollow in
the middle: the ``top`` of the soap, through a point at Z = 10, rises to
Z = 12.5 on its way there.

More than one point can be given.

**************************
From faces to a solid
**************************

.. image:: /how_to/assets/surface_patch/solid.svg
    :align: center

.. literalinclude:: /how_to/surface_patch.py
    :language: build123d
    :start-after: [solid]
    :end-before: [solid]

``make_solid`` is given faces that between them enclose a volume, and
returns the solid they bound as a ``Part``. Here they are the side and the
base of the post, and the dome that closes its end.

In a ``BuildPart``, ``make_solid()`` with no faces takes the builder's
pending faces and clears them, and the solid is combined with the part
according to ``mode``, as the result of any other operation is.

**************************
Things that go wrong
**************************

* ``ValueError: An edge of the hole is on 2 of the faces to match``. The
  edges were selected from a solid, where each lies between two faces. Give
  the faces the patch is to match as ``support``.
* ``ValueError: An edge of the hole is on none of the faces to match``. The
  edges were put into a ``Wire``, which does not remember the faces its
  edges came from, or a ``BuildPart`` has pending faces and the opening is
  not on them. Give the faces as ``support``.
* ``RuntimeError: Error building non-planar face with provided
  constraints``. The kernel found no surface that does what was asked.
  ``ContinuityLevel.C2``, which asks for the curvature to match as well,
  raises it for both of the openings on this page. ``ContinuityLevel.C1``
  can raise it where the faces to match meet at a sharp corner, as the
  walls of a box do; ``ContinuityLevel.C0`` asks less and is met there.
* The patch has a hollow in it. A point in ``surface_points`` is well below
  the height the patch would reach without it. Raise the point, or leave it
  out.
* ``ValueError: Faces do not form a closed shell`` from ``make_solid``. An
  opening is still to be closed.
* An opening that is flat, where a crease round it is wanted, needs no
  patch: ``Face(Wire(edges))`` closes it.

********
See also
********

* :ref:`surface_modeling` explains when to build from faces, and the other
  ways there are to make a surface.
* :ref:`tutorial_surface_heart_token` and
  :ref:`tutorial_surface_spitfire_wing` build complete parts from surfaces.
* :ref:`sweeping` makes surfaces such as the rim of the soap.
* :ref:`selecting_features` selects the edges of an opening.
* :func:`~operations_part.patch_surface` and
  :func:`~operations_part.make_solid` in the reference.
  :meth:`Face.make_surface_patch <topology.Face.make_surface_patch>` is the
  method underneath, and takes a continuity for each edge.
