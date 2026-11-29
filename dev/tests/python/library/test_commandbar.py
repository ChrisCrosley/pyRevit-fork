"""Host-free tests for the Command Bar's parser, registry, matcher, catalog and history."""

import json
import os
import pathlib
import sys
import tempfile
import unittest

TEST_ENVIRONMENT = "HostFree"
TEST_LEVEL = "Unit"

LIB = (
    pathlib.Path(__file__).resolve().parents[4]
    / "extensions"
    / "pyRevitCommandBar.extension"
    / "lib"
)


def setUpModule():
    sys.path.insert(0, str(LIB))


def tearDownModule():
    sys.path.remove(str(LIB))
    for name in [name for name in sys.modules if name.split(".")[0] == "commandbar"]:
        del sys.modules[name]


class ParsingTests(unittest.TestCase):
    def parse(self, text):
        from commandbar import parsing

        return parsing.parse(text)

    def test_command_args_and_options(self):
        parsed = self.parse("wall 12 Height=9 level=L1")
        self.assertEqual(parsed.command, "wall")
        self.assertEqual(parsed.args, ["12"])
        self.assertEqual(parsed.options, {"height": "9", "level": "L1"})
        self.assertEqual(parsed.option_order, ["height", "level"])

    def test_feet_and_inch_marks_survive_unquoted(self):
        parsed = self.parse("wall height=9'-6\" level=L1")
        self.assertEqual(parsed.options["height"], "9'-6\"")
        self.assertEqual(parsed.options["level"], "L1")

    def test_quoted_value_keeps_spaces_and_a_trailing_inch_mark(self):
        parsed = self.parse('wall type="Generic - 8"" height=9\'')
        self.assertEqual(parsed.options["type"], 'Generic - 8"')
        self.assertEqual(parsed.options["height"], "9'")

    def test_quoted_value_may_contain_equals(self):
        parsed = self.parse('room name="A=B" number=101')
        self.assertEqual(parsed.options, {"name": "A=B", "number": "101"})

    def test_quoted_positional_argument(self):
        self.assertEqual(self.parse('types "wall"').args, ["wall"])

    def test_unterminated_quote_runs_to_the_end(self):
        self.assertEqual(
            self.parse('wall type="Generic 8').options["type"], "Generic 8"
        )

    def test_typing_the_command_word(self):
        parsed = self.parse("wa")
        self.assertTrue(parsed.is_typing_command)
        self.assertEqual(parsed.partial, "wa")
        self.assertFalse(self.parse("wa ").is_typing_command)

    def test_blank_line(self):
        parsed = self.parse("   ")
        self.assertEqual(parsed.command, "")
        self.assertTrue(parsed.is_typing_command)

    def test_partial_is_the_word_under_the_caret(self):
        self.assertEqual(self.parse("wall he").partial, "he")
        self.assertEqual(self.parse("wall he").args, ["he"])
        self.assertEqual(self.parse("wall height=9").partial, "height=9")
        self.assertEqual(self.parse("wall height=9 ").partial, "")


class RegistryTests(unittest.TestCase):
    def setUp(self):
        from commandbar import parsing, registry

        self.parsing = parsing
        self.registry = registry
        self.calls = []
        self.commands = registry.Registry()

        @self.commands.command(
            "Box",
            aliases=("B",),
            options=(
                registry.Option("padding", registry.NUMBER, default=2.0),
                registry.Option("name", registry.TEXT),
                registry.Option("open", registry.FLAG, default=False),
            ),
        )
        def box(padding, name, open):
            self.calls.append((padding, name, open))

        self.box = next(iter(self.commands))

    def bind(self, line):
        return self.box.bind(self.parsing.parse(line))

    def test_defaults(self):
        self.assertEqual(
            self.bind("box"), {"padding": 2.0, "name": None, "open": False}
        )

    def test_positional_arguments_fill_options_in_order(self):
        values = self.bind("box 5 north")
        self.assertEqual((values["padding"], values["name"]), (5.0, "north"))

    def test_flag_values(self):
        self.assertTrue(self.bind("box open=yes")["open"])
        self.assertTrue(self.bind("box open=")["open"])
        self.assertFalse(self.bind("box open=off")["open"])

    def test_errors_name_the_problem(self):
        cases = {
            "box colour=red": "no option colour",
            "box padding=wide": "needs a number",
            "box 1 a yes extra": "at most 3",
            "box 5 padding=6": "given twice",
            "box open=maybe": "yes or no",
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                with self.assertRaises(self.registry.CommandError) as raised:
                    self.bind(line)
                self.assertIn(expected, str(raised.exception))

    def test_bound_values_call_the_handler(self):
        self.box.handler(**self.bind("box 3 name=core"))
        self.assertEqual(self.calls, [(3.0, "core", False)])

    def test_names_must_be_single_unique_words(self):
        with self.assertRaises(ValueError):
            self.commands.command("Two Words")
        with self.assertRaises(ValueError):
            self.commands.command("box")


class MatchingTests(unittest.TestCase):
    def setUp(self):
        from commandbar import matching

        self.matching = matching

    def test_split_words(self):
        split = self.matching.split_words
        self.assertEqual(split("ArchitecturalWall"), ["architectural", "wall"])
        self.assertEqual(split("Match Properties"), ["match", "properties"])
        self.assertEqual(split("MEPSettings"), ["mep", "settings"])

    def test_tiers_are_ordered(self):
        score = self.matching.score
        ranked = [
            score("w", "Wall", aliases=("W",)),
            score("wall", "Wall"),
            score("wa", "Wall"),
            score("aw", "ArchitecturalWall"),
            score("wall", "ArchitecturalWall"),
            score("all", "ArchitecturalWall"),
            score("acwl", "ArchitecturalWall"),
        ]
        self.assertEqual(ranked, sorted(ranked, reverse=True))
        self.assertEqual(len(set(ranked)), len(ranked))

    def test_no_match(self):
        self.assertIsNone(self.matching.score("xyz", "Wall"))
        self.assertIsNone(self.matching.score("x", "Wall"))

    def test_spaces_and_case_are_ignored(self):
        score = self.matching.score
        self.assertEqual(
            score("Match Prop", "MatchProperties"),
            score("matchprop", "MatchProperties"),
        )

    def test_usage_never_crosses_a_tier(self):
        score = self.matching.score
        self.assertGreater(score("wa", "Wall"), score("wa", "CurtainWall", usage=10000))
        self.assertGreater(score("wa", "Wall", usage=3), score("wa", "Wave", usage=1))


class CatalogTests(unittest.TestCase):
    def setUp(self):
        from commandbar import catalog, parsing, registry

        self.catalog = catalog
        self.parsing = parsing
        self.options = (
            registry.Option("type"),
            registry.Option("height"),
            registry.Option("level"),
        )

    def entries(self):
        entry = self.catalog.Entry
        return [
            entry(
                "ArchitecturalWall", "Architectural Wall", self.catalog.NATIVE, "rvt"
            ),
            entry("Wall", "Wall", self.catalog.NATIVE, "native-wall"),
            entry(
                "Wall",
                "Wall",
                self.catalog.SCRIPTED,
                "scripted",
                aliases=("W",),
                options=self.options,
            ),
            entry("Match Properties", "Match Properties", self.catalog.PYREVIT, "py"),
            entry("TrimOrExtendToCorner", "Trim", self.catalog.NATIVE, "trim"),
        ]

    def test_scripted_wins_a_shared_token(self):
        commands = self.catalog.Catalog(self.entries())
        self.assertEqual(len(commands), 4)
        self.assertEqual(commands.resolve("WALL").target, "scripted")

    def test_tokens_drop_spaces(self):
        commands = self.catalog.Catalog(self.entries())
        self.assertEqual(commands.resolve("matchproperties").target, "py")

    def test_resolve_by_alias_and_unknown(self):
        commands = self.catalog.Catalog(self.entries())
        self.assertEqual(commands.resolve("w").target, "scripted")
        self.assertIsNone(commands.resolve("wal"))

    def test_user_aliases(self):
        commands = self.catalog.Catalog(
            self.entries(),
            user_aliases={
                "TR": "TrimOrExtendToCorner",
                "W": "ArchitecturalWall",
                "X": "Missing",
            },
        )
        self.assertEqual(commands.resolve("tr").target, "trim")
        self.assertEqual(commands.resolve("w").target, "rvt")
        self.assertEqual(commands.resolve("wall").aliases, ())
        self.assertIsNone(commands.resolve("x"))

    def test_search_ranks_and_limits(self):
        commands = self.catalog.Catalog(self.entries())
        self.assertEqual(
            [entry.token for entry in commands.search("wall")],
            ["Wall", "ArchitecturalWall"],
        )
        self.assertEqual(len(commands.search("", limit=2)), 2)

    def test_usage_reorders_within_a_tier(self):
        usage = {}
        commands = self.catalog.Catalog(self.entries(), usage=usage)
        self.assertEqual(commands.search("")[0].token, "Wall")
        usage["trimorextendtocorner"] = 5
        self.assertEqual(commands.search("")[0].token, "TrimOrExtendToCorner")

    def test_option_suggestions_skip_typed_ones(self):
        commands = self.catalog.Catalog(self.entries())
        wall = commands.resolve("wall")

        def names(line):
            parsed = self.parsing.parse(line)
            return [option.name for option in commands.suggest_options(wall, parsed)]

        self.assertEqual(names("wall "), ["type", "height", "level"])
        self.assertEqual(names("wall height=9 "), ["type", "level"])
        self.assertEqual(names("wall he"), ["height"])
        self.assertEqual(names("wall height=9"), [])


class HistoryTests(unittest.TestCase):
    def setUp(self):
        from commandbar import history

        self.history = history
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "history.json")

    def test_round_trip(self):
        first = self.history.History(self.path)
        first.record("Wall", "Wall height=9'")
        first.record("Wall", "Wall height=9'")
        first.record("Room", "Room name=Café")
        second = self.history.History(self.path)
        self.assertEqual(second.counts, {"wall": 2, "room": 1})
        self.assertEqual(second.recent, ["Wall height=9'", "Room name=Café"])
        self.assertEqual(second.last, "Room name=Café")

    def test_recall_walks_back_and_forth(self):
        log = self.history.History()
        self.assertIsNone(log.older())
        for line in ("a", "b", "c"):
            log.record(line, line)
        self.assertEqual(
            [log.older(), log.older(), log.older(), log.older()], ["c", "b", "a", "a"]
        )
        self.assertEqual([log.newer(), log.newer(), log.newer()], ["b", "c", ""])
        self.assertIsNone(log.newer())

    def test_recent_is_capped(self):
        log = self.history.History()
        for number in range(self.history.MAX_RECENT + 10):
            log.record("cmd", "cmd {}".format(number))
        self.assertEqual(len(log.recent), self.history.MAX_RECENT)
        self.assertEqual(log.recent[0], "cmd 10")

    def test_damaged_files_are_ignored(self):
        for content in (
            "not json",
            "[1, 2]",
            '{"counts": {"a": "x", "b": -1}, "recent": 3}',
        ):
            with self.subTest(content=content):
                with open(self.path, "w") as target:
                    target.write(content)
                log = self.history.History(self.path)
                self.assertEqual((log.counts, log.recent), ({}, []))

    def test_unwritable_path_does_not_fail_the_command(self):
        log = self.history.History(os.path.join(self.path, "missing", "history.json"))
        log.record("Wall", "Wall")
        self.assertEqual(log.counts, {"wall": 1})

    def test_load_aliases(self):
        with open(self.path, "w") as target:
            json.dump({"TR": "Trim", "bad": 3}, target)
        self.assertEqual(self.history.load_aliases(self.path), {"TR": "Trim"})
        self.assertEqual(self.history.load_aliases(self.path + ".missing"), {})


if __name__ == "__main__":
    unittest.main()
