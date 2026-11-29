"""The Command Bar dockable pane: input line, suggestions and execution."""

import io
import os
import os.path as op

from pyrevit import HOST_APP, UI, forms, framework
from pyrevit.coreutils import appdata
from pyrevit.coreutils.logger import get_logger
from pyrevit.framework import Input, System, Threading
from pyrevit.loader import sessionmgr
from pyrevit.revit.events import execute_in_revit_context

from commandbar import FOCUS_SLOT, PANEL_ID, catalog, parsing, sources
from commandbar.commands import REGISTRY
from commandbar.history import History, load_aliases
from commandbar.registry import Command, CommandError

mlogger = get_logger(__name__)

_XAML = op.join(op.dirname(op.abspath(__file__)), "CommandBar.xaml")
_IDLE_HINT = (
    "Type a command. Tab completes, Enter runs, Enter on an empty line repeats, "
    "Up/Down recall history."
)
_KIND_LABELS = {
    catalog.SCRIPTED: "bar",
    catalog.PYREVIT: "pyRevit",
    catalog.NATIVE: "Revit",
}
_TOKEN_COLUMN = 30

_BOTTOM = UI.DockablePaneState()
_BOTTOM.DockPosition = UI.DockPosition.Bottom


def _focus_revit():
    handle = HOST_APP.proc_window
    if handle is None:
        return
    try:
        import ctypes

        ctypes.windll.user32.SetFocus(ctypes.c_void_p(handle.ToInt64()))
    except Exception as ex:
        mlogger.debug("Could not return focus to Revit: %s", ex)


def _entry_label(entry):
    name = entry.token
    if entry.aliases:
        name = "{} ({})".format(name, ", ".join(entry.aliases))
    label = "{}  {}".format(name.ljust(_TOKEN_COLUMN), _KIND_LABELS[entry.kind])
    if entry.help:
        label = "{} - {}".format(label, entry.help)
    return label


def _option_label(option):
    label = (option.name + "=").ljust(_TOKEN_COLUMN // 2)
    if option.help:
        label = "{}  {}".format(label, option.help)
    if option.default is not None:
        label = "{}  [{}]".format(label, option.default)
    return label


def _usage(entry):
    if entry.kind == catalog.NATIVE:
        return "{}: Revit command, takes no options.".format(entry.token)
    if entry.kind == catalog.PYREVIT:
        return "{}: pyRevit tool; words after it are passed as arguments.".format(
            entry.token
        )
    if not entry.options:
        return "{}: {}".format(entry.token, entry.help)
    return "{} {}".format(
        entry.token, " ".join("{}=".format(option.name) for option in entry.options)
    )


def _run_in_revit(pane, entry, parsed, canonical):
    pane.run(entry, parsed, canonical)


class CommandBarPanel(forms.WPFPanel):
    """Dockable command line that runs Revit, pyRevit and scripted commands.

    Keyboard events arrive on Revit's UI thread, outside API context, so the
    pane only parses and searches there; every command is handed to Revit
    through an ExternalEvent and runs in ``run``.

    Note:
        Revit cannot unregister panes. After a pyRevit reload the pane keeps
        the instance and code registered at startup until Revit restarts; the
        ``Refresh`` command only rebuilds the command list and aliases.
    """

    panel_id = PANEL_ID
    panel_source = _XAML
    panel_title = "Command Bar"
    initial_state = _BOTTOM
    resolve_theme = True

    def __init__(self):
        forms.WPFPanel.__init__(self)
        self._history_path = appdata.get_universal_data_file(
            "commandbar_history", "json"
        )
        self._aliases_path = appdata.get_universal_data_file(
            "commandbar_aliases", "json"
        )
        self._history = History(self._history_path)
        self._catalog = None
        self._suggestions = []
        self._setting_text = False
        self.status_tb.Text = _IDLE_HINT
        framework.AppDomain.CurrentDomain.SetData(
            FOCUS_SLOT, System.Action(self.focus_input)
        )

    def focus_input(self):
        """Move keyboard focus into the input line once the pane is laid out."""

        def focus():
            self.input_tb.Focus()
            Input.Keyboard.Focus(self.input_tb)
            self.input_tb.SelectAll()

        self.input_tb.Dispatcher.BeginInvoke(
            Threading.DispatcherPriority.Input, System.Action(focus)
        )

    def _pane_commands(self):
        return [
            Command(
                "Refresh",
                self._refresh,
                help="Reload the command list and the alias file",
            ),
            Command(
                "Aliases",
                self._edit_aliases,
                help="Open the alias file: a JSON object of alias to command",
            ),
        ]

    def _get_catalog(self):
        if self._catalog is None:
            entries = sources.all_entries(REGISTRY)
            entries.extend(sources.scripted_entries(self._pane_commands()))
            self._catalog = catalog.Catalog(
                entries,
                user_aliases=load_aliases(self._aliases_path),
                usage=self._history.counts,
            )
        return self._catalog

    def _refresh(self):
        sessionmgr.find_all_commands(cache=False)
        self._catalog = None
        return "{} commands loaded.".format(len(self._get_catalog()))

    def _edit_aliases(self):
        if not op.exists(self._aliases_path):
            with io.open(self._aliases_path, "w", encoding="utf-8") as target:
                target.write("{\n}\n")
        os.startfile(self._aliases_path)
        return 'Edit {} as {{"TR": "TrimOrExtendToCorner"}}, then run Refresh.'.format(
            self._aliases_path
        )

    def _set_text(self, text, suggest=True):
        self._setting_text = True
        try:
            self.input_tb.Text = text
            self.input_tb.CaretIndex = len(text)
        finally:
            self._setting_text = False
        if suggest:
            self._update_suggestions()

    def _show_suggestions(self, items, labels):
        self._suggestions = items
        self.suggestions_lb.Items.Clear()
        for label in labels:
            self.suggestions_lb.Items.Add(label)
        if items:
            self.suggestions_lb.SelectedIndex = 0
        self.suggestions_popup.IsOpen = bool(items) and self.input_tb.IsKeyboardFocused

    def _update_suggestions(self):
        text = self.input_tb.Text
        if not text.strip():
            self._show_suggestions([], [])
            self.status_tb.Text = _IDLE_HINT
            return
        parsed = parsing.parse(text)
        commands = self._get_catalog()
        if parsed.is_typing_command:
            entries = commands.search(parsed.command)
            self._show_suggestions(entries, [_entry_label(entry) for entry in entries])
            if entries:
                self.status_tb.Text = _usage(entries[0])
            else:
                self.status_tb.Text = "No command matches {}.".format(parsed.command)
            return
        entry = commands.resolve(parsed.command)
        if entry is None:
            self._show_suggestions([], [])
            self.status_tb.Text = "Unknown command {}.".format(parsed.command)
            return
        options = commands.suggest_options(entry, parsed)
        self._show_suggestions(options, [_option_label(option) for option in options])
        self.status_tb.Text = _usage(entry)

    def _selected_suggestion(self):
        index = self.suggestions_lb.SelectedIndex
        if self.suggestions_popup.IsOpen and 0 <= index < len(self._suggestions):
            return self._suggestions[index]
        return None

    def _accept_suggestion(self):
        chosen = self._selected_suggestion()
        if chosen is None:
            return
        text = self.input_tb.Text
        if isinstance(chosen, catalog.Entry):
            self._set_text(chosen.token + " ")
            return
        partial = parsing.parse(text).partial
        stem = text[: len(text) - len(partial)] if partial else text
        self._set_text(stem + chosen.name + "=")

    def _move_selection(self, step):
        count = len(self._suggestions)
        if count:
            index = (self.suggestions_lb.SelectedIndex + step) % count
            self.suggestions_lb.SelectedIndex = index
            self.suggestions_lb.ScrollIntoView(self.suggestions_lb.SelectedItem)

    def input_changed(self, sender, args):
        """Refresh the suggestions as the line is edited."""
        if self._setting_text:
            return
        self._history.reset_cursor()
        self._update_suggestions()

    def input_lost_focus(self, sender, args):
        """Close the suggestion list when focus leaves the input line."""
        if not self.suggestions_popup.IsMouseOver:
            self.suggestions_popup.IsOpen = False

    def suggestion_clicked(self, sender, args):
        """Complete the clicked suggestion into the input line."""
        self._accept_suggestion()
        self.focus_input()

    def input_key_down(self, sender, args):
        """Handle completion, history, run and cancel keys."""
        key = args.Key
        if key == Input.Key.Tab:
            self._accept_suggestion()
        elif key == Input.Key.Down or key == Input.Key.Up:
            step = 1 if key == Input.Key.Down else -1
            if self.suggestions_popup.IsOpen:
                self._move_selection(step)
            else:
                line = self._history.newer() if step > 0 else self._history.older()
                if line is not None:
                    self._set_text(line, suggest=False)
        elif key == Input.Key.Enter:
            self._submit()
        elif key == Input.Key.Escape:
            if self.suggestions_popup.IsOpen:
                self.suggestions_popup.IsOpen = False
            elif self.input_tb.Text:
                self._set_text("")
            else:
                _focus_revit()
        else:
            return
        args.Handled = True

    def _submit(self):
        line = self.input_tb.Text.strip() or self._history.last
        if not line:
            return
        parsed = parsing.parse(line)
        entry = self._get_catalog().resolve(parsed.command)
        if entry is None and parsed.is_typing_command:
            entry = self._selected_suggestion()
            if not isinstance(entry, catalog.Entry):
                matches = self._get_catalog().search(parsed.command, limit=1)
                entry = matches[0] if matches else None
        if entry is None:
            self.status_tb.Text = "Unknown command {}.".format(parsed.command)
            return
        canonical = entry.token + line[len(parsed.command) :]
        self._history.record(entry.token, canonical)
        self._set_text("")
        self.suggestions_popup.IsOpen = False
        self.status_tb.Text = "{} ...".format(canonical)
        _focus_revit()
        if not execute_in_revit_context(_run_in_revit, self, entry, parsed, canonical):
            self.status_tb.Text = "Revit is busy; {} was not run.".format(entry.token)

    def run(self, entry, parsed, canonical):
        """Execute a resolved command and report the outcome in the status line.

        Important:
            Call it in Revit API context only. ``_submit`` schedules it through
            a module-level function because ``execute_in_revit_context`` reads
            the callback's ``__globals__``, which is only guaranteed on plain
            functions under IronPython.
        """
        try:
            message = self._dispatch(entry, parsed)
        except CommandError as ex:
            message = str(ex)
        except Exception as ex:
            mlogger.debug("Command Bar: %s failed: %s", canonical, ex)
            message = "{} failed: {}".format(entry.token, ex)
        self.status_tb.Text = message or "{} done.".format(entry.token)

    def _dispatch(self, entry, parsed):
        if entry.kind == catalog.NATIVE:
            if parsed.args or parsed.options:
                raise CommandError(
                    "{} is a Revit command and takes no options.".format(entry.token)
                )
            uiapp = HOST_APP.uiapp
            if not uiapp.CanPostCommand(entry.target):
                raise CommandError("{} is not available right now.".format(entry.token))
            uiapp.PostCommand(entry.target)
            return "{} started.".format(entry.token)
        if entry.kind == catalog.PYREVIT:
            words = list(parsed.args)
            words.extend(
                "{}={}".format(name, parsed.options[name])
                for name in parsed.option_order
            )
            sessionmgr.execute_command_cls(entry.target.extcmd_type, arguments=words)
            return None
        return entry.target.handler(**entry.target.bind(parsed))
