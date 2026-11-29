from pyrevit import forms, script

from commandbar.pane import CommandBarPanel

logger = script.get_logger()

if forms.is_registered_dockable_panel(CommandBarPanel):
    logger.debug(
        "Command Bar pane is already registered; restart Revit to load changes to it."
    )
else:
    forms.register_dockable_panel(CommandBarPanel, default_visible=True)
