"""HTTP regressions against the locally imported lexicons, not substitute word lists."""

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from server import LEXICON_DATABASE, RackHandler
from test_board_solver import EMPTY, move_at, position


@unittest.skipUnless(LEXICON_DATABASE.is_file(), "Run import_lexicons.py first")
class MultilingualHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.handler = type("MultilingualHandler", (RackHandler,), {"log_message": lambda *_: None})
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), cls.handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def get(self, endpoint, lexicon=None, **params):
        if lexicon is not None:
            params["lexicon"] = lexicon
        return self.request(endpoint + "?" + urlencode(params))

    def request(self, path, data=None):
        request = Request(f"http://127.0.0.1:{self.server.server_port}/api/{path}",
                          data=json.dumps(data).encode() if data is not None else None,
                          headers={"Content-Type": "application/json"})
        try:
            response = urlopen(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def check(self, edition, word, found=True, display=None):
        status, result = self.get("dictionary/check", edition, q=word)
        self.assertEqual(status, 200, result)
        self.assertIs(result["found"], found, (edition, word))
        if display is not None:
            self.assertEqual(result["word"], display)

    def test_default_compatibility_and_unknown_ids(self):
        self.assertEqual(self.get("words", rack="LETTR?"), self.get("words", "en-local", rack="LETTR?"))
        self.assertEqual(self.get("dictionary/check", q="Cat"), (200, {"word": "CAT", "found": True}))
        for endpoint, params in (("words", {"rack": "CAT"}), ("dictionary", {"q": "CAT"}),
                                 ("dictionary/check", {"q": "CAT"}), ("dictionary/hooks", {"q": "CAT"}),
                                 ("dictionary/list", {"list": "two-letter"}), ("board/layout", {})):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.get(endpoint, "unknown-id", **params)[1]["field"], "lexicon")
        status, result = self.request("board/solve", {"board": EMPTY, "rack": "CAT", "lexicon": None})
        self.assertEqual((status, result["field"]), (400, "lexicon"))

    def test_edition_isolation_canonical_case_and_local_punctuation(self):
        self.check("en-csw24", "TARA", display="tara")
        self.check("en-nwl2023", "TARA", False)
        self.check("de-german-original-spelling", "AASFRÄẞIG", display="aasfräßig")
        self.check("de-german", "AASFRÄẞIG", False)
        self.check("de-german", "AASFRÄSSIG", display="aasfrässig")
        self.check("ro-loc-5.0", "T\u0326ARA\u0306", display="țară")
        self.check("ro-loc-reduse-5.0", "T\u0326ARA\u0306", False)
        self.check("ro-loc-reduse-5.0", "TARA", display="tara")
        self.check("tr-tla", "ADANA'LI", display="adana'lı")
        self.check("tr-kelimelik", "ADANA'LI", False)
        self.check("fa-persian", "آب انبار", display="آب انبار")
        self.check("fa-persian", "کشف الا´ یات", display="کشف الا´ یات")
        self.check("ca-disc", "COL·LEGI", display="col·legi")
        self.check("es-fise-2", "AARONICA", display="aaronica")
        self.check("es-file-2017", "AARONICA", False)

    def test_non_ascii_rack_pattern_extension_hooks_and_lists(self):
        status, data = self.get("words", "pl-sjp", rack="z\u0307AR")
        self.assertEqual(status, 200, data)
        self.assertIn({"word": "żar", "points": 7, "blanks": []}, data["words"])
        status, data = self.get("words", "pl-sjp", rack="?R", pattern="_A_", suffix="R", length="3")
        self.assertEqual(status, 200, data)
        self.assertIn({"word": "żar", "points": 1, "blanks": [0]}, data["words"])
        status, data = self.get("dictionary", "es-file-2017", q="NIN\u0303O", rack="S")
        self.assertEqual(status, 200, data)
        self.assertIn({"word": "niños", "points": None, "blanks": [], "base_start": 0, "base_length": 4}, data["words"])
        status, data = self.get("dictionary/hooks", "pl-sjp", q="ŻAR", rack="?")
        self.assertEqual(status, 200, data)
        self.assertTrue(data["found"] and any(row["tile"] == "blank" and row["blanks"] for row in data["back"]))
        status, data = self.get("dictionary/list", "nb-nsf2026", list="two-letter", sort="points")
        self.assertEqual(status, 200, data)
        self.assertIn({"word": "øy", "points": 11, "blanks": [], "exact": False}, data["words"])
        self.assertEqual(self.get("dictionary/list", "pl-sjp", list="q-without-u")[0], 422)
        self.assertEqual(self.get("words", "fa-persian", rack="آب")[0], 422)
        self.assertEqual(self.get("board/layout", "es-file-2017")[0], 422)

    def test_board_scores_tile_supply_and_cache_scope(self):
        def solve(edition, rack, board=EMPTY, page=1):
            return self.request("board/solve", {"board": board, "rack": rack, "lexicon": edition, "page": page})

        def ranked_move(edition, rack, target, start):
            status, first = solve(edition, rack)
            self.assertEqual(status, 200, first)
            result = move_at(first["moves"], target, start)
            for page in range(2, first["pages"] + 1):
                if result:
                    break
                status, data = solve(edition, rack, page=page)
                self.assertEqual(status, 200, data)
                result = move_at(data["moves"], target, start)
            self.assertTrue(result, target)
            return result[0]

        status, fr = solve("fr-ods9", "QI")
        self.assertEqual(status, 200, fr)
        self.assertEqual(move_at(fr["moves"], "qi", "H8")[0]["score"], 18)
        self.assertEqual(ranked_move("nb-nsf2026", "?I", "qi", "H8")["score"], 2)
        self.assertEqual(solve("nb-nsf2026", "QI")[0], 400)
        status, pl = solve("pl-sjp", "ŻAR")
        self.assertEqual(status, 200, pl)
        self.assertEqual(move_at(pl["moves"], "żar", "H8")[0]["score"], 14)
        self.assertEqual(ranked_move("de-german", "JA\u0308GER", "jäger", "H8")["score"], 34)
        status, ice = solve("is-netskrafl", "ÞÚ")
        self.assertEqual(status, 200, ice)
        self.assertEqual(move_at(ice["moves"], "þú", "H8")[0]["score"], 22)
        status, it = solve("it-zinga", "CE")
        self.assertEqual(status, 200, it)
        self.assertEqual(move_at(it["moves"], "ce", "H8")[0]["score"], 6)
        status, ro = solve("ro-loc-reduse-5.0", "CEAI")
        self.assertEqual(status, 200, ro)
        self.assertEqual(move_at(ro["moves"], "ceai", "H8")[0]["score"], 8)
        status, data = solve("pl-sjp", "Ż", position(("H8", "Across", "ŻAR")))
        self.assertEqual((status, data.get("field")), (400, "rack"))
        self.assertEqual(solve("fr-ods9", "QI")[1], fr)

    def test_missing_optional_catalog_keeps_default(self):
        current = self.handler.lexicon_database
        try:
            self.handler.lexicon_database = Path("/nonexistent/lexicons.sqlite")
            self.check(None, "CAT", display="CAT")
            status, meta = self.get("lexicons")
            self.assertEqual(status, 200, meta)
            self.assertEqual([row["id"] for row in meta["lexicons"]], ["en-local"])
            self.assertFalse(meta["imported"])
        finally:
            self.handler.lexicon_database = current
