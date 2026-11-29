"""The searchable list of everything the bar can run."""

from commandbar import matching

SCRIPTED = "scripted"
PYREVIT = "pyrevit"
NATIVE = "native"

KIND_PRIORITY = (SCRIPTED, PYREVIT, NATIVE)
"""Which kind keeps a name when two commands share it, strongest first."""


class Entry(object):
    """One runnable command.

    Attributes:
        token (str): what is typed to run it: the name without spaces.
        title (str): readable name shown in the suggestion list.
        kind (str): ``SCRIPTED``, ``PYREVIT`` or ``NATIVE``.
        help (str): one-line description, may be empty.
        aliases (tuple[str]): short names, built-in and user-defined.
        options (tuple): ``registry.Option`` objects; empty unless scripted.
        target (object): what the pane executes: a ``registry.Command``, a
            pyRevit command type or a ``RevitCommandId``.
    """

    def __init__(self, token, title, kind, target, help="", aliases=(), options=()):
        self.token = "".join(token.split())
        self.title = title
        self.kind = kind
        self.target = target
        self.help = help or ""
        self.aliases = tuple(aliases)
        self.options = tuple(options)


class Catalog(object):
    """Entries by token, with user aliases and usage counts applied.

    Args:
        entries (Iterable[Entry]): commands from every source. On a shared
            token the kind earliest in ``KIND_PRIORITY`` wins.
        user_aliases (dict[str, str]): alias to token, from the user's alias
            file. Aliases naming an unknown token are ignored; a user alias
            takes an alias away from the built-in command that declared it.
        usage (dict[str, int]): run counts by lower-case token.
    """

    def __init__(self, entries, user_aliases=None, usage=None):
        self._usage = usage if usage is not None else {}
        self._entries = {}
        for entry in sorted(entries, key=lambda item: KIND_PRIORITY.index(item.kind)):
            self._entries.setdefault(entry.token.lower(), entry)
        self._aliases = {}
        for entry in self._entries.values():
            for alias in entry.aliases:
                self._aliases.setdefault(alias.lower(), entry)
        for alias, token in sorted((user_aliases or {}).items()):
            entry = self._entries.get("".join(token.lower().split()))
            if entry is None:
                continue
            previous = self._aliases.get(alias.lower())
            if previous is not None and previous is not entry:
                previous.aliases = tuple(
                    name for name in previous.aliases if name.lower() != alias.lower()
                )
            if alias.lower() not in [name.lower() for name in entry.aliases]:
                entry.aliases += (alias,)
            self._aliases[alias.lower()] = entry

    def __len__(self):
        return len(self._entries)

    def resolve(self, word):
        """Return the entry whose alias or token is exactly ``word``, or None.

        An alias wins over a token of the same spelling.
        """
        key = word.lower()
        return self._aliases.get(key) or self._entries.get(key)

    def search(self, query, limit=12):
        """Return the best matches for a partly typed command, best first."""
        scored = []
        for key, entry in self._entries.items():
            value = matching.score(
                query, entry.token, entry.aliases, self._usage.get(key, 0)
            )
            if value is not None:
                scored.append((-value, len(entry.token), key, entry))
        scored.sort(key=lambda item: item[:3])
        return [item[3] for item in scored[:limit]]

    def suggest_options(self, entry, parsed, limit=12):
        """Return the entry's options not typed yet that fit the word under the caret."""
        prefix = parsed.partial.lower()
        if "=" in prefix:
            return []
        used = set(parsed.options)
        return [
            option
            for option in entry.options
            if option.name not in used and option.name.startswith(prefix)
        ][:limit]
