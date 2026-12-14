.. _import_export_reference:

###########################
Import and Export Reference
###########################

The exporters and importers. :ref:`import_export` shows how they are used.

************
2D exporters
************

.. autoclass:: exporters.ExportDXF

.. autoclass:: exporters.ExportSVG

.. autoclass:: exporters.Export2D
    :exclude-members: LINETYPE_DEFS

.. _line_types_reference:

Line types
==========

.. autoclass:: exporters.LineType()
    :no-members:

:ref:`import_export` has a picture of each line type. A pattern below is one
repeat of the line: a positive number is a dash of that length, a negative
number is a gap and ``0`` is a dot. The lengths are in inches for the ANSI
line types and in millimetres for the ISO ones, where they are those of a
line 1 mm wide.

.. csv-table::
    :file: /how_to/assets/import_export/line_types.csv
    :header-rows: 1
    :widths: 32 20 34 14

The set of line types is fixed: a layer takes a ``LineType`` member, so there
is no way to select a pattern of your own.

.. autoattribute:: exporters.Export2D.LINETYPE_DEFS
    :no-value:

.. autoclass:: exporters.DotLength()

************
3D exporters
************

.. py:module:: exporters3d

.. autofunction:: export_brep

.. autofunction:: export_gltf

.. autofunction:: export_obj

.. autofunction:: export_step

.. autofunction:: export_stl

.. autofunction:: export_to_pcbway

******
Meshes
******

.. autoclass:: mesher.Mesher

************
2D importers
************

.. py:module:: import_dxf
.. autofunction:: import_dxf

.. py:module:: importers
.. autofunction:: import_svg
.. autofunction:: import_svg_as_buildline_code

************
3D importers
************

.. autofunction:: import_brep
.. autofunction:: import_step
.. autofunction:: import_stl

.. autofunction:: build123d.detect_primitives
