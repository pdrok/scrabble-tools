import json
import sqlite3
import tempfile
import threading
import unittest
from collections import Counter
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from server import DATABASE, RackHandler


# A–Z, independent of the server's scoring table and tile assignment.
LETTER_POINTS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                         (1, 3, 3, 2, 1, 4, 2, 4, 1, 8, 5, 1, 3, 1, 1, 3, 10, 1, 1, 1, 1, 4, 4, 8, 4, 10)))


def face_value(word):
    return sum(LETTER_POINTS[letter] for letter in word)


def spelling_rows(words):
    return [{"word": word, "points": face_value(word), "blanks": []} for word in words]


class RackHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.handler = type("FixtureHandler", (RackHandler,), {})
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), cls.handler)
        cls.addClassCleanup(cls.server.server_close)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.thread.join)
        cls.addClassCleanup(cls.server.shutdown)
        with closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True)) as connection:
            cls.dictionary = [word for (word,) in connection.execute(
                "SELECT word FROM dictionary WHERE length(word) <= 7 ORDER BY length(word) DESC, word"
            )]

    def search(self, rack, **params):
        return self.request_json("/api/words", rack=rack, **params)

    def search_spelling(self, query, page=1, **params):
        return self.request_json("/api/dictionary", q=query, page=page, **params)

    def check_word(self, word):
        return self.request_json("/api/dictionary/check", q=word)

    def request_json(self, path, **params):
        url = f"http://127.0.0.1:{self.server.server_port}{path}?{urlencode(params)}"
        try:
            response = urlopen(url, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def assert_dictionary_matches(self, rack):
        status, result = self.search(rack)
        self.assertEqual(status, 200, result)
        expected = [word for word in self.dictionary
                    if sum((Counter(word) - Counter(rack)).values()) <= rack.count("?")]
        self.assertEqual(result["rack"], rack)
        self.assertEqual([row["word"] for row in result["words"]], expected)
        return expected

    def test_repeated_letters_and_subsets(self):
        words = self.assert_dictionary_matches("LETTER")
        self.assertIn("LETTER", words)
        self.assertIn("LET", words)
        self.assertNotIn("TARTLET", self.assert_dictionary_matches("LETTERS"))

    def test_one_and_two_blanks(self):
        one_blank = self.assert_dictionary_matches("LETTR?")
        self.assertIn("LETTER", one_blank)
        two_blanks = self.assert_dictionary_matches("LETTR??")
        self.assertIn("STERLET", two_blanks)
        self.assertNotIn("STERLET", self.assert_dictionary_matches("LETTRA?"))

    def test_mixed_case(self):
        self.assertEqual(self.search("  lEtTeR? "), self.search("LETTER?"))

    def test_invalid_input(self):
        for rack, message in (
            ("", "at least one"), ("CA7", "A–Z"), ("CA T", "A–Z"), ("É", "A–Z"),
            ("ABCDEFGH", "seven"), ("CA???", "two"),
        ):
            with self.subTest(rack=rack):
                status, result = self.search(rack)
                self.assertEqual(status, 400)
                self.assertIn(message, result["error"])

    def test_no_matches(self):
        self.assertEqual(self.search("QQQQQQQ"), (200, {"rack": "QQQQQQQ", "words": []}))

    def test_default_catalog_describes_the_provisioned_database(self):
        original = self.handler.database
        self.addCleanup(setattr, self.handler, "database", original)
        with tempfile.TemporaryDirectory() as directory:
            self.handler.database = Path(directory) / "dictionary.sqlite"
            status, result = self.request_json("/api/lexicons")
            self.assertEqual(status, 200, result)
            self.assertIsNone(result["lexicons"][0]["records"])
            with closing(sqlite3.connect(self.handler.database)) as db, db:
                db.execute("CREATE TABLE dictionary (position INTEGER PRIMARY KEY, word TEXT NOT NULL)")
                db.execute("INSERT INTO dictionary VALUES (1, 'CAT')")
            status, result = self.request_json("/api/lexicons")
            self.assertEqual(status, 200, result)
            entry = result["lexicons"][0]
            self.assertEqual((entry["id"], entry["records"], entry["source"]), ("en-local", 1, None))

    def test_dictionary_load_error(self):
        original = self.handler.database
        try:
            with tempfile.TemporaryDirectory() as directory:
                self.handler.database = missing = Path(directory) / "dictionary.sqlite"
                status, result = self.search("LETTER")
                self.assertEqual(status, 503)
                self.assertIn("dictionary.sqlite", result["error"])
                status, result = self.search("AO", pattern="C_T")
                self.assertEqual(status, 503)
                self.assertIn("dictionary.sqlite", result["error"])
                for params in ({}, {"rack": "S"}):
                    status, result = self.search_spelling("CAT", **params)
                    self.assertEqual(status, 503)
                    self.assertIn("dictionary.sqlite", result["error"])
                status, result = self.check_word("CAT")
                self.assertEqual(status, 503)
                self.assertIn("dictionary.sqlite", result["error"])
                self.assertNotIn("found", result)
                for path, params in (("/api/dictionary/hooks", {"q": "CAT"}),
                                     ("/api/dictionary/list", {"list": "two-letter"})):
                    status, result = self.request_json(path, **params)
                    self.assertEqual(status, 503)
                    self.assertIn("dictionary.sqlite", result["error"])
                self.assertFalse(missing.exists(), "A read-only connection must not create a database")
        finally:
            self.handler.database = original


    def test_exact_check_uses_whole_spelling(self):
        self.assertEqual(self.check_word("  cAt  "), (200, {"word": "CAT", "found": True}))
        status, fragments = self.search_spelling("microscop")
        self.assertEqual(status, 200, fragments)
        self.assertIn("MICROSCOPE", [row["word"] for row in fragments["words"]])
        self.assertEqual(self.check_word("microscop"), (200, {"word": "MICROSCOP", "found": False}))

    def test_exact_check_rejects_empty_and_invalid_spelling(self):
        for word, message in (("", "whole word"), (" \t ", "whole word"), ("CA T", "A–Z"),
                              ("CA?", "A–Z"), ("CAT1", "A–Z"), ("É", "A–Z")):
            with self.subTest(word=word):
                status, result = self.check_word(word)
                self.assertEqual(status, 400)
                self.assertIn(message, result["error"])
                self.assertNotIn("found", result)

    def expected_spelling(self, term):
        with closing(sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True)) as connection:
            words = {word for (word,) in connection.execute("SELECT word FROM dictionary") if term in word}
        return sorted(words, key=lambda word: (word != term, word))

    def test_dictionary_exact_and_internal_matches(self):
        expected = self.expected_spelling("SCOPE")
        self.assertEqual(expected[0], "SCOPE")
        self.assertIn("MICROSCOPES", expected)
        self.assertLess("MICROSCOPES", "SCOPE")
        all_words = []
        for page, offset in enumerate(range(0, len(expected), 36), 1):
            status, result = self.search_spelling("  sCoPe  ", page)
            self.assertEqual(status, 200, result)
            self.assertEqual(result, {
                "query": "SCOPE", "page": page, "pages": (len(expected) + 35) // 36,
                "offset": offset, "total": len(expected), "words": spelling_rows(expected[offset:offset + 36]),
            })
            all_words.extend(row["word"] for row in result["words"])
        self.assertEqual(all_words, expected)

    def test_dictionary_broad_term_and_last_page(self):
        expected = self.expected_spelling("A")
        self.assertGreater(len(expected), 1000)
        last = (len(expected) + 35) // 36
        for requested, page in ((1, 1), (2, 2), (last // 2, last // 2), (last, last), (last + 1, last)):
            with self.subTest(requested=requested):
                status, result = self.search_spelling("a", requested)
                self.assertEqual(status, 200, result)
                offset = (page - 1) * 36
                self.assertEqual(result, {
                    "query": "A", "page": page, "pages": last, "offset": offset,
                    "total": len(expected), "words": spelling_rows(expected[offset:offset + 36]),
                })

    def test_dictionary_rejects_blank_invalid_and_wildcards(self):
        for term in ("", "  ", "A%", "C_T", "C?T", "C*T", "CAT'S", "C AT", "1", "é"):
            with self.subTest(term=term):
                status, result = self.search_spelling(term)
                self.assertEqual(status, 400)
                self.assertIn("Enter a word" if not term.strip() else "A–Z", result["error"])
        for page in ("", 0, -1, "1.5", "99999999999999999999"):
            with self.subTest(page=page):
                status, result = self.search_spelling("CAT", page)
                self.assertEqual(status, 400)
                self.assertIn("page number", result["error"])

    def test_dictionary_no_matches(self):
        self.assertEqual(self.search_spelling("zzzzzz"), (200, {
            "query": "ZZZZZZ", "page": 1, "pages": 1, "offset": 0, "total": 0, "words": [],
        }))


    def test_extensions_keep_base_unchanged_and_use_any_subset(self):
        status, result = self.search_spelling(" pLaY ", rack=" e s r ")
        self.assertEqual(status, 200)
        self.assertEqual(result, {"query": "PLAY", "rack": "ESR", "page": 1, "pages": 1,
                                  "offset": 0, "total": 6,
                                  "words": [{"word": word, "points": points, "blanks": []}
                                            for word, points in (("PLAYER", 2), ("PLAYERS", 3), ("PLAYS", 1),
                                                                 ("REPLAY", 2), ("REPLAYS", 3), ("SPLAY", 1))]})
        # PLAY is valid, but inserting L inside PAY or rearranging LPAY is not an extension.
        for base, rack in (("PAY", "L"), ("LPAY", "S")):
            with self.subTest(base=base):
                status, result = self.search_spelling(base, rack=rack)
                self.assertEqual(status, 200)
                self.assertEqual(result["words"], [])
        self.assertEqual(self.search_spelling("PLAY", rack="  "), self.search_spelling("PLAY"))

    def test_extensions_exhaust_repeated_tiles_and_blanks(self):
        _, single = self.search_spelling("PLAY", rack="S")
        _, double = self.search_spelling("PLAY", rack="SS")
        self.assertEqual([row["word"] for row in single["words"]], ["PLAYS", "SPLAY"])
        self.assertEqual([row["word"] for row in double["words"]], ["PLAYS", "SPLAY", "SPLAYS"])
        self.assertEqual(double["words"][-1], {"word": "SPLAYS", "points": 2, "blanks": []})
        _, one_blank = self.search_spelling("PLAY", rack="S?")
        _, two_blanks = self.search_spelling("PLAY", rack="S??")
        self.assertIn({"word": "SPLAYS", "points": 1, "blanks": [5]}, one_blank["words"])
        self.assertNotIn("REPLAY", [row["word"] for row in one_blank["words"]])
        self.assertIn({"word": "REPLAYS", "points": 1, "blanks": [0, 1]}, two_blanks["words"])
        self.assertNotIn("PLAYING", [row["word"] for row in two_blanks["words"]])
        _, repeated_base = self.search_spelling("BA", rack="BA")
        self.assertEqual([row["word"] for row in repeated_base["words"]].count("BABA"), 1)
        self.assertIn({"word": "BABA", "points": 4, "blanks": []}, repeated_base["words"])

    def test_extensions_paginate_the_filtered_results(self):
        base = "A"
        expected = sorted(word for word in self.expected_spelling(base) if 1 < len(word) <= 3)
        self.assertGreater(len(expected), 36)
        pages = (len(expected) + 35) // 36
        for page, offset in enumerate(range(0, len(expected), 36), 1):
            status, result = self.search_spelling(base, page, rack="??")
            self.assertEqual(status, 200)
            self.assertEqual(result, {"query": base, "rack": "??", "page": page, "pages": pages,
                                      "offset": offset, "total": len(expected),
                                      "words": [{"word": word, "points": 0,
                                                 "blanks": [i for i in range(len(word)) if i != word.index(base)]}
                                                for word in expected[offset:offset + 36]]})

    def test_extensions_validate_input_and_report_no_match(self):
        for rack in ("A%", "123", "A???", "ABCDEFGH"):
            with self.subTest(rack=rack):
                status, result = self.search_spelling("PLAY", rack=rack)
                self.assertEqual(status, 400)
                self.assertEqual(result["field"], "rack")
        status, result = self.search_spelling("", rack="S")
        self.assertEqual(status, 400)
        self.assertIn("Enter a word", result["error"])
        self.assertEqual(self.search_spelling("PLAY", rack="Q"), (200, {
            "query": "PLAY", "rack": "Q", "page": 1, "pages": 1, "offset": 0, "total": 0, "words": [],
        }))


    def test_rack_scores_repeated_tiles_and_blanks(self):
        for rack, expected in (
            ("LETTER", {"word": "LETTER", "points": 6, "blanks": []}),
            ("LETTR?", {"word": "LETTER", "points": 5, "blanks": [4]}),
            ("LETTR??", {"word": "STERLET", "points": 5, "blanks": [0, 5]}),
            ("Q?", {"word": "QI", "points": 10, "blanks": [1]}),
            ("??", {"word": "QI", "points": 0, "blanks": [0, 1]}),
        ):
            with self.subTest(rack=rack):
                status, result = self.search(rack)
                self.assertEqual(status, 200, result)
                self.assertIn(expected, result["words"])

    def test_rack_alternative_order_keeps_full_rack_first(self):
        rack = "QUARTS?"
        _, result = self.search(rack)
        original = result["words"]
        for sort, key in (("points", lambda row: (-row["points"], row["word"])),
                          ("az", lambda row: row["word"])):
            with self.subTest(sort=sort):
                status, sorted_result = self.search(rack, sort=sort)
                self.assertEqual(status, 200, sorted_result)
                expected = sorted(original, key=lambda row: (len(row["word"]) != len(rack), key(row)))
                self.assertEqual(sorted_result["words"], expected)
                self.assertNotEqual(expected, original)
                self.assertEqual(len(expected[0]["word"]), len(rack))

    def test_spelling_sort_is_global_and_always_pins_exact_match(self):
        term = "SCOPE"
        words = self.expected_spelling(term)
        for sort, order in (("points", lambda word: (-face_value(word), word)),
                            ("length", lambda word: (-len(word), word))):
            expected = spelling_rows(sorted(words, key=lambda word: (word != term, order(word))))
            self.assertEqual(expected[0], {"word": "SCOPE", "points": 9, "blanks": []})
            self.assertNotEqual(expected, spelling_rows(words))
            for page, offset in enumerate(range(0, len(expected), 36), 1):
                with self.subTest(sort=sort, page=page):
                    status, result = self.search_spelling(term, page, sort=sort)
                    self.assertEqual(status, 200, result)
                    self.assertEqual(result["words"], expected[offset:offset + 36])
                    self.assertEqual(result["offset"], offset)
                    self.assertEqual(result["total"], len(expected))

    def test_extension_point_sort_uses_only_placed_tiles_across_pages(self):
        base, rack = "A", "ZQSTE??"
        available = Counter(rack.replace("?", ""))
        expected = []
        for word in self.expected_spelling(base):
            if len(word) < 2:
                continue
            need = Counter(word)
            need[base] -= 1
            if (need - available).total() <= 2:
                expected.append((word, sum(LETTER_POINTS[letter] * count for letter, count in (need & available).items())))
        expected.sort(key=lambda row: (-row[1], row[0]))
        self.assertGreater(len(expected), 36)
        for page in (1, 2):
            offset = (page - 1) * 36
            status, result = self.search_spelling(base, page, rack=rack, sort="points")
            self.assertEqual(status, 200, result)
            self.assertEqual([(row["word"], row["points"]) for row in result["words"]], expected[offset:offset + 36])
            self.assertEqual(result["total"], len(expected))

    def test_invalid_sort_is_rejected_in_both_tools(self):
        for status, payload in (self.search("CAT", sort=""), self.search_spelling("CAT", sort="other")):
            self.assertEqual(status, 400)
            self.assertIn("sort", payload["error"])


    def test_pattern_internal_and_edge_gaps(self):
        cases = (
            ("ao", " c_t ", [{"word": "CAT", "points": 1, "blanks": []},
                               {"word": "COT", "points": 1, "blanks": []}]),
            ("C", "_AT", [{"word": "CAT", "points": 3, "blanks": []}]),
            ("T", "CA_", [{"word": "CAT", "points": 1, "blanks": []}]),
            ("CT", "_A_", [{"word": "CAT", "points": 4, "blanks": []}]),
            ("T", "TA_", [{"word": "TAT", "points": 1, "blanks": []}]),
            ("T", "_A_", []),
            ("TT", "_A_", [{"word": "TAT", "points": 2, "blanks": []}]),
        )
        for rack, pattern, expected in cases:
            with self.subTest(rack=rack, pattern=pattern):
                status, result = self.search(rack, pattern=pattern)
                self.assertEqual(status, 200, result)
                self.assertEqual(result, {"rack": rack.upper(), "pattern": pattern.strip().upper(),
                                          "page": 1, "pages": 1, "offset": 0,
                                          "total": len(expected), "words": expected})

    def test_pattern_blanks_are_only_used_on_placed_tiles(self):
        for rack, expected in (("T?", {"word": "TAT", "points": 1, "blanks": [2]}),
                               ("??", {"word": "TAT", "points": 0, "blanks": [0, 2]}),
                               ("?", {"word": "TAT", "points": 0, "blanks": [2]})):
            pattern = "TA_" if rack == "?" else "_A_"
            with self.subTest(rack=rack):
                status, result = self.search(rack, pattern=pattern, prefix="TA", suffix="T")
                self.assertEqual(status, 200, result)
                self.assertIn(expected, result["words"])

    def test_filters_combine_without_supplying_tiles(self):
        filters = {"prefix": "ca", "suffix": "t", "length": "3"}
        for rack, params, expected in (
            ("CAT", filters, [{"word": "CAT", "points": 5, "blanks": []}]),
            ("AT", filters, []),
            ("AO", {"pattern": "C_T", **filters}, [{"word": "CAT", "points": 1, "blanks": []}]),
            ("O", {"pattern": "C_T", **filters}, []),
            ("AO", {"pattern": "C_T", **filters, "length": "4"}, []),
            ("AO", {"pattern": "C_T", **filters, "suffix": "s"}, []),
        ):
            with self.subTest(rack=rack, params=params):
                status, result = self.search(rack, **params)
                self.assertEqual(status, 200, result)
                self.assertEqual(result["words"], expected)

    def test_invalid_pattern_and_filters(self):
        for field, value in (("pattern", "CAT"), ("pattern", "C?T"), ("pattern", "C_ T"),
                             ("pattern", "_" * 16), ("pattern", "[C]_T"),
                             ("prefix", "C*"), ("suffix", "_"), ("length", "0"),
                             ("length", "16"), ("length", "3.5")):
            with self.subTest(field=field, value=value):
                status, result = self.search("AO", **{field: value})
                self.assertEqual(status, 400)
                self.assertEqual(result["field"], field)
        self.assertEqual(self.search("AO", pattern="C_T", page="0")[0], 400)
        self.assertEqual(self.search("???", pattern="C_T")[0], 400)
        self.assertEqual(self.search("", pattern="C_T")[0], 400)
        self.assertEqual(self.search("AO", pattern=" "), self.search("AO"))

    def test_pattern_point_sort_and_pagination_cover_the_whole_result(self):
        rack = "ZQSTE??"
        available = Counter(rack.replace("?", ""))
        expected = []
        for word in self.dictionary:
            if len(word) != 3 or word[1] != "A":
                continue
            need = Counter(word[0] + word[2])
            if (need - available).total() <= 2:
                expected.append((word, face_value(list((need & available).elements()))))
        expected.sort(key=lambda pair: (-pair[1], pair[0]))
        self.assertGreater(len(expected), 36)
        pages = (len(expected) + 35) // 36
        for page, offset in enumerate(range(0, len(expected), 36), 1):
            with self.subTest(page=page):
                status, result = self.search(rack, pattern="_A_", sort="points", page=page)
                self.assertEqual(status, 200, result)
                self.assertEqual((result["total"], result["page"], result["offset"], result["pages"]),
                                 (len(expected), page, offset, pages))
                actual = [(row["word"], row["points"]) for row in result["words"]]
                self.assertEqual(actual, expected[offset:offset + 36])


    def test_hooks_distinguish_sides_and_rack_availability(self):
        path = "/api/dictionary/hooks"
        status, data = self.request_json(path, q="  cAt  ", rack="S ?")
        self.assertEqual(status, 200, data)
        self.assertEqual(data, {"query": "CAT", "rack": "S?", "found": True,
                               "front": [{"word": "SCAT", "tile": "letter", "points": 1, "blanks": []}],
                               "back": [{"word": "CATE", "tile": "blank", "points": 0, "blanks": [3]},
                                        {"word": "CATS", "tile": "letter", "points": 1, "blanks": []}]})
        status, ranked = self.request_json(path, q="CAT", rack="S?", sort="points")
        self.assertEqual(status, 200, ranked)
        self.assertEqual(ranked["back"], list(reversed(data["back"])))
        status, limited = self.request_json(path, q="CAT", rack="S")
        self.assertEqual(status, 200, limited)
        self.assertIn({"word": "CATE", "tile": "unavailable", "points": None, "blanks": []}, limited["back"])
        status, unlimited = self.request_json(path, q="CAT")
        self.assertEqual(status, 200, unlimited)
        self.assertEqual(unlimited["front"], [{"word": "SCAT", "tile": None, "points": 1, "blanks": []}])
        self.assertEqual(unlimited["back"], [{"word": word, "tile": None, "points": 1, "blanks": []}
                                            for word in ("CATE", "CATS")])

    def test_hooks_exclude_internal_additions_and_handle_empty_or_invalid(self):
        path = "/api/dictionary/hooks"
        status, data = self.request_json(path, q="PAY")
        self.assertEqual(status, 200, data)
        self.assertNotIn("PLAY", [row["word"] for row in data["front"] + data["back"]])
        for term, found in (("ZYMURGY", True), ("MICROSCOP", False)):
            status, data = self.request_json(path, q=term)
            self.assertEqual(status, 200, data)
            self.assertEqual((data["found"], data["front"], data["back"]), (found, [], []))
        for params in ({"q": " "}, {"q": "C?T"}, {"q": "CAT", "rack": "???"}):
            with self.subTest(params=params):
                status, data = self.request_json(path, **params)
                self.assertEqual(status, 400, data)
                self.assertNotIn("front", data)
                self.assertEqual(data.get("field"), "rack" if "rack" in params else None)

    def test_quick_lists_use_dictionary_predicates_sorting_and_pages(self):
        path = "/api/dictionary/list"
        cases = (("two-letter", [word for word in self.dictionary if len(word) == 2]),
                 ("q-without-u", [word for word in self.expected_spelling("Q") if "U" not in word]))
        for word_list, expected in cases:
            for sort, key in (("az", lambda word: word), ("points", lambda word: (-face_value(word), word))):
                ordered = sorted(expected, key=key)
                for page, offset in enumerate(range(0, len(ordered), 36), 1):
                    with self.subTest(word_list=word_list, sort=sort, page=page):
                        status, data = self.request_json(path, list=word_list, sort=sort, page=page)
                        self.assertEqual(status, 200, data)
                        self.assertEqual(data, {"list": word_list, "page": page, "offset": offset,
                                                "pages": (len(ordered) + 35) // 36, "total": len(ordered),
                                                "words": spelling_rows(ordered[offset:offset + 36])})
        self.assertEqual(self.request_json(path, list="unknown")[0], 400)
        self.assertEqual(self.request_json(path, list="two-letter", page="0")[0], 400)

    def test_seven_plays_count_rack_tiles_not_total_word_length(self):
        status, data = self.search("LETTER?", seven=1)
        self.assertEqual(status, 200, data)
        self.assertIn({"word": "LETTERS", "points": 6, "blanks": [6]}, data["words"])
        self.assertTrue(all(len(row["word"]) == 7 for row in data["words"]))
        status, ordinary = self.search("LETTER?", pattern="L______", prefix="LETTERS")
        self.assertEqual(status, 200, ordinary)
        self.assertEqual([row["word"] for row in ordinary["words"]], ["LETTERS"])
        status, excluded = self.search("LETTER?", pattern="L______", prefix="LETTERS", seven=1)
        self.assertEqual(status, 200, excluded)
        self.assertEqual(excluded["words"], [])
        status, included = self.search("EEELTT?", pattern="R_______", prefix="RELETTER", seven=1)
        self.assertEqual(status, 200, included)
        self.assertEqual(included["words"], [{"word": "RELETTER", "points": 6, "blanks": [7]}])
        self.assertEqual(self.search("LETTER", seven=1), (200, {"rack": "LETTER", "words": []}))


if __name__ == "__main__":
    unittest.main()
