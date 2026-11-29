"""Collect the commands of the running Revit session into catalog entries."""

from pyrevit import HOST_APP
from pyrevit.coreutils.logger import get_logger
from pyrevit.loader import sessionmgr

from commandbar import catalog, matching

mlogger = get_logger(__name__)


def scripted_entries(registry):
    """Entries for the bar's own commands."""
    return [
        catalog.Entry(
            command.name,
            command.name,
            catalog.SCRIPTED,
            command,
            help=command.help,
            aliases=command.aliases,
            options=command.options,
        )
        for command in registry
    ]


def native_entries():
    """Entries for Revit's postable commands, named after the API enum.

    ``PostableCommand.ArchitecturalWall`` becomes the token
    ``ArchitecturalWall`` with the title ``Architectural Wall``.
    """
    entries = []
    for postable in HOST_APP.get_postable_commands():
        title = " ".join(
            word.capitalize() for word in matching.split_words(postable.name)
        )
        entries.append(
            catalog.Entry(
                postable.name,
                title or postable.name,
                catalog.NATIVE,
                postable.rvtobj,
            )
        )
    return entries


def pyrevit_entries():
    """Entries for every loaded pyRevit tool, whatever the current selection.

    Note:
        Reads the session's generated assemblies by reflection only, so it is
        safe outside Revit API context. A tool whose metadata can't be read
        is skipped.
    """
    entries = []
    for command in sessionmgr.find_all_commands():
        try:
            name = command.name
            tooltip = command.tooltip
        except Exception as ex:
            mlogger.debug("Skipped a pyRevit command: %s", ex)
            continue
        if not name:
            continue
        summary = (tooltip or "").strip().splitlines()
        entries.append(
            catalog.Entry(
                name,
                name,
                catalog.PYREVIT,
                command,
                help=summary[0] if summary else "",
            )
        )
    return entries


def all_entries(registry):
    """Entries from every source. A failing source is logged and left out."""
    entries = scripted_entries(registry)
    for source in (pyrevit_entries, native_entries):
        try:
            entries.extend(source())
        except Exception as ex:
            mlogger.error("Command Bar could not read %s: %s", source.__name__, ex)
    return entries
