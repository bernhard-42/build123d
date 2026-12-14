"""
Create line type examples

name: line_types.py
by:   Gumyr
date: July 25th 2023

desc:
    Draws a sample of every line type, in the order they are meant to be
    read: the solid line, each ANSI line type with its half and double size
    variants, then the ISO line types. It also writes the table of pattern
    lengths shown in the import and export reference, so that the picture
    and the table both come from ``Export2D.LINETYPE_DEFS``.

license:

    Copyright 2023 Gumyr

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

import csv

from build123d import *

# Heavier than the default 0.09 mm so that the patterns can be told apart:
# ExportSVG draws a pattern in proportion to the line weight.
LINE_WEIGHT = 0.5
LINE_LENGTH = 150
ROW_HEIGHT = 6
FAMILY_GAP = 3


def family(line_type: LineType) -> str:
    """The line type a variant belongs to, so that BORDER2 sits with BORDER"""
    if line_type.name.startswith("ISO_"):
        return "ISO"
    return line_type.name.removesuffix("X2").removesuffix("2")


def pattern(line_type: LineType) -> tuple[list[float], str]:
    """One repeat of the pattern, in the unit it is defined in

    Export2D.LINETYPE_DEFS holds every length in tenths of an inch. The ISO
    line types are defined in millimetres and the others in inches.
    """
    _, stored = Export2D.LINETYPE_DEFS[line_type.value]
    factor, unit = (2.54, "mm") if family(line_type) == "ISO" else (0.1, "in")
    return [round(length * factor, 4) for length in stored], unit


exporter = ExportSVG()
exporter.add_layer("Text", fill_color="black", line_color=None)
rows = [["Line type", "Name in a DXF file", "Pattern", "Repeats every"]]
y = 0.0
previous = family(LineType.CONTINUOUS)
for line_type in LineType:
    if family(line_type) != previous:
        y -= FAMILY_GAP
    previous = family(line_type)
    y -= ROW_HEIGHT

    exporter.add_layer(line_type.name, line_type=line_type, line_weight=LINE_WEIGHT)
    label = Text(line_type.name, font_size=4, align=(Align.MAX, Align.CENTER))
    exporter.add_shape(Pos(-4, y) * label, layer="Text")
    exporter.add_shape(Pos(0, y) * Line((0, 0), (LINE_LENGTH, 0)), layer=line_type.name)

    (repeat, *parts), unit = pattern(line_type)
    rows.append(
        [
            f"``{line_type.name}``",
            f"``{line_type.value}``",
            ", ".join(f"{part:g}" for part in parts) or "solid",
            f"{repeat:g} {unit}" if parts else "",
        ]
    )

exporter.write("assets/import_export/line_types.svg")
with open(
    "assets/import_export/line_types.csv", "w", newline="", encoding="utf-8"
) as table:
    csv.writer(table).writerows(rows)
