"""Command line for Revit, hosted in a dockable pane.

The package is split so that everything about typing a command is testable
without Revit:

- ``parsing``, ``registry``, ``matching``, ``catalog`` and ``history`` import
  nothing from pyRevit or Revit.
- ``sources`` reads the native and pyRevit commands of the running session,
  ``commands`` defines the scripted commands that take options, and ``pane``
  is the dockable pane itself.

Scripted commands live in their own registry (``commands.REGISTRY``), separate
from the agent's ``@automation.operation`` markers, and call the same
pyrevitlib helpers the agent uses.

Note:
    The package must stay importable by IronPython 2.7.
"""

PANEL_ID = "5b6c1c1e-6a0f-4f0b-9d1e-3f2a7c8e4b10"
"""Dockable pane id. Revit stores the pane's position under it, so keep it stable."""

FOCUS_SLOT = "pyRevitCommandBar.FocusInput"
"""AppDomain data key holding a ``System.Action`` that focuses the pane's input.

Button scripts run in a different engine from the startup script that owns
the pane, so they reach the live pane through this delegate.
"""
