"""Split a typed command line into a command, arguments and options."""

import re

_OPTION_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_QUOTES = "\"'"


class ParsedLine(object):
    """A typed line, split.

    Attributes:
        command (str): first word, as typed; empty for a blank line.
        args (list[str]): words after the command that are not options.
        options (dict[str, str]): ``name=value`` pairs, names lower-cased.
        option_order (list[str]): option names in the order typed.
        partial (str): the word under the caret when the line doesn't end in
            whitespace; empty otherwise. Autocomplete filters on it. The
            word is also counted in ``command``, ``args`` or ``options``.
    """

    def __init__(self, command, args, options, option_order, partial):
        self.command = command
        self.args = args
        self.options = options
        self.option_order = option_order
        self.partial = partial

    @property
    def is_typing_command(self):
        """Whether the caret is still on the command word."""
        return not self.args and not self.options and self.partial == self.command


def tokenize(text):
    """Split a line into ``(option_name, value)`` tokens.

    ``option_name`` is None for a plain word. Whitespace separates tokens.

    Note:
        Feet and inch marks have to survive unquoted (``height=9'-6"``), so a
        quote only opens a quoted value at the start of a word or right after
        ``=``, and only closes it when followed by whitespace or the end of
        the line. ``type="Generic - 8""`` therefore reads as ``Generic - 8"``.
    """
    tokens = []
    length = len(text)
    index = 0
    while index < length:
        if text[index].isspace():
            index += 1
            continue
        name = None
        value = []
        quote = None
        while index < length:
            char = text[index]
            if quote:
                closes = char == quote and (
                    index + 1 == length or text[index + 1].isspace()
                )
                if closes:
                    quote = None
                else:
                    value.append(char)
            elif char.isspace():
                break
            elif char in _QUOTES and not value:
                quote = char
            elif char == "=" and name is None and _OPTION_NAME.match("".join(value)):
                name = "".join(value).lower()
                value = []
            else:
                value.append(char)
            index += 1
        tokens.append((name, "".join(value)))
    return tokens


def parse(text):
    """Parse a typed line.

    Args:
        text (str): the line, such as ``wall type="Generic - 8"" height=9'``.

    Returns:
        (ParsedLine): the split line. Repeating an option keeps the last value.
    """
    tokens = tokenize(text)
    command = ""
    args = []
    options = {}
    option_order = []
    for position, (name, value) in enumerate(tokens):
        if name is not None and position > 0:
            if name not in options:
                option_order.append(name)
            options[name] = value
        elif position == 0:
            command = value if name is None else "{}={}".format(name, value)
        else:
            args.append(value)
    partial = ""
    if tokens and text and not text[-1].isspace():
        last_name, last_value = tokens[-1]
        if len(tokens) == 1:
            partial = command
        elif last_name is None:
            partial = last_value
        else:
            partial = last_name + "=" + last_value
    return ParsedLine(command, args, options, option_order, partial)
