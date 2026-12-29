"""Run the local Scrabble tools."""

import argparse
import json
import re
import signal
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unicodedata import normalize
from urllib.parse import parse_qs, urlsplit

from board_solver import PREMIUMS, SIZE as BOARD_SIZE, RackConflict, dictionary_lexicon, solve
from lexicon_search import DEFAULT_EDITION, DEFAULT_ID, InputError, Search, editions, game_lexicon, single
from lexicon_store import LEXICON_DATABASE, open_store

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "dictionary.sqlite"
HOST, PORT = "127.0.0.1", 8000
DICTIONARY_PAGE_SIZE = 36
PAGE_NUMBER = re.compile(r"[1-9][0-9]{0,8}")
TILE_POINTS = {
    letter: points
    for points, letters in ((1, "AEILNORSTU"), (2, "DG"), (3, "BCMP"), (4, "FHVWY"),
                            (5, "K"), (8, "JX"), (10, "QZ"))
    for letter in letters
}
SORT_KEYS = {
    "points": lambda row: (-row["points"], row["word"]),
    "length": lambda row: (-len(row["word"]), row["word"]),
    "az": lambda row: row["word"],
}
BOARD_TILE_POINTS = tuple(TILE_POINTS.items())
SPELLING_ORDER = {"points": "tile_points(word) DESC, word", "length": "length(word) DESC, word", "az": "word"}
QUICK_LISTS = {"two-letter": "length(word) = 2", "q-without-u": "instr(word, 'Q') > 0 AND instr(word, 'U') = 0"}
ASSETS = {
    "/": ("index.html", "text/html"),
    "/dictionary": ("dictionary.html", "text/html"),
    "/board": ("board.html", "text/html"),
    "/how-to-play": ("how-to-play.html", "text/html"),
    "/board.js": ("board.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/dictionary.js": ("dictionary.js", "text/javascript"),
    "/word-result.js": ("word-result.js", "text/javascript"),
    "/lexicon-picker.js": ("lexicon-picker.js", "text/javascript"),
    "/fonts/barlow-condensed.woff2": ("fonts/barlow-condensed.woff2", "font/woff2"),
    "/fonts/share-tech-mono.woff2": ("fonts/share-tech-mono.woff2", "font/woff2"),
}


def normalize_rack(raw):
    rack = raw.strip()
    if not rack:
        raise ValueError("Enter at least one letter or blank tile.")
    if not re.fullmatch(r"[A-Za-z?]+", rack):
        raise ValueError("Use only A–Z letters and ? for blanks, with no spaces between tiles.")
    if len(rack) > 7:
        raise ValueError("Enter at most seven tiles, including blanks.")
    if rack.count("?") > 2:
        raise ValueError("Use at most two ? blank tiles.")
    return rack.upper()


def open_dictionary(database):
    return closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True))


def face_points(word):
    return sum(map(TILE_POINTS.__getitem__, word))


def scored_play(word, available, blanks, fixed=0):
    used = Counter()
    blank_positions = []
    points = 0
    # Consume real tiles left to right so repeated letters get stable blank positions.
    for i, letter in enumerate(word):
        if fixed & (1 << i):
            continue
        if used[letter] < available[letter]:
            used[letter] += 1
            points += TILE_POINTS[letter]
        elif len(blank_positions) < blanks:
            blank_positions.append(i)
        else:
            return None
    return {"word": word, "points": points, "blanks": blank_positions}


def playable_words(rack, database, sort, *, pattern, prefix, suffix, length, seven):
    if seven:
        if len(rack) != 7 or (pattern and pattern.count("_") != 7):
            return []
        if not pattern:
            if length and length != 7:
                return []
            length = 7
    if pattern and (pattern.count("_") > len(rack) or (length and length != len(pattern))):
        return []
    conditions = []
    values = []
    if pattern or length:
        size = len(pattern) or length
        if (not pattern and size > len(rack)) or max(len(prefix), len(suffix)) > size:
            return []
        conditions.append("length(word) = ?")
        values.append(size)
    else:
        conditions.append("length(word) <= ?")
        values.append(len(rack))
    for glob in (pattern.replace("_", "?"), prefix + "*" if prefix else "", "*" + suffix if suffix else ""):
        if glob:
            conditions.append("word GLOB ?")
            values.append(glob)

    available = Counter(rack)
    blanks = available.pop("?", 0)
    fixed = sum(1 << i for i, letter in enumerate(pattern) if letter != "_")
    matches = []
    where = " AND ".join(conditions)
    with open_dictionary(database) as connection:
        for (word,) in connection.execute(f"SELECT word FROM dictionary WHERE {where}", values):
            if (play := scored_play(word, available, blanks, fixed)) is not None:
                matches.append(play)
    key = SORT_KEYS[sort]
    if pattern:
        matches.sort(key=key)
    else:
        matches.sort(key=lambda row: (len(row["word"]) != len(rack), key(row)))
    return matches


def page_window(total, page):
    pages = max(1, (total + DICTIONARY_PAGE_SIZE - 1) // DICTIONARY_PAGE_SIZE)
    page = min(page, pages)
    return page, pages, (page - 1) * DICTIONARY_PAGE_SIZE


def requested_page(params):
    value = single(params, "page", "1")
    if not PAGE_NUMBER.fullmatch(value):
        raise InputError("Enter a positive page number.")
    return int(value)


def dictionary_page(term, page, database, sort, *, word_list=None):
    # The fixture stores uppercase A–Z words; the caller normalizes the term.
    if word_list:
        where, params = QUICK_LISTS[word_list], ()
        exact_first, exact_params = "", ()
    else:
        where, params = "instr(word, ?) > 0", (term,)
        exact_first, exact_params = "(word = ?) DESC, ", (term,)
    with open_dictionary(database) as connection:
        connection.execute("BEGIN")  # Use one read snapshot for the count and page.
        total, = connection.execute(
            f"SELECT COUNT(DISTINCT word) FROM dictionary WHERE {where}", params,
        ).fetchone()
        page, pages, offset = page_window(total, page)
        order = SPELLING_ORDER[sort]
        if sort == "points":
            connection.create_function("tile_points", 1, face_points, deterministic=True)
        words = [{"word": word, "points": face_points(word), "blanks": []} for (word,) in connection.execute(
            f"""SELECT word FROM dictionary WHERE {where}
                GROUP BY word ORDER BY {exact_first}{order} LIMIT ? OFFSET ?""",
            (*params, *exact_params, DICTIONARY_PAGE_SIZE, offset),
        )] if total else []
    result = {"page": page, "pages": pages, "offset": offset, "total": total, "words": words}
    if word_list:
        result["list"] = word_list
    else:
        result["query"] = term
    return result


def extension_page(term, rack, page, database, sort):
    available = Counter(rack)
    blanks = available.pop("?", 0)
    base_length = len(term)
    matches = []
    with open_dictionary(database) as connection:
        for (word,) in connection.execute(
            """SELECT DISTINCT word FROM dictionary
               WHERE length(word) BETWEEN ? AND ? AND instr(word, ?) > 0""",
            (base_length + 1, base_length + len(rack), term),
        ):
            # Any occurrence of the base leaves the same multiset of added letters.
            start = word.index(term)
            fixed = ((1 << base_length) - 1) << start
            if (play := scored_play(word, available, blanks, fixed)) is not None:
                matches.append(play)
    matches.sort(key=SORT_KEYS[sort])
    total = len(matches)
    page, pages, offset = page_window(total, page)
    return {"query": term, "rack": rack, "page": page, "pages": pages, "offset": offset,
            "total": total, "words": matches[offset:offset + DICTIONARY_PAGE_SIZE]}


def word_hooks(term, rack, database, sort):
    front, back = [], []
    with open_dictionary(database) as connection:
        rows = connection.execute(
            "SELECT DISTINCT word FROM dictionary WHERE word = ? OR word GLOB ? OR word GLOB ?",
            (term, "?" + term, term + "?"),
        )
        found = False
        for (word,) in rows:
            if word == term:
                found = True
                continue
            for group, index, matches in ((front, 0, word.endswith(term)),
                                          (back, len(word) - 1, word.startswith(term))):
                if not matches:
                    continue
                letter = word[index]
                tile, points, blanks = None, TILE_POINTS[letter], []
                if rack:
                    if letter in rack:
                        tile = "letter"
                    elif "?" in rack:
                        tile, points, blanks = "blank", 0, [index]
                    else:
                        tile, points = "unavailable", None
                group.append({"word": word, "tile": tile, "points": points, "blanks": blanks})
    if not found:
        front.clear()
        back.clear()
    for group in (front, back):
        group.sort(key=(lambda row: (row["points"] is None, -(row["points"] or 0), row["word"]))
                   if sort == "points" else SORT_KEYS[sort])
    return {"query": term, "rack": rack, "found": found, "front": front, "back": back}


class RackHandler(BaseHTTPRequestHandler):
    database = DATABASE
    lexicon_database = LEXICON_DATABASE

    def send_bytes(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type if content_type == "font/woff2" else f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        self.send_bytes(status, "application/json", json.dumps(payload).encode("utf-8"))

    def do_GET(self):
        try:
            url = urlsplit(self.path)
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        if url.path == "/api/lexicons":
            self.list_lexicons()
            return
        if url.path in {"/api/words", "/api/dictionary", "/api/dictionary/check", "/api/dictionary/hooks",
                        "/api/dictionary/list", "/api/board/layout"}:
            params = parse_qs(url.query, keep_blank_values=True)
            try:
                lexicon_id = single(params, "lexicon", DEFAULT_ID, "lexicon")
            except InputError as error:
                self.lexicon_error(error)
                return
            if lexicon_id != DEFAULT_ID:
                self.imported_lookup(url.path, lexicon_id, params)
                return
        if url.path == "/api/words":
            self.find_words(url.query)
        elif url.path == "/api/dictionary":
            self.search_dictionary(url.query)
        elif url.path == "/api/dictionary/check":
            self.check_word(url.query)
        elif url.path == "/api/dictionary/hooks":
            self.find_hooks(url.query)
        elif url.path == "/api/dictionary/list":
            self.browse_words(url.query)
        elif url.path == "/api/board/layout":
            self.send_json(HTTPStatus.OK, PREMIUMS)
        elif url.path in ASSETS:
            filename, content_type = ASSETS[url.path]
            self.send_bytes(HTTPStatus.OK, content_type, (ROOT / filename).read_bytes())
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if self.path != "/api/board/solve":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
        except (ValueError, RecursionError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Send a board, a rack, and optionally a page number."})
            return
        if not isinstance(payload, dict):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Send a board, a rack, and optionally a page number."})
            return
        board, rack, page = payload.get("board"), payload.get("rack"), payload.get("page", 1)
        lexicon_id = payload.get("lexicon", DEFAULT_ID)
        if lexicon_id != DEFAULT_ID:
            self.imported_board(lexicon_id, board, rack, page)
            return
        if not isinstance(board, str) or len(board) != BOARD_SIZE ** 2 or not re.fullmatch(r"[.A-Za-z]+", board):
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": "board", "error": "Enter a 15×15 board using letters and empty squares."})
            return
        if type(page) is not int or page < 1:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a positive page number."})
            return
        try:
            rack = normalize_rack(rack if isinstance(rack, str) else "")
        except ValueError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": "rack", "error": str(error)})
            return
        try:
            moves = solve(board, rack, dictionary_lexicon(self.database, open_dictionary), BOARD_TILE_POINTS)
        except (OSError, sqlite3.Error) as error:
            self.dictionary_error(error)
            return
        except ValueError as error:
            field = "rack" if isinstance(error, RackConflict) else "board"
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": field, "error": str(error)})
            return
        total = len(moves)
        page, pages, offset = page_window(total, page)
        self.send_json(HTTPStatus.OK, {"total": total, "page": page, "pages": pages, "offset": offset,
                                       "moves": moves[offset:offset + DICTIONARY_PAGE_SIZE]})

    def list_lexicons(self):
        try:
            with open_dictionary(self.database) as connection:
                records, = connection.execute("SELECT COUNT(*) FROM dictionary").fetchone()
        except sqlite3.Error:
            # Keep the picker available; English searches report the database error separately.
            records = None
        rows = [replace(DEFAULT_EDITION, records=records).describe()]
        available = self.lexicon_database.is_file()
        if available:
            try:
                with open_store(self.lexicon_database) as connection:
                    rows.extend(edition.describe() for edition in editions(connection))
            except sqlite3.Error as error:
                self.lexicon_unavailable(error)
                return
        self.send_json(HTTPStatus.OK, {"default": DEFAULT_ID, "lexicons": rows, "imported": available})

    def lexicon_error(self, error):
        data = {"error": str(error)}
        if error.field:
            data["field"] = error.field
        self.send_json(error.status, data)

    def lexicon_unavailable(self, error):
        self.log_error("Cannot read %s: %s", self.lexicon_database, error)
        self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Rebuild lexicons.sqlite with import_lexicons.py, then try again."})

    def selected_edition(self, connection, lexicon_id):
        if isinstance(lexicon_id, str):
            edition = next(editions(connection, lexicon_id), None)
            if edition is not None:
                return edition
        raise InputError("Choose a known language / word list.", "lexicon")

    def with_edition(self, lexicon_id, callback):
        try:
            if not self.lexicon_database.is_file():
                raise InputError("Choose a known language / word list. Additional lists have not been imported.", "lexicon")
            with open_store(self.lexicon_database) as connection:
                connection.execute("BEGIN")
                edition = self.selected_edition(connection, lexicon_id)
                result = callback(Search(connection, edition, page_window, DICTIONARY_PAGE_SIZE))
        except InputError as error:
            self.lexicon_error(error)
        except (OSError, sqlite3.Error) as error:
            self.lexicon_unavailable(error)
        else:
            self.send_json(HTTPStatus.OK, result)

    def imported_lookup(self, path, lexicon_id, params):
        def lookup(search):
            if path == "/api/board/layout":
                self.require_board(search.edition)
                return PREMIUMS
            if path == "/api/words":
                return self.imported_rack(search, params)
            sort = search.sort(params, "az") if path != "/api/dictionary/check" else None
            if path == "/api/dictionary/list":
                word_list = single(params, "list")
                if word_list not in QUICK_LISTS:
                    raise InputError("Choose a word list to browse.")
                if word_list == "two-letter":
                    search.letter_modes()
                return search.spelling_page(None, requested_page(params), sort, word_list)
            raw = single(params, "q")
            if path == "/api/dictionary/check":
                return search.check(search.text(raw))
            tiles = "".join(single(params, "rack", field="rack").split())
            hooks = path == "/api/dictionary/hooks"
            if tiles or hooks:
                search.letter_modes()
            term = search.text(raw, letters=bool(tiles or hooks))
            rack = search.text(tiles, "rack", letters=True, extras="?", rack=True) if tiles else ""
            if hooks:
                return search.hooks(term, rack, sort)
            page = requested_page(params)
            return search.extensions(term, rack, page, sort) if rack else search.spelling_page(term, page, sort)

        self.with_edition(lexicon_id, lookup)

    def imported_rack(self, search, params):
        search.letter_modes()
        rack = search.text(single(params, "rack"), letters=True, extras="?", rack=True)
        sort = search.sort(params, "length")
        pattern, prefix, suffix = (single(params, field, field=field).strip() for field in ("pattern", "prefix", "suffix"))
        pattern = search.text(pattern, "pattern", letters=True, extras="_") if pattern else ""
        if pattern and (len(pattern) > BOARD_SIZE or "_" not in pattern):
            raise InputError("Use letters and at least one _ for an empty square, up to 15 squares.", "pattern")
        starts = search.text(prefix, "prefix", letters=True) if prefix else ""
        ends = search.text(suffix, "suffix", letters=True) if suffix else ""
        for value, field in ((starts, "prefix"), (ends, "suffix")):
            if len(value) > BOARD_SIZE:
                raise InputError("Enter up to 15 letters.", field)
        length = single(params, "length", field="length").strip()
        if length and not re.fullmatch(r"[1-9]|1[0-5]", length):
            raise InputError("Enter a whole length from 1 to 15.", "length")
        seven = single(params, "seven", "0")
        if seven not in ("0", "1"):
            raise InputError("Choose whether to show only seven-tile plays.")
        page = requested_page(params) if pattern else 1
        words = search.rack_words(rack, sort, pattern=pattern, starts=starts, ends=ends,
                                  length=int(length) if length else None, seven=seven == "1")
        result = {"rack": rack, "words": words}
        if pattern:
            total = len(words)
            page, pages, offset = page_window(total, page)
            result.update(pattern=pattern, total=total, page=page, pages=pages, offset=offset,
                          words=words[offset:offset + DICTIONARY_PAGE_SIZE])
        return result

    def require_board(self, edition):
        rules = edition.rules
        if not rules or not rules.board:
            raise InputError(f"Board Solver is unavailable. {edition.describe()['reason']}", status=422)
        return rules

    def imported_board(self, lexicon_id, board, rack, page):
        def lookup(search):
            edition = search.edition
            rules = self.require_board(edition)
            if type(page) is not int or page < 1:
                raise InputError("Enter a positive page number.")
            if not isinstance(board, str):
                raise InputError("Enter a 15×15 board with tiles from the selected rules.", "board")
            canonical = normalize("NFC", board)
            real = dict(rules.points)
            blank = {key.lower() for key in real} | set(rules.blank_only.lower())
            if len(canonical) != BOARD_SIZE ** 2 or any(
                    char != "." and char not in real and char not in blank for char in canonical):
                raise InputError("Enter a 15×15 board with tiles from the selected rules. Blank-only letters must be marked as blanks.", "board")
            tiles = search.text(rack if isinstance(rack, str) else "", "rack", letters=True, extras="?", rack=True)
            try:
                moves = solve(canonical, tiles.upper(), game_lexicon(search.connection, edition), rules.points,
                              rules.limits, rules.label)
            except ValueError as error:
                raise InputError(str(error), "rack" if isinstance(error, RackConflict) else "board") from error
            total = len(moves)
            current, pages, offset = page_window(total, page)
            return {"total": total, "page": current, "pages": pages, "offset": offset,
                    "moves": search.board_spelling(moves[offset:offset + DICTIONARY_PAGE_SIZE])}

        self.with_edition(lexicon_id, lookup)

    def read_sort(self, params, default):
        sorts = params.get("sort", [default])
        if len(sorts) == 1 and sorts[0] in SORT_KEYS:
            return sorts[0]
        self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Choose points, length, or A–Z to sort."})
        return None

    def find_words(self, query):
        params = parse_qs(query, keep_blank_values=True)
        racks = params.get("rack", [])
        if len(racks) != 1:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter one rack to search."})
            return
        try:
            rack = normalize_rack(racks[0])
        except ValueError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        sort = self.read_sort(params, "length")
        if sort is None:
            return
        filters = {}
        for field, rule, message in (
            ("pattern", r"[A-Za-z_]*_[A-Za-z_]*", "Use letters and at least one _ for an empty square, up to 15 squares."),
            ("prefix", r"[A-Za-z]+", "Use only A–Z letters for Starts with, up to 15 letters."),
            ("suffix", r"[A-Za-z]+", "Use only A–Z letters for Ends with, up to 15 letters."),
            ("length", r"[1-9]|1[0-5]", "Enter a whole length from 1 to 15."),
        ):
            inputs = params.get(field, [""])
            value = inputs[0].strip()
            if len(inputs) != 1 or (value and (len(value) > BOARD_SIZE or not re.fullmatch(rule, value))):
                self.send_json(HTTPStatus.BAD_REQUEST, {"field": field, "error": message})
                return
            filters[field] = value.upper()
        filters["length"] = int(filters["length"]) if filters["length"] else None
        pattern = filters["pattern"]
        seven = params.get("seven", ["0"])
        if seven not in (["0"], ["1"]):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Choose whether to show only seven-tile plays."})
            return
        filters["seven"] = seven == ["1"]
        pages = params.get("page", ["1"])
        if pattern and (len(pages) != 1 or not PAGE_NUMBER.fullmatch(pages[0])):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a positive page number."})
            return
        try:
            words = playable_words(rack, self.database, sort, **filters)
        except sqlite3.Error as error:
            self.dictionary_error(error)
            return
        result = {"rack": rack, "words": words}
        if pattern:
            total = len(words)
            page, pages, offset = page_window(total, int(pages[0]))
            result.update(pattern=pattern, page=page, pages=pages, offset=offset, total=total,
                          words=words[offset:offset + DICTIONARY_PAGE_SIZE])
        self.send_json(HTTPStatus.OK, result)

    def search_dictionary(self, query):
        params = parse_qs(query, keep_blank_values=True)
        terms = params.get("q", [])
        pages = params.get("page", ["1"])
        racks = params.get("rack", [""])
        term = terms[0].strip() if len(terms) == 1 else ""
        if not term:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a word or part of a word."})
        elif not re.fullmatch(r"[A-Za-z]+", term):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Use only A–Z letters, with no spaces or wildcards."})
        elif len(pages) != 1 or not PAGE_NUMBER.fullmatch(pages[0]):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a positive page number."})
        elif len(racks) != 1:
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": "rack", "error": "Enter one rack to search."})
        else:
            tiles = "".join(racks[0].split())
            try:
                rack = normalize_rack(tiles) if tiles else ""
            except ValueError as error:
                self.send_json(HTTPStatus.BAD_REQUEST, {"field": "rack", "error": str(error)})
                return
            term, page = term.upper(), int(pages[0])
            sort = self.read_sort(params, "az")
            if sort is None:
                return
            try:
                result = (extension_page(term, rack, page, self.database, sort) if rack
                          else dictionary_page(term, page, self.database, sort))
            except sqlite3.Error as error:
                self.dictionary_error(error)
                return
            self.send_json(HTTPStatus.OK, result)

    def browse_words(self, query):
        params = parse_qs(query, keep_blank_values=True)
        lists = params.get("list", [])
        pages = params.get("page", ["1"])
        if len(lists) != 1 or lists[0] not in QUICK_LISTS:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Choose a word list to browse."})
            return
        if len(pages) != 1 or not PAGE_NUMBER.fullmatch(pages[0]):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a positive page number."})
            return
        sort = self.read_sort(params, "az")
        if sort is None:
            return
        try:
            result = dictionary_page(None, int(pages[0]), self.database, sort, word_list=lists[0])
        except sqlite3.Error as error:
            self.dictionary_error(error)
            return
        self.send_json(HTTPStatus.OK, result)

    def find_hooks(self, query):
        params = parse_qs(query, keep_blank_values=True)
        terms = params.get("q", [])
        racks = params.get("rack", [""])
        term = terms[0].strip() if len(terms) == 1 else ""
        if not term:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter one whole word to find hooks."})
            return
        if not re.fullmatch(r"[A-Za-z]+", term):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Use only A–Z letters, with no spaces or wildcards."})
            return
        if len(racks) != 1:
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": "rack", "error": "Enter one rack to search."})
            return
        tiles = "".join(racks[0].split())
        try:
            rack = normalize_rack(tiles) if tiles else ""
        except ValueError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"field": "rack", "error": str(error)})
            return
        sort = self.read_sort(params, "az")
        if sort is None:
            return
        try:
            result = word_hooks(term.upper(), rack, self.database, sort)
        except sqlite3.Error as error:
            self.dictionary_error(error)
            return
        self.send_json(HTTPStatus.OK, result)

    def check_word(self, query):
        terms = parse_qs(query, keep_blank_values=True).get("q", [])
        word = terms[0].strip() if len(terms) == 1 else ""
        if not word:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter one whole word to check."})
            return
        if not re.fullmatch(r"[A-Za-z]+", word):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Use only A–Z letters, with no spaces or wildcards."})
            return
        word = word.upper()
        try:
            with open_dictionary(self.database) as connection:
                found, = connection.execute(
                    "SELECT EXISTS (SELECT 1 FROM dictionary WHERE word = ?)", (word,)
                ).fetchone()
        except sqlite3.Error as error:
            self.dictionary_error(error)
            return
        self.send_json(HTTPStatus.OK, {"word": word, "found": bool(found)})

    def dictionary_error(self, error):
        self.log_error("Cannot read %s: %s", self.database, error)
        self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {
            "error": "Check that dictionary.sqlite is next to server.py, then try again."
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=HOST, help=f"address to bind (default: {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"port to bind (default: {PORT})")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with ThreadingHTTPServer((args.host, args.port), RackHandler) as server:
        print(f"Scrabble Rack Finder: http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
