import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.source = Path(scratch.name) / "words.txt"
        self.database = self.source.with_name("dictionary.sqlite")

    def build(self):
        return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("bootstrap_dictionary.py")),
                               str(self.source), "--output", str(self.database)],
                              capture_output=True, text=True, timeout=5)

    def test_mixed_case_duplicates_and_existing_output(self):
        self.source.write_bytes(b"cat\r\nDOG\r\ncAT\r\nact")
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT position, word FROM dictionary ORDER BY position").fetchall(),
                             [(1, "CAT"), (2, "DOG"), (3, "ACT")])
        original = self.database.read_bytes()
        self.source.write_bytes(b"QUIT\n")
        self.assertIn("refusing to replace", self.build().stderr)
        self.assertEqual(self.database.read_bytes(), original)

    def test_invalid_and_empty_inputs_leave_no_database(self):
        for entries, message in ((b"", "empty"), (b"CAT\n\n", "line 2"), (b"CAT\nCA'T", "line 2"),
                                 (b"CAF\xc3\x89\n", "ascii")):
            with self.subTest(entries=entries):
                self.source.write_bytes(entries)
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertFalse(self.database.exists())


if __name__ == "__main__":
    unittest.main()
