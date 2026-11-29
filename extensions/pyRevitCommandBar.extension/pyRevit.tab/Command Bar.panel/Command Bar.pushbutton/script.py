from pyrevit import forms, framework

from commandbar import FOCUS_SLOT, PANEL_ID

if forms.is_registered_dockable_panel(PANEL_ID):
    forms.open_dockable_panel(PANEL_ID)
    focus_input = framework.AppDomain.CurrentDomain.GetData(FOCUS_SLOT)
    if focus_input is not None:
        focus_input.Invoke()
else:
    forms.alert(
        "The Command Bar pane is registered when Revit starts. Restart Revit to use it."
    )
