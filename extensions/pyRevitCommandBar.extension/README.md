# pyRevit Command Bar (prototype)

A command line for Revit in a dockable pane. Type a command name, pick from the
suggestions, press Enter.

## What it runs

| Shown as | Source | Options |
|---|---|---|
| `Revit` | Revit's postable commands, named after the API enum (`ArchitecturalWall`) | none: Revit's own UI takes over |
| `pyRevit` | every loaded pyRevit tool, name without spaces (`MatchProperties`) | words after the name reach the script as arguments |
| `bar` | scripted commands in `lib/commandbar/commands.py` | typed, as `name=value` |

Scripted commands so far: `Wall` (`W`), `Room` (`RM`), `SectionBox` (`SBX`),
`Types`, plus `Refresh` and `Aliases` for the bar itself.

```
wall type="Generic - 8"" height=9'-6" level="Level 1"
room name=Office number=101
sectionbox padding=600mm
types of=floor
```

A value with spaces needs quotes. A quote closes only before a space or the end
of the line, so inch marks inside a value are safe. Positional words fill the
options in order: `sectionbox 5` is `sectionbox padding=5`. A bare number is feet.

## Keys

| Key | Does |
|---|---|
| Tab | complete the highlighted suggestion |
| Up / Down | move through suggestions, or through history when none are shown |
| Enter | run; on an empty line, repeat the last command |
| Esc | close suggestions, then clear the line, then return focus to Revit |

To type from anywhere, assign a keyboard shortcut to the **Command Bar** button
in Revit's Keyboard Shortcuts dialog; it shows the pane and focuses the line.

## Aliases

Run `Aliases` to open the alias file, a JSON object of alias to command name,
then `Refresh`:

```json
{"TR": "TrimOrExtendToCorner", "AL": "Align"}
```

## Adding a scripted command

Register a function in `lib/commandbar/commands.py`. It receives one keyword
argument per option, runs in Revit API context with no transaction open, and
may return a status-line message. Raise `CommandError` for anything the user can
fix by retyping.

## Limits

- The pane is registered when Revit starts. Revit cannot unregister panes, so
  changes to the pane's own code need a Revit restart, not a pyRevit reload.
- Revit accepts one posted command at a time and reports nothing back, so
  native commands cannot be chained or given options.
- Only the parser, matcher, catalog and history are covered by automated tests
  (`dev/tests/python/library/test_commandbar.py`).
