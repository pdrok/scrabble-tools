"""Lexicon-scoped queries for the imported, Unicode word lists."""

from collections import Counter
from dataclasses import dataclass
from unicodedata import category

from board_solver import SortedLexicon, lexicon_lock
from lexicon_store import normalize
from tile_rules import rules_for

DEFAULT_ID = "en-local"
NO_LETTER_MODES = {
    "fa": "This Persian list includes phrases or compounds; no compatible tile segmentation is configured.",
}
UNSCORED = {
    "ca": "Catalan letter searches do not segment NY, L·L or QU as game tiles. Use spelling lookup for L·L entries.",
    "en": "This is a Words With Friends list; its tile and board rules are not configured.",
    "de": "Original spellings include ß and accents without direct tiles. No spelling substitutions are made.",
    "es": "Spanish CH, LL and RR may use a single tile. Letter searches here count characters, not game tiles.",
    "ro": "Romanian competition tiles are unaccented. Use a LOC edition without diacritics for scored play.",
    "nl": "OpenTaal is a general spelling list; no Dutch game rules are assigned to it.",
    "tr": "No compatible Turkish game rules are configured for this list.",
}


class InputError(ValueError):
    def __init__(self, message, field=None, status=400):
        super().__init__(message)
        self.field = field
        self.status = status


@dataclass(frozen=True)
class Edition:
    number: int
    id: str
    locale: str
    language: str
    edition: str
    source: str | None
    license: str | None
    note: str | None
    records: int | None
    normalized_sha256: str | None = None

    @property
    def rules(self):
        return rules_for(self.id, self.locale)

    def describe(self):
        rules = self.rules
        reason = NO_LETTER_MODES.get(self.locale)
        if reason is None:
            if rules is None:
                reason = UNSCORED.get(self.locale, "No compatible game rules are configured for this list.")
        return {"id": self.id, "locale": self.locale, "language": self.language, "edition": self.edition,
                "source": self.source, "license": self.license, "note": self.note, "records": self.records,
                "letters": self.locale not in NO_LETTER_MODES, "scoring": rules is not None,
                "board": bool(rules and rules.board), "rules": rules.label if rules else None,
                "rules_source": rules.source if rules else None, "blank_only": rules.blank_only if rules else "",
                "tile_points": dict(rules.points) if rules else None, "reason": reason}


DEFAULT_EDITION = Edition(0, DEFAULT_ID, "en", "English", "Local dictionary (default)", None, None,
                          "Locally supplied English word list; edition unverified.", None)


def editions(connection, identifier=None):
    query = "SELECT number,id,locale,language,edition,source,license,note,records,normalized_sha256 FROM lexicons"
    rows = (connection.execute(query + " ORDER BY number") if identifier is None else
            connection.execute(query + " WHERE id=?", (identifier,)))
    return map(lambda row: Edition(*row), rows)


class Search:
    def __init__(self, connection, edition, page_window, page_size):
        self.connection = connection
        self.edition = edition
        self.page_window = page_window
        self.page_size = page_size
        rules = edition.rules
        self.points = {normalize(letter, edition.locale): value for letter, value in rules.points} if rules else None
        self.blank_only = frozenset(normalize(rules.blank_only, edition.locale)) if rules else frozenset()
        self.alphabet = frozenset(self.points or ()) | self.blank_only

    def text(self, raw, field=None, *, letters=False, extras="", rack=False):
        value = normalize(raw.strip(), self.edition.locale)
        if not value:
            raise InputError("Enter at least one letter or blank tile." if rack else "Enter a word or part of a word.", field)
        if letters:
            valid = all(char in extras or char.isalpha() and (
                not self.alphabet or char in self.alphabet and (not rack or char not in self.blank_only))
                for char in value)
        else:
            punctuation = {"fa": " .´\u200c", "tr": "'", "ca": "·"}.get(self.edition.locale, "")
            valid = all(char.isalpha() or category(char).startswith("M") or char in punctuation for char in value)
        if not valid:
            message = "Use letters from this tile set" if self.alphabet and letters else "Use letters from the selected word list"
            if rack:
                message += " and ? for blanks"
            elif extras:
                message += f" and {extras} for empty squares"
            raise InputError(message + ".", field)
        if rack:
            if len(value) > 7:
                raise InputError("Enter at most seven letters, including blanks.", field)
            if value.count("?") > 2:
                raise InputError("Use at most two ? blank tiles.", field)
        return value

    def letter_modes(self):
        if reason := NO_LETTER_MODES.get(self.edition.locale):
            raise InputError(reason, status=422)

    def sort(self, params, default):
        value = single(params, "sort", default)
        if value not in {"az", "length", "points"}:
            raise InputError("Choose points, length, or alphabetical order to sort.")
        return "az" if value == "points" and self.points is None else value

    def face_points(self, word):
        if self.points is not None and all(char in self.points for char in word):
            return sum(map(self.points.__getitem__, word))
        return None

    def check(self, term):
        row = self.connection.execute(
            "SELECT COALESCE(spelling,word) FROM words WHERE lexicon_id=? AND word=?",
            (self.edition.number, term),
        ).fetchone()
        return {"word": row[0] if row else term, "found": row is not None}

    def rows(self, where, params, *, tiles=False):
        tile = " AND tile=1" if tiles else ""
        return self.connection.execute(
            f"SELECT word, COALESCE(spelling,word) FROM words WHERE lexicon_id=?{tile} AND {where}",
            (self.edition.number, *params),
        )

    def spelling_page(self, term, page, sort, word_list=None):
        prefix = "lexicon_id=?"
        params = (self.edition.number,)
        if word_list == "two-letter":
            prefix += " AND tile=1 AND length(word)=2"
        elif word_list == "q-without-u":
            if self.edition.locale != "en":
                raise InputError("Q without U is available for English word lists only.", status=422)
            prefix += " AND instr(word, 'q')>0 AND instr(word,'u')=0"
        elif word_list is None:
            prefix += " AND instr(word,?)>0"
            params += (term,)
        else:
            raise InputError("Choose a word list to browse.")
        total, = self.connection.execute(f"SELECT count(*) FROM words WHERE {prefix}", params).fetchone()
        page, pages, offset = self.page_window(total, page)
        order = {"az": "word", "length": "length(word) DESC,word", "points": "tile_points(word) DESC,word"}[sort]
        if sort == "points":
            self.connection.create_function("tile_points", 1, self.face_points, deterministic=True)
        match_order = "(word=?) DESC," if term else ""
        rows = [{"word": spelling, "points": self.face_points(word), "blanks": [], "exact": word == term}
                for word, spelling in self.connection.execute(
                    f"SELECT word,COALESCE(spelling,word) FROM words WHERE {prefix} "
                    f"ORDER BY {match_order}{order} LIMIT ? OFFSET ?",
                    (*params, *((term,) if term else ()), self.page_size, offset))] if total else []
        result = {"words": rows, "page": page, "pages": pages, "offset": offset, "total": total}
        result.update({"list": word_list} if word_list else {"query": term})
        return result

    def play(self, key, spelling, available, blanks, fixed=0):
        used = Counter()
        blank_positions = []
        points = 0
        for i, char in enumerate(key):
            if self.alphabet and char not in self.alphabet:
                return None
            if fixed & (1 << i):
                continue
            if used[char] < available[char]:
                used[char] += 1
                if self.points is not None:
                    points += self.points[char]
            elif len(blank_positions) < blanks:
                blank_positions.append(i)
            else:
                return None
        return {"word": spelling, "points": points if self.points is not None else None, "blanks": blank_positions}

    def rack_words(self, rack, sort, *, pattern, starts, ends, length, seven):
        if seven and (len(rack) != 7 or pattern and pattern.count("_") != 7 or not pattern and length not in (None, 7)):
            return []
        if pattern and (pattern.count("_") > len(rack) or length and length != len(pattern)):
            return []
        size = len(pattern) or length or (7 if seven else None)
        if size and (max(len(starts), len(ends)) > size or not pattern and size > len(rack)):
            return []
        conditions = ["length(word)=?" if size else "length(word)<=?"]
        params = [size or len(rack)]
        for glob in (pattern.replace("_", "?"), starts + "*" if starts else "", "*" + ends if ends else ""):
            if glob:
                conditions.append("word GLOB ?")
                params.append(glob)
        available = Counter(rack)
        blanks = available.pop("?", 0)
        fixed = sum(1 << i for i, letter in enumerate(pattern) if letter != "_")
        matches = [(key, row) for key, spelling in self.rows(" AND ".join(conditions), params, tiles=True)
                   if (row := self.play(key, spelling, available, blanks, fixed)) is not None]
        matches.sort(key=lambda pair: (not pattern and len(pair[0]) != len(rack), order_key(pair, sort)))
        return [row for _, row in matches]

    def extensions(self, term, rack, page, sort):
        available = Counter(rack)
        blanks = available.pop("?", 0)
        size = len(term)
        matches = []
        for key, spelling in self.rows("length(word) BETWEEN ? AND ? AND instr(word,?)>0",
                                       (size + 1, size + len(rack), term), tiles=True):
            start = key.index(term)
            fixed = ((1 << size) - 1) << start
            if (row := self.play(key, spelling, available, blanks, fixed)) is not None:
                matches.append((key, dict(row, base_start=start, base_length=size)))
        matches.sort(key=lambda pair: order_key(pair, sort))
        page, pages, offset = self.page_window(len(matches), page)
        return {"query": term, "rack": rack, "words": [row for _, row in matches[offset:offset + self.page_size]],
                "page": page, "pages": pages, "offset": offset, "total": len(matches)}

    def hooks(self, term, rack, sort):
        front, back = [], []
        found = self.check(term)["found"]
        if found:
            for key, spelling in self.rows("length(word)=? AND (word GLOB ? OR word GLOB ?)",
                                           (len(term) + 1, "?" + term, term + "?"), tiles=True):
                if self.alphabet and not self.alphabet.issuperset(key):
                    continue
                for group, index, matches, start in ((front, 0, key.endswith(term), 1),
                                                      (back, len(key) - 1, key.startswith(term), 0)):
                    if not matches:
                        continue
                    letter = key[index]
                    points, tile, blanks = self.face_points(letter), None, []
                    if rack:
                        if letter in rack:
                            tile = "letter"
                        elif "?" in rack:
                            tile, points, blanks = "blank", 0 if self.points is not None else None, [index]
                        else:
                            tile, points = "unavailable", None
                    group.append((key, {"word": spelling, "points": points, "tile": tile, "blanks": blanks,
                                        "base_start": start, "base_length": len(term)}))
        for group in front, back:
            group.sort(key=lambda pair: order_key(pair, sort))
        return {"query": term, "rack": rack, "found": found,
                "front": [row for _, row in front], "back": [row for _, row in back]}

    def board_spelling(self, moves):
        keys = sorted({normalize(word, self.edition.locale) for move in moves for word, *_ in move["words"]})
        if not keys:
            return moves
        placeholders = ",".join("?" for _ in keys)
        words = dict(self.rows(f"word IN ({placeholders})", keys))

        def spell(word):
            return words[normalize(word, self.edition.locale)]

        return [dict(move, word=spell(move["word"]), words=[(spell(word), *score) for word, *score in move["words"]])
                for move in moves]


def single(params, name, default="", field=None):
    values = params.get(name, [default])
    if len(values) != 1:
        raise InputError(f"Enter one value for {name}.", field)
    return values[0]


def order_key(pair, order):
    key, row = pair
    if order == "points":
        score = row["points"]
        return score is None, -(score or 0), key
    if order == "length":
        return -len(key), key
    return key


# Keep one imported prefix index resident; ongoing solves hold their own references.
_board_cache = None


def game_lexicon(connection, edition):
    global _board_cache
    rules = edition.rules
    cache_key = (edition.id, edition.normalized_sha256, rules)
    with lexicon_lock:
        if _board_cache is not None and _board_cache[0] == cache_key:
            return _board_cache[1]
        alphabet = frozenset(letter for letter, _ in rules.points) | frozenset(rules.blank_only)
        rows = connection.execute("SELECT word FROM words WHERE lexicon_id=? AND tile=1 AND length(word) BETWEEN 2 AND 15",
                                  (edition.number,))
        lexicon = SortedLexicon(key for (word,) in rows if len(key := word.upper()) == len(word) and alphabet.issuperset(key))
        _board_cache = cache_key, lexicon
        return lexicon
