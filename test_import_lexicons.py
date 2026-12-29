import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from import_lexicons import import_catalog
from lexicon_store import normalize, open_store


class LexiconImportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "source"
        self.root.mkdir()
        self.database = self.root.with_name("catalog.sqlite")
        self.manifest = []

    def add_list(self, language, filename, data, count):
        directory = language.lower()
        path = self.root / directory / filename
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        self.manifest.append(f"| [{language}]({directory}) | {filename} | "
                             f"[`{filename}`]({directory}/{filename}) | {count} | [Local](https://example.com/) |")
        (self.root / "README.md").write_text("\n".join(self.manifest), encoding="utf-8")
        return path

    def test_first_spelling_and_language_sensitive_lookup_keys(self):
        data = "AĞA\nağa\nağa\nısı\na'lı\nse\u0301\n\x00".encode()
        self.add_list("Turkish", "tla.txt", data, 7)
        audit = import_catalog(self.root, self.database)["lexicons"][0]
        self.assertEqual(audit["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(audit["records"], 3)
        self.assertEqual(audit["exact_duplicates"], 1)
        self.assertEqual(audit["case_key_collisions"], 1)
        self.assertEqual(audit["rejected"], 2)
        self.assertEqual(audit["normalized_sha256"], hashlib.sha256("a'lı\nağa\nısı".encode()).hexdigest())
        with open_store(self.database) as db:
            self.assertEqual(db.execute("SELECT word, COALESCE(spelling, word), tile FROM words "
                                        "WHERE word IN (?, ?) ORDER BY word",
                                        (normalize("AĞA", "tr"), normalize("ISI", "tr"))).fetchall(),
                             [("ağa", "AĞA", 1), ("ısı", "ısı", 1)])
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM words")
        self.assertEqual(normalize("I\u0307STANBUL", "tr"), "istanbul")
        self.assertEqual(normalize("STRAẞE", "de"), "straße")
        self.assertEqual(normalize("STRAßE", "de"), "straße")
        self.assertNotEqual(normalize("STRASSE", "de"), normalize("STRAẞE", "de"))
        self.assertEqual(normalize("E\u0301", "fr"), "é")
        self.assertEqual(normalize("İ", "en"), "İ")

    def test_punctuation_is_preserved_but_not_counted_as_letters(self):
        self.add_list("Catalan", "disc.txt", "col·legi\ncollegi\nco·llegi".encode(), 3)
        self.add_list("Persian", "persian.txt", "آب انبار\nآب\nکشف الا´ یات".encode(), 3)
        self.add_list("Persian", "moteradef-motezad.txt", "آب\u200cانبار".encode(), 1)
        report = import_catalog(self.root, self.database)
        self.assertEqual(report["records"], 6)
        with open_store(self.database) as db:
            self.assertEqual(db.execute("SELECT id, word FROM words JOIN lexicons ON number = lexicon_id "
                                        "WHERE tile = 0 ORDER BY id, word").fetchall(),
                             [("ca-disc", "col·legi"), ("fa-moteradef-motezad", "آب\u200cانبار"),
                              ("fa-persian", "آب انبار"), ("fa-persian", "کشف الا´ یات")])

    def test_invalid_utf8_does_not_replace_previous_catalog(self):
        path = self.add_list("French", "ods9.txt", "été".encode(), 1)
        import_catalog(self.root, self.database)
        path.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, r"french/ods9.txt:1: invalid UTF-8"):
            import_catalog(self.root, self.database)
        with open_store(self.database) as db:
            self.assertEqual(db.execute("SELECT word FROM words").fetchall(), [("été",)])


if __name__ == "__main__":
    unittest.main()
