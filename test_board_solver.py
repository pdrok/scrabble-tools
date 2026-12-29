import json
import tempfile
import threading
import time
import unittest
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from board_solver import CENTER, DIRECTIONS, PREMIUMS, SIZE, Lexicon, solve
from server import BOARD_TILE_POINTS, RackHandler

EMPTY = "." * (SIZE * SIZE)


def square(name):
    return (int(name[1:]) - 1) * SIZE + ord(name[0]) - ord("A")


def position(*plays):
    board = list(EMPTY)
    for start, direction, letters in plays:
        step = 1 if direction == "Across" else SIZE
        for i, letter in enumerate(letters):
            index = square(start) + step * i
            if board[index] not in (".", letter):
                raise AssertionError("Fixture tiles overlap")
            board[index] = letter
    return "".join(board)


def move_at(moves, word, start, direction="Across"):
    return [m for m in moves if (m["word"], m["start"], m["direction"]) == (word, start, direction)]


class SolverTest(unittest.TestCase):
    def moves(self, board, rack, *words):
        return solve(board, rack, Lexicon(words), BOARD_TILE_POINTS)

    def test_classic_premiums_and_opening_across_and_down(self):
        self.assertEqual(Counter(PREMIUMS), {"": 164, "TW": 8, "DW": 17, "TL": 12, "DL": 24})
        self.assertEqual([PREMIUMS[square(s)] for s in ("A1", "H8", "F6", "I9", "D8")], ["TW", "DW", "TL", "DL", "DL"])
        rows = self.moves(EMPTY, "CAT", "CAT")
        self.assertEqual(len(rows), 6)
        self.assertEqual({m["direction"] for m in rows}, set(DIRECTIONS))
        self.assertTrue(all(CENTER in [i for i, _, _ in m["placed"]] and m["score"] == 10 for m in rows))
        self.assertEqual(self.moves(EMPTY, "C", "CAT"), [])

    def test_extend_through_old_tiles_no_gaps_or_disconnected_plays(self):
        board = position(("H8", "Across", "AT"))
        rows = self.moves(board, "CS", "AT", "CAT", "CATS", "CS")
        extended, = move_at(rows, "CATS", "G8")
        self.assertEqual(extended["placed"], [(square("G8"), "C", False), (square("J8"), "S", False)])
        self.assertEqual(extended["score"], 6)  # H8's double word was already used.
        self.assertFalse(move_at(rows, "CS", "E8"))  # A gap separates it from AT.
        self.assertFalse(move_at(rows, "CS", "F8"))  # Must include the contiguous AT.
        self.assertFalse(move_at(rows, "CAT", "H8"))  # Can't overwrite an A with C.
        gapped = self.moves(board, "CS", "AT", "CAATS")
        self.assertFalse(move_at(gapped, "CAATS", "F8"))  # Can't leave G8 unfilled.

    def test_parallel_move_cross_checks_and_cross_scoring(self):
        board = position(("H8", "Across", "AT"))
        rows = self.moves(board, "TO", "AT", "TO")
        play, = move_at(rows, "TO", "H9")
        self.assertEqual(play["words"], [("TO", "H9", "Across", 3, 3, 1),
                                         ("AT", "H8", "Down", 2, 2, 1), ("TO", "I8", "Down", 3, 3, 1)])
        self.assertEqual(play["score"], 8)
        blocked = self.moves(board, "OT", "AT", "OT", "TT")
        self.assertFalse(move_at(blocked, "OT", "H9"))  # AO isn't in the lexicon.

    def test_single_tile_both_directions_deduplicated_existing_blank(self):
        board = position(("H8", "Across", "AT"), ("H8", "Down", "At"))
        rows = self.moves(board, "A?", "AT", "TA")
        plays = [m for m in rows if m["placed"][0][0] == square("I9") and len(m["placed"]) == 1]
        self.assertEqual([(m["score"], m["placed"][0][2]) for m in plays], [(5, False), (1, True)])
        self.assertEqual(plays[0]["words"], [("TA", "H9", "Across", 2, 2, 1), ("TA", "I8", "Down", 3, 3, 1)])
        only_down = self.moves(position(("H8", "Across", "AT")), "O", "AT", "TO")
        play, = [m for m in only_down if m["placed"] == [(square("I9"), "O", False)]]
        self.assertEqual((play["direction"], play["score"]), ("Down", 3))

    def test_existing_letter_premium_is_not_reused_at_edge(self):
        board = position(("H8", "Across", "AAAAAAAA"))
        play, = move_at(self.moves(board, "B", "AAAAAAAA", "BAAAAAAAA"), "BAAAAAAAA", "G8")
        self.assertEqual(play["score"], 11)
        self.assertEqual(play["placed"], [(square("G8"), "B", False)])
        board = position(("A8", "Across", "AAAAAAAA"))
        play, = move_at(self.moves(board, "B", "AAAAAAAA", "AAAAAAAAB"), "AAAAAAAAB", "A8")
        self.assertEqual(play["score"], 11)

    def test_alternate_blank_placement_on_double_letter_and_bingo(self):
        results = move_at(self.moves(EMPTY, "AAAA?", "AAAAA"), "AAAAA", "D8")
        self.assertEqual(len(results), 5)
        self.assertEqual({m["score"] for m in results}, {8, 10})
        low, = [m for m in results if m["score"] == 8]
        self.assertEqual(low["placed"][0], (square("D8"), "A", True))
        bingo, = move_at(self.moves(EMPTY, "LETTERS", "LETTERS"), "LETTERS", "H8")
        self.assertEqual((bingo["score"], bingo["bonus"], bingo["words"][0][3]), (66, 50, 16))

    def test_invalid_positions_are_distinct_from_no_moves(self):
        for board, message in ((position(("A1", "Across", "AT")), "H8"),
                               (position(("H8", "Across", "AT"), ("A1", "Across", "AT")), "disconnected"),
                               (position(("H8", "Across", "ZZ")), "not in this word list")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.moves(board, "CAT", "CAT", "AT")
        self.assertEqual(self.moves(position(("H8", "Across", "AT")), "Z", "AT"), [])


class BoardHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.handler = type("BoardFixtureHandler", (RackHandler,), {})
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), cls.handler)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    def request(self, path, payload=None):
        request = Request(self.url + path, data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def play(self, board, rack, page=1):
        return self.request("/api/board/solve", {"board": board, "rack": rack, "page": page})

    def test_layout_pages_and_stable_result_order(self):
        status, layout = self.request("/api/board/layout")
        self.assertEqual((status, len(layout), layout[CENTER]), (200, 225, "DW"))
        status, first = self.play(EMPTY, "letters")
        self.assertEqual(status, 200, first)
        self.assertGreater(first["pages"], 1)
        status, second = self.play(EMPTY, "LETTERS", 2)
        self.assertEqual(status, 200, second)
        self.assertEqual((first["offset"], second["offset"], len(first["moves"])), (0, 36, 36))
        self.assertEqual(first["total"], second["total"])
        plays = first["moves"] + second["moves"]
        self.assertEqual(sorted(plays, key=lambda row: (-row["score"], row["word"], row["placed"])), plays)
        self.assertEqual(len({tuple(map(tuple, row["placed"])) for row in plays}), len(plays))
        self.assertEqual(self.play(EMPTY, "LETTERS")[1], first)
        status, last = self.play(EMPTY, "LETTERS", 10000)
        self.assertEqual(status, 200, last)
        self.assertEqual(last["page"], first["pages"])
        self.assertEqual(last["offset"] + len(last["moves"]), first["total"])

    def test_real_midgame(self):
        board = position(("H8", "Across", "PLAYS"), ("I8", "Down", "LETTER"),
                         ("I10", "Across", "TONE"), ("K10", "Down", "NOTE"),
                         ("K12", "Across", "TAR"))
        start = time.perf_counter()
        status, data = self.play(board, "AERSXZ?")
        elapsed = time.perf_counter() - start
        self.assertEqual(status, 200, data)
        self.assertGreater(data["total"], 36)
        top = data["moves"][0]
        self.assertEqual(top["score"], sum(word[3] for word in top["words"]) + top["bonus"])
        print(f"Midgame: {data['total']} placements; top {top['word']} {top['start']} {top['direction']} = {top['score']}; {elapsed:.3f}s HTTP")

    def test_invalid_requests_no_moves_and_dictionary_failure(self):
        for board, rack, page, field in ((".", "CAT", 1, "board"), ("?" + EMPTY[1:], "CAT", 1, "board"),
                                          (position(("H8", "Across", "CAT"), ("A1", "Across", "AT")), "CAT", 1, "board"),
                                          (position(("H8", "Across", "cat")), "CAT", 1, "board"),
                                          (position(("H8", "Across", "ZOO")), "Z", 1, "rack"),
                                          (EMPTY, "???", 1, "rack"), (EMPTY, "CAT", 0, None)):
            with self.subTest(field=field, rack=rack, page=page):
                status, data = self.play(board, rack, page)
                self.assertEqual(status, 400, data)
                self.assertEqual(data.get("field"), field)
        self.assertEqual(self.play(EMPTY, "Q"), (200, {"total": 0, "page": 1, "pages": 1, "offset": 0, "moves": []}))
        original = self.handler.database
        try:
            with tempfile.TemporaryDirectory() as directory:
                self.handler.database = Path(directory) / "dictionary.sqlite"
                status, data = self.play(EMPTY, "CAT")
                self.assertEqual(status, 503, data)
                self.assertIn("dictionary.sqlite", data["error"])
                self.assertFalse(self.handler.database.exists())
        finally:
            self.handler.database = original


if __name__ == "__main__":
    unittest.main()
