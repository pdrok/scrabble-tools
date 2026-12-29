"""Build the default English SQLite dictionary from a local word list."""

import argparse
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_OUTPUT = Path(__file__).resolve().with_name("dictionary.sqlite")
WORD = re.compile(r"[A-Za-z]+")


def _entries(words):
    seen = set()
    for line_number, line in enumerate(words, 1):
        word = line.strip()
        if not WORD.fullmatch(word):
            raise ValueError(f"line {line_number}: expected one word using only ASCII letters A–Z")
        word = word.upper()
        if word not in seen:
            seen.add(word)
            yield len(seen), word


def _build(source, output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"refusing to replace {output}")
    with source.open(encoding="ascii") as words, TemporaryDirectory(dir=output.parent) as scratch:
        staging = Path(scratch) / "dictionary.sqlite"
        with closing(sqlite3.connect(staging)) as db, db:
            db.execute("CREATE TABLE dictionary (position INTEGER PRIMARY KEY, word TEXT NOT NULL)")
            count = db.executemany("INSERT INTO dictionary VALUES (?, ?)", _entries(words)).rowcount
            if not count:
                raise ValueError("the source word list is empty")
        # Publish the finished database without replacing an existing file, even on a race.
        os.link(staging, output)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="ASCII text file with one English word per line")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="new SQLite path (default: dictionary.sqlite next to this script)")
    args = parser.parse_args()
    try:
        count = _build(args.source, args.output)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Dictionary setup failed: {error}\n")
    print(f"Imported {count:,} words into {args.output}")


if __name__ == "__main__":
    main()
