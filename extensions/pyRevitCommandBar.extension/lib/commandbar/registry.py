"""Scripted commands: commands the bar runs itself, with typed options."""

TEXT = "text"
LENGTH = "length"
NUMBER = "number"
FLAG = "flag"

_KINDS = (TEXT, LENGTH, NUMBER, FLAG)
_TRUE_WORDS = ("", "1", "true", "yes", "on")
_FALSE_WORDS = ("0", "false", "no", "off")


class CommandError(Exception):
    """A command could not run for a reason worth showing the user as is."""


class Option(object):
    """One option of a scripted command.

    Args:
        name (str): option name as typed, such as ``height``.
        kind (str): ``TEXT``, ``LENGTH``, ``NUMBER`` or ``FLAG``. A length
            stays text (``9'-6"``, ``900mm``) for the handler to convert in
            Revit; a number becomes a float; a flag becomes a bool.
        help (str): one line shown while typing.
        default (object): value passed when the option isn't typed.
    """

    def __init__(self, name, kind=TEXT, help="", default=None):
        if kind not in _KINDS:
            raise ValueError("Unknown option kind {!r}".format(kind))
        self.name = name.lower()
        self.kind = kind
        self.help = help
        self.default = default

    def convert(self, text):
        """Convert typed text to the option's value.

        Raises:
            CommandError: when the text doesn't fit the option's kind.
        """
        if self.kind == NUMBER:
            try:
                return float(text)
            except ValueError:
                raise CommandError(
                    "{} needs a number, got {!r}.".format(self.name, text)
                )
        if self.kind == FLAG:
            word = text.strip().lower()
            if word in _TRUE_WORDS:
                return True
            if word in _FALSE_WORDS:
                return False
            raise CommandError("{} is yes or no, got {!r}.".format(self.name, text))
        return text


class Command(object):
    """A scripted command.

    Attributes:
        name (str): name shown and typed, without spaces.
        aliases (tuple[str]): short names that run it.
        help (str): one-line description.
        options (tuple[Option]): options, in the order positional
            arguments fill them.
        handler (Callable): called with one keyword argument per option. It
            runs in Revit API context with no transaction open, and may
            return a message for the status line.
    """

    def __init__(self, name, handler, aliases=(), help="", options=()):
        self.name = name
        self.handler = handler
        self.aliases = tuple(aliases)
        self.help = help
        self.options = tuple(options)

    def bind(self, parsed):
        """Turn a parsed line into the handler's keyword arguments.

        Positional arguments fill the options in declared order, so
        ``sectionbox 5`` equals ``sectionbox padding=5``.

        Args:
            parsed (parsing.ParsedLine): the typed line.

        Returns:
            (dict[str, object]): a value for every option.

        Raises:
            CommandError: on an unknown option, too many arguments, an option
                given both ways, or a value of the wrong kind.
        """
        by_name = dict((option.name, option) for option in self.options)
        unknown = [name for name in parsed.option_order if name not in by_name]
        if unknown:
            raise CommandError(
                "{} has no option {}. Options: {}.".format(
                    self.name,
                    ", ".join(unknown),
                    ", ".join(option.name for option in self.options) or "none",
                )
            )
        if len(parsed.args) > len(self.options):
            raise CommandError(
                "{} takes at most {} argument(s).".format(self.name, len(self.options))
            )
        typed = dict(parsed.options)
        for option, value in zip(self.options, parsed.args):
            if option.name in typed:
                raise CommandError("{} is given twice.".format(option.name))
            typed[option.name] = value
        values = {}
        for option in self.options:
            if option.name in typed:
                values[option.name] = option.convert(typed[option.name])
            else:
                values[option.name] = option.default
        return values


class Registry(object):
    """The scripted commands, by name."""

    def __init__(self):
        self._commands = {}

    def command(self, name, aliases=(), help="", options=()):
        """Decorator registering a function as a scripted command.

        Raises:
            ValueError: when the name has whitespace or is already registered.
        """
        if not name or name.split() != [name]:
            raise ValueError("Command name {!r} must be one word.".format(name))
        if name.lower() in self._commands:
            raise ValueError("Command {!r} is already registered.".format(name))

        def register(handler):
            self._commands[name.lower()] = Command(
                name, handler, aliases=aliases, help=help, options=options
            )
            return handler

        return register

    def __iter__(self):
        return iter(sorted(self._commands.values(), key=lambda cmd: cmd.name.lower()))

    def __len__(self):
        return len(self._commands)
