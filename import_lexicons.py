"""Build a separate, local SQLite catalog from the scrabble-dictionaries archive."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import is_normalized

from lexicon_store import LEXICON_DATABASE, normalize

SOURCE_DIRECTORY = LEXICON_DATABASE.parent.with_name("scrabble-dictionaries")
LOCALES = {
    "Catalan": "ca", "Dutch": "nl", "English": "en", "French": "fr", "German": "de",
    "Icelandic": "is", "Italian": "it", "Norwegian": "nb", "Persian": "fa", "Polish": "pl",
    "Romanian": "ro", "Spanish": "es", "Turkish": "tr",
}
MANIFEST_ROW = re.compile(
    r"^\|\s*(?:\[([^]]+)\]\(([^)]+)\))?\s*\|\s*([^|]+?)\s*\|\s*"
    r"\[`([a-z0-9.-]+\.txt)`\]\(([a-z]+/[a-z0-9.-]+\.txt)\)\s*\|\s*"
    r"([0-9,]+)\s*\|\s*([^|]+?)\s*\|$"
)
MANIFEST_LINK = re.compile(r"\[[^]]+\]\((https?://[^)]+)\)")

# Notes and more precise source links from the archive's per-language documentation.
_SCRABBLE_WORDS = "https://github.com/scrabblewords/scrabblewords/blob/1170d075c02cb534aa0874c8edb246fc7343da58/words"
_LOOKUP = "https://github.com/kord/scrabble-lookup/blob/f19fc4766ab630fcb3fbbf6200bcf46aa057b21b/data"
_DOLPH = "https://github.com/dolph/dictionary/blob/233d25a56b9ac8bef906916ccf091a976995cce0"
_SHARP = "https://github.com/xavave/Sharp-Scrabble-Solver/blob/5ec94d67d599abbd5d5a71defef03c790b875dbf"
_FILE = "https://github.com/falquiboy/scrabble-words-validator/blob/65631db381292bd7d2d64a52746226d13bab2ea0"
_NETSKRAFL = "https://github.com/mideind/Netskrafl/blob/master/resources"
SOURCE_DETAILS = {
    "ca-disc": "https://github.com/jmontane/disc/blob/main/sortida.txt",
    "de-german": "https://github.com/hippler/german-wordlist/blob/master/words.txt",
    "de-german-original-spelling": "https://github.com/hippler/german-wordlist/blob/master/words",
    "en-cd": f"{_SCRABBLE_WORDS}/British/CD.txt",
    "en-csw12": f"{_SCRABBLE_WORDS}/British/CSW12.txt",
    "en-csw15": f"{_SCRABBLE_WORDS}/British/CSW15.txt",
    "en-csw19": f"{_SCRABBLE_WORDS}/British/CSW19.txt",
    "en-csw22": f"{_LOOKUP}/CSW22.txt",
    "en-csw24": (f"{_LOOKUP}/CSW22.txt with changes from "
                 "https://github.com/kord/scrabble-lookup/tree/f19fc4766ab630fcb3fbbf6200bcf46aa057b21b/data/csw-diffs"),
    "en-enable": f"{_DOLPH}/enable1.txt",
    "en-enable2k": "https://github.com/danvk/hybrid-boggle/blob/1a87cec388c82b2e0957ea205921bc56ab426dc3/wordlists/enable2k.txt",
    "en-ospd": f"{_DOLPH}/ospd.txt",
    "en-oswi": f"{_SCRABBLE_WORDS}/British/OSWI.txt",
    "en-popular": f"{_DOLPH}/popular.txt",
    "en-sowpods": f"{_LOOKUP}/sowpods.txt",
    "en-twl06": f"{_LOOKUP}/twl06.txt",
    "en-webster-second": f"{_DOLPH}/unix-words",
    "en-words-with-friends": f"{_SCRABBLE_WORDS}/North-American/WWF.txt",
    "en-wow24": "https://wordgameplayers.org/wp-content/uploads/2024/03/FINAL-WOW24-Full-Alphabetical.txt",
    "en-yawl": "https://github.com/elasticdog/yawl/blob/86875d75eec0cb6a4e098247151a8a25266e2266/yawl-0.3.2.03/word.list",
    "es-file-2017": f"{_FILE}/spanish_words_normalized.txt",
    "es-file-2017-dem": f"{_FILE}/scripts/lexicon/FILE2017-DEM-FEMELEX-RC4.txt",
    "es-file-2027-rc1": f"{_FILE}/scripts/lexicon/FILE2027-RC1.txt",
    "fa-moteradef-motezad": "https://github.com/MansourM/persian-to-persian-dictionary/blob/main/moteradef-motezad/dictionary-words-only.txt",
    "fa-persian": "https://github.com/MansourM/persian-to-persian-dictionary/blob/main/moein/words.txt",
    "fr-ods4": f"{_SCRABBLE_WORDS}/French/ODS4.txt",
    "fr-ods5": f"{_SCRABBLE_WORDS}/French/ODS5.txt",
    "fr-ods6": f"{_SHARP}/Dawg/Resources/dico_dawgODS6.txt",
    "fr-ods7": f"{_SHARP}/DawgBuilder/ODS7.txt",
    "fr-ods8": "https://github.com/Thecoolsim/French-Scrabble-ODS8/blob/417bd2673e4ba688666301ffc44850939c60aa4b/French%20ODS%20dictionary.txt",
    "fr-ods9": f"{_SHARP}/dico-sources/liste_alpha_ODS9.txt",
    "is-netskrafl": (f"{_NETSKRAFL}/ordalisti.full.sorted.txt plus {_NETSKRAFL}/ordalisti.add.txt "
                     f"and excluding {_NETSKRAFL}/ordalisti.remove.txt"),
    "it-zinga": f"{_SCRABBLE_WORDS}/Italian/ZINGA.txt",
    "nl-opentaal": "https://github.com/OpenTaal/opentaal-wordlist/blob/master/wordlist.txt",
    "tr-kelimelik": "Email from the creator of https://scrabblecozucu.com/",
    "tr-tla": ("https://github.com/kkrypt0nn/wordlists/blob/7d99bf082d4413d8dcabeefec1de90858f713997/wordlists/languages/turkish.txt "
               "plus https://github.com/kamilmielnik/scrabble-dictionaries/blob/bbc183b5a3fb9f5d522080301a48c7b136d5efa2/turkish/turkish.txt"),
}
for stem in ("nswl2018", "nswl2020", "nswl2023", "nwl2018", "nwl2020", "nwl2023", "ospd4", "ospd4.1", "ospd5",
             "otcwl2014", "otcwl2016", "owl", "owl2.1", "sswl2015", "sswl2016"):
    SOURCE_DETAILS[f"en-{stem}"] = f"{_SCRABBLE_WORDS}/North-American/{stem.upper()}.txt"

LICENSES = {
    "en-enable": "Public domain (source collection documentation)",
    "en-enable2k": "Public domain (source collection documentation)",
    "en-yawl": "Public domain (source collection documentation)",
    "nb-nsf2026": "Copyright Norsk Scrabbleforbund; license not stated in source collection",
}
EDITION_DETAILS = {
    "en-sowpods": "Collins Scrabble Words 2007 (SOWPODS / CSW07)",
    "en-ospd": "Official Scrabble Players Dictionary (OSPD; edition unspecified)",
    "is-netskrafl": "Netskrafl",
    "pl-sjp": "SJP.PL (2026-12-04)",
    "ro-loc-6.0": "LOC 6.0 (unofficial revisions)",
    "ro-loc-reduse-6.0": "LOC 6.0 without diacritics (unofficial revisions)",
}
NOTES = {
    "ca-disc": "DIEC-based game list; retains ela geminada (l·l). The archive drops upstream fields after |.",
    "de-german": "Tanglet spelling variant; the archive separately supplies the original-spelling list.",
    "de-german-original-spelling": "Tanglet list retaining ß and accents.",
    "en-cd": "British list of up to nine letters; CD is not expanded by the source.",
    "en-csw22": "Also known as CSW21.",
    "en-csw24": "The archive applies documented additions and removals to its CSW22 source.",
    "en-ospd5": "Source copy contains no words longer than twelve letters.",
    "en-popular": "ENABLE words in Wiktionary frequency lists; not a game dictionary.",
    "en-sowpods": "Archive's CSW07 copy includes two entries missing from another copy cited in its README.",
    "en-webster-second": "Unix list based on Webster's 1934 second edition; excludes capitalized words and has few inflections.",
    "en-words-with-friends": "2013 game dictionary, based on ENABLE; not a Scrabble edition.",
    "en-yawl": "Version 0.3.2 from 2008, combining ENABLE and British words.",
    "es-file-2017": "The archive expands upstream Ç/K/W single-letter encodings to ch/ll/rr.",
    "es-file-2017-dem": "August 2026 release candidate. The archive removes brackets around upstream digraphs.",
    "es-file-2027-rc1": "August 2026 release candidate, not the final edition. The archive removes digraph brackets.",
    "fa-moteradef-motezad": "General dictionary index retaining zero-width non-joiners and diacritics.",
    "fa-persian": "General dictionary index retaining spaces, dotted abbreviations, diacritics, and two U+00B4 entries.",
    "fr-ods6": "The archive has already unpacked the upstream word graph and its first two header lines are not present.",
    "is-netskrafl": "Derived from BÍN; excludes proper names, abbreviations and known incorrect spellings; two to fifteen letters.",
    "it-zinga": "The source does not identify the underlying edition.",
    "nb-nsf2026": "Complete Bokmål list; includes words longer than a standard board.",
    "nl-opentaal": "General spelling list, not a game dictionary; retains some lowercase abbreviations and letter names.",
    "ro-loc-6.0": "Dexonline revisions not incorporated into the official LOC 5.0.",
    "tr-kelimelik": "Approximation of the game dictionary, received 23 February 2026.",
    "tr-tla": "2022 TDK-derived list with 2024 additions, including abbreviations, proper nouns and inflections with apostrophes.",
}

FORMAT = (
    "Read only the manifest's prepared UTF-8 headword files, split on LF; never fetch or reprocess upstream sources. "
    "No local headers or comments are declared, so no lines are skipped as such. Inflections are ordinary entries; "
    "no stemming, diacritic or punctuation folding, or additional words. Non-NFC or invalid spellings are rejected, "
    "invalid UTF-8 aborts, and for a matching lookup key the first source spelling wins. Exact duplicates and "
    "different spellings of the same key are counted separately. The normalized SHA-256 is over unique UTF-8 keys "
    "in binary order separated by LF (no trailing LF). Unstated licenses are not permission to redistribute."
)
EXCLUDED = ("README and language documentation", "CI and repository metadata", "build manifests and archive maintenance scripts")

SCHEMA = """
CREATE TABLE lexicons (
    number INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    locale TEXT NOT NULL,
    language TEXT NOT NULL,
    edition TEXT NOT NULL,
    source TEXT NOT NULL,
    license TEXT,
    note TEXT,
    sha256 TEXT NOT NULL,
    records INTEGER NOT NULL,
    duplicates INTEGER NOT NULL,
    rejected INTEGER NOT NULL,
    comments INTEGER NOT NULL,
    headers INTEGER NOT NULL,
    normalized_sha256 TEXT NOT NULL
);
CREATE TABLE words (
    lexicon_id INTEGER NOT NULL REFERENCES lexicons(number),
    word TEXT NOT NULL,
    spelling TEXT,
    tile INTEGER NOT NULL CHECK (tile IN (0, 1)),
    PRIMARY KEY (lexicon_id, word)
) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Source:
    path: Path
    locale: str
    language: str
    edition: str
    source: str
    license: str | None
    note: str | None
    expected_records: int

    @property
    def id(self):
        return f"{self.locale}-{self.path.stem}"


def read_inventory(root):
    """The local archive's manifest is the authority for file identity and counts."""
    sources = {}
    files = set()
    language = directory = None
    with (root / "README.md").open(encoding="utf-8") as manifest:
        for line in manifest:
            match = MANIFEST_ROW.fullmatch(line.rstrip("\n"))
            if not match:
                continue
            group, group_dir, name, relative, edition_count, origin = (
                match[1], match[2], match[4], match[5], match[6], match[7]
            )
            if group:
                language, directory = group, group_dir
            path = Path(relative)
            if language not in LOCALES or path.parent != Path(directory) or path.name != name:
                raise ValueError(f"Invalid manifest language or path: {relative}")
            locale = LOCALES[language]
            identifier = f"{locale}-{path.stem}"
            if identifier in sources or identifier == "en-local":
                raise ValueError(f"Duplicate or reserved lexicon ID: {identifier}")
            link = MANIFEST_LINK.fullmatch(origin)
            note = NOTES.get(identifier)
            if locale == "ro":
                variety = path.stem.removeprefix("loc-")
                archive = path.stem if variety.startswith("reduse-") else f"loc-flexiuni-{variety}"
                origin = f"https://dexonline.ro/static/download/scrabble/{archive}.zip"
                if variety.startswith("reduse-"):
                    note = "Diacritics removed by the archive's source; contains only two- to fifteen-letter forms."
            else:
                origin = SOURCE_DETAILS.get(identifier, link[1] if link else origin)
            sources[identifier] = Source(path, locale, language, EDITION_DETAILS.get(identifier, match[3]),
                                         origin, LICENSES.get(identifier), note, int(edition_count.replace(",", "")))
            files.add(path)
    actual = {path.relative_to(root) for path in root.glob("*/*.txt") if path.is_file()}
    if not sources or files != actual:
        missing = ", ".join(map(str, sorted(files - actual))) or "none"
        extra = ", ".join(map(str, sorted(actual - files))) or "none"
        raise ValueError(f"Word lists do not match the manifest (missing: {missing}; unlisted: {extra})")
    return [sources[identifier] for identifier in sorted(sources)]


_ELA_GEMINADA = re.compile(r"(?<=l)·(?=l)")
_PERSIAN_MARKS = frozenset("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0653\u0654\u0655\u0656\u0657\u0658\u0659\u065a\u065b\u065c\u065d\u065e\u065f")
_NON_LETTERS = {
    "fa-persian": _PERSIAN_MARKS | frozenset(" .´"),
    "fa-moteradef-motezad": _PERSIAN_MARKS | frozenset("\u200c"),
}


def accepts_punctuation(identifier, spelling):
    if not spelling or spelling != spelling.strip():
        return False
    if identifier == "ca-disc":
        return _ELA_GEMINADA.sub("", spelling).isalpha()
    if identifier == "tr-tla":
        return all(part.isalpha() for part in spelling.split("'"))
    allowed = _NON_LETTERS.get(identifier)
    return allowed is not None and all(char in allowed or char.isalpha() for char in spelling)


_MISSING = object()
_BATCH_SIZE = 16_384


def read_words(root, source):
    """Read raw lines once and keep one (the first) original for each lookup key."""
    entries = {}
    collisions = set()
    raw_sha = hashlib.sha256()
    rejected = Counter()
    samples = []
    exact_duplicates = case_collisions = case_normalized = line_number = 0
    identifier = source.id
    with (root / source.path).open("rb") as wordlist:
        for line_number, raw_line in enumerate(wordlist, 1):
            raw_sha.update(raw_line)
            try:
                raw = raw_line.removesuffix(b"\n").decode("utf-8", errors="strict")
            except UnicodeDecodeError as error:
                raise ValueError(f"{source.path}:{line_number}: invalid UTF-8 at byte {error.start + 1}") from error
            if not raw.isalpha() and not accepts_punctuation(identifier, raw):
                reason = "not a spelling allowed by the source format"
            elif not is_normalized("NFC", raw):
                reason = "not NFC"
            else:
                word = normalize(raw, source.locale)
                spelling = raw if word != raw else None
                case_normalized += spelling is not None
                first = entries.get(word, _MISSING)
                if first is _MISSING:
                    entries[word] = spelling
                elif first == spelling or raw in collisions:
                    exact_duplicates += 1
                else:
                    collisions.add(raw)
                    case_collisions += 1
                continue
            rejected[reason] += 1
            if len(samples) < 10:
                samples.append({"line": line_number, "reason": reason})
    if line_number != source.expected_records:
        raise ValueError(f"{source.path}: manifest records {source.expected_records:,} lines; found {line_number:,}")
    return entries, {
        "sha256": raw_sha.hexdigest(), "input_records": line_number, "records": len(entries),
        "duplicates": exact_duplicates + case_collisions, "exact_duplicates": exact_duplicates,
        "case_key_collisions": case_collisions, "case_normalized": case_normalized,
        "rejected": sum(rejected.values()), "rejection_reasons": dict(rejected), "rejection_samples": samples,
        "comments": 0, "headers": 0,
    }


def store_source(db, root, number, source):
    entries, stats = read_words(root, source)
    keys = sorted(entries)
    digest = hashlib.sha256()
    for start in range(0, len(keys), _BATCH_SIZE):
        if start:
            digest.update(b"\n")
        digest.update("\n".join(keys[start:start + _BATCH_SIZE]).encode("utf-8"))
    stats.update({"normalized_sha256": digest.hexdigest(), "id": source.id, "file": source.path.as_posix(),
                  "locale": source.locale, "language": source.language, "edition": source.edition,
                  "source": source.source, "license": source.license, "note": source.note})
    db.execute(
        "INSERT INTO lexicons (number, id, locale, language, edition, source, license, note, sha256, records, "
        "duplicates, rejected, comments, headers, normalized_sha256) "
        "VALUES (:number, :id, :locale, :language, :edition, :source, :license, :note, :sha256, :records, "
        ":duplicates, :rejected, :comments, :headers, :normalized_sha256)",
        {"number": number, **stats},
    )

    def rows():
        nonlocal tile_records
        for word in keys:
            spelling = entries[word]
            tile = word.isalpha() and (spelling is None or len(spelling) == len(word) and spelling.isalpha())
            tile_records += tile
            yield number, word, spelling, tile

    tile_records = 0
    db.executemany("INSERT INTO words (lexicon_id, word, spelling, tile) VALUES (?, ?, ?, ?)", rows())
    stats["simple_letter_records"] = tile_records
    return stats


def import_catalog(root, destination):
    """Publish only a finished catalog; never write to the archive or original dictionary."""
    root, destination = root.resolve(), destination.resolve()
    if destination.is_relative_to(root) or destination in (
        LEXICON_DATABASE.with_name("dictionary.sqlite"), LEXICON_DATABASE.with_name("dictionary.txt")
    ):
        raise ValueError("The catalog output must be separate from the source archive and default dictionary")
    sources = read_inventory(root)
    report = []
    with TemporaryDirectory(dir=destination.parent, prefix=f".{destination.name}-") as directory:
        temporary = Path(directory) / destination.name
        with closing(sqlite3.connect(temporary)) as db:
            # This directory is private and no reader can see the build in progress.
            db.execute("PRAGMA journal_mode = OFF")
            db.execute("PRAGMA synchronous = OFF")
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA cache_size = -65536")
            db.executescript(SCHEMA)
            with db:
                for number, source in enumerate(sources, 1):
                    report.append(store_source(db, root, number, source))
                db.execute("CREATE INDEX words_by_tile_length ON words(lexicon_id, tile, length(word))")
        temporary.chmod(0o600)
        with temporary.open("rb") as file:
            os.fsync(file.fileno())
        os.replace(temporary, destination)
    return {"lexicons": report, "format": FORMAT, "excluded": EXCLUDED,
            "records": sum(row["records"] for row in report)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=SOURCE_DIRECTORY,
                        help=f"local archive directory (default: {SOURCE_DIRECTORY})")
    parser.add_argument("--output", type=Path, default=LEXICON_DATABASE,
                        help=f"output SQLite file (default: {LEXICON_DATABASE})")
    parser.add_argument("--json", action="store_true", help="print the full machine-readable import report")
    args = parser.parse_args()
    try:
        report = import_catalog(args.source, args.output)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Import failed: {error}\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for row in report["lexicons"]:
            print(f"{row['id']:<25} {row['records']:>10,} words  "
                  f"({row['duplicates']:,} duplicates, {row['rejected']:,} rejected)")
        print(f"Imported {report['records']:,} words across {len(report['lexicons'])} lists into {args.output}")


if __name__ == "__main__":
    main()
