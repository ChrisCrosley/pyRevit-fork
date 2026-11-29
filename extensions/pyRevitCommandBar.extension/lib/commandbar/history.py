"""Remember what was run: recent lines for recall, counts for ranking."""

import io
import json
import os

MAX_RECENT = 50


def load_json(path, default):
    """Read a JSON file, returning ``default`` when it is missing or unreadable."""
    try:
        with io.open(path, encoding="utf-8") as source:
            return json.load(source)
    except (IOError, OSError, ValueError):
        return default


def load_aliases(path):
    """Read the user's alias file: a JSON object of alias to command name.

    Returns:
        (dict[str, str]): the aliases; empty when the file is missing or
            isn't an object. Entries that aren't text to text are dropped.
    """
    data = load_json(path, {})
    if not isinstance(data, dict):
        return {}
    text = type("")
    return dict(
        (alias, token)
        for alias, token in data.items()
        if isinstance(alias, (str, text)) and isinstance(token, (str, text))
    )


class History(object):
    """Recent command lines and per-command run counts, saved as JSON.

    Args:
        path (str | None): file to load from and save to; None keeps the
            history in memory only.

    Attributes:
        counts (dict[str, int]): runs by lower-case command token. The
            catalog reads this same dict, so new runs affect ranking at once.
        recent (list[str]): lines run, oldest first, at most ``MAX_RECENT``.
    """

    def __init__(self, path=None):
        self._path = path
        self.counts = {}
        self.recent = []
        self._cursor = None
        data = load_json(path, {}) if path else {}
        if isinstance(data, dict):
            counts = data.get("counts")
            if isinstance(counts, dict):
                for token, count in counts.items():
                    if isinstance(count, int) and count > 0:
                        self.counts[token.lower()] = count
            recent = data.get("recent")
            if isinstance(recent, list):
                self.recent = [line for line in recent if line][-MAX_RECENT:]

    @property
    def last(self):
        """The most recent line, or None."""
        return self.recent[-1] if self.recent else None

    def record(self, token, line):
        """Count a run and remember its line.

        A line equal to the previous one is not stored twice. Saving is best
        effort: a read-only or missing folder never fails the command.
        """
        key = token.lower()
        self.counts[key] = self.counts.get(key, 0) + 1
        line = line.strip()
        if line and line != self.last:
            self.recent.append(line)
            del self.recent[:-MAX_RECENT]
        self._cursor = None
        self._save()

    def older(self):
        """Step back through the recent lines; stays on the oldest."""
        if not self.recent:
            return None
        if self._cursor is None:
            self._cursor = len(self.recent) - 1
        elif self._cursor > 0:
            self._cursor -= 1
        return self.recent[self._cursor]

    def newer(self):
        """Step forward again; returns an empty line past the newest."""
        if self._cursor is None:
            return None
        if self._cursor >= len(self.recent) - 1:
            self._cursor = None
            return ""
        self._cursor += 1
        return self.recent[self._cursor]

    def reset_cursor(self):
        """Forget the recall position, so the next ``older`` starts at the newest."""
        self._cursor = None

    def _save(self):
        if not self._path:
            return
        payload = json.dumps(
            {"counts": self.counts, "recent": self.recent}, indent=2, sort_keys=True
        )
        temp_path = self._path + ".tmp"
        try:
            with io.open(temp_path, "w", encoding="utf-8") as target:
                target.write(
                    payload
                    if isinstance(payload, type(""))
                    else payload.decode("utf-8")
                )
            if os.path.exists(self._path):
                os.remove(self._path)
            os.rename(temp_path, self._path)
        except (IOError, OSError):
            pass
