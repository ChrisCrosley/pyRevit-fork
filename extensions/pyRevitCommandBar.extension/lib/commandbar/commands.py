"""The bar's scripted commands: typed options over pyrevitlib helpers.

Each handler runs in Revit API context with no transaction open, receives one
keyword argument per declared option, and may return a status-line message.
Raise ``CommandError`` for anything the user can fix by retyping.
"""

from pyrevit import DB, HOST_APP, PyRevitException, revit
from pyrevit.revit import units
from pyrevit.revit.db import create, query, update

from commandbar.registry import LENGTH, TEXT, CommandError, Option, Registry

REGISTRY = Registry()
"""Scripted commands. Kept apart from the agent's automation markers."""


def _document():
    doc = HOST_APP.doc
    if doc is None or doc.IsFamilyDocument:
        raise CommandError("Open a project document first.")
    return doc


def _default_wall_type(doc):
    type_id = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.WallType)
    wall_type = doc.GetElement(type_id)
    if wall_type is None:
        raise CommandError("No default wall type. Name one with type=.")
    return wall_type


@REGISTRY.command(
    "Wall",
    aliases=("W",),
    help="Draw a chain of walls through picked points",
    options=(
        Option("type", TEXT, "wall type name; the current default when omitted"),
        Option("height", LENGTH, "unconnected height, such as 9' or 2700mm", "10'"),
        Option("level", TEXT, "base level name; the active plan's level when omitted"),
    ),
)
def wall(type, height, level):
    """Create one wall per picked segment until the user presses Esc.

    Each segment is its own transaction, so Undo removes one wall at a time.
    """
    doc = _document()
    wall_type = type or _default_wall_type(doc)
    start = revit.pick_point("Wall start")
    count = 0
    while start is not None:
        end = revit.pick_point("Next wall point (Esc to finish)")
        if end is None:
            break
        if end.DistanceTo(start) < doc.Application.ShortCurveTolerance:
            continue
        try:
            with revit.Transaction("Command Bar: Wall", doc=doc):
                create.create_wall(
                    start, end, wall_type, level=level, height=height, doc=doc
                )
        except PyRevitException as ex:
            raise CommandError(str(ex))
        count += 1
        start = end
    return "{} wall(s) created.".format(count)


@REGISTRY.command(
    "Room",
    aliases=("RM",),
    help="Place a room at a picked point",
    options=(
        Option("name", TEXT, "room name"),
        Option("number", TEXT, "room number"),
    ),
)
def room(name, number):
    """Place a room, failing when the picked point isn't enclosed."""
    doc = _document()
    point = revit.pick_point("Point inside the room")
    if point is None:
        return "Cancelled."
    try:
        with revit.Transaction("Command Bar: Room", doc=doc):
            placed = create.create_room(point, name=name, number=number, doc=doc)
    except PyRevitException as ex:
        raise CommandError(str(ex))
    return "Room {} placed.".format(placed.Number)


@REGISTRY.command(
    "SectionBox",
    aliases=("SBX",),
    help="Fit the 3D view's section box to the selection, or to the whole model",
    options=(
        Option(
            "padding",
            LENGTH,
            "clearance around the elements, such as 2' or 600mm",
            "2'",
        ),
    ),
)
def section_box(padding):
    """Fit and enable the active 3D view's section box."""
    doc = _document()
    view = doc.ActiveView
    if not isinstance(view, DB.View3D) or view.IsTemplate:
        raise CommandError("SectionBox needs a 3D view to be active.")
    elements = list(revit.get_selection().elements)
    try:
        clearance = units.parse_length(padding)
        with revit.Transaction("Command Bar: Section Box", doc=doc):
            update.set_section_box(view, elements or None, padding=clearance, doc=doc)
    except PyRevitException as ex:
        raise CommandError(str(ex))
    if elements:
        return "Section box fitted to {} element(s).".format(len(elements))
    return "Section box fitted to the model."


@REGISTRY.command(
    "Types",
    help="List the type names a type= option accepts",
    options=(Option("of", TEXT, "wall, floor, roof or ceiling", "wall"),),
)
def types(of):
    """Report the names of the document's types of one kind in the status line."""
    classes = {
        "wall": DB.WallType,
        "floor": DB.FloorType,
        "roof": DB.RoofType,
        "ceiling": DB.CeilingType,
    }
    type_class = classes.get((of or "").lower())
    if type_class is None:
        raise CommandError("Types of= takes wall, floor, roof or ceiling.")
    names = sorted(
        query.get_name(item)
        for item in query.get_types_by_class(type_class, doc=_document())
    )
    return ", ".join(names) or "None."
