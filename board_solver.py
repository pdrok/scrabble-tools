"""Enumerate Scrabble placements by following dictionary prefixes on each board line."""

from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from threading import Lock

SIZE = 15
CENTER = SIZE * SIZE // 2
DIRECTIONS = ("Across", "Down")
LINES = (
    tuple(tuple(r * SIZE + c for c in range(SIZE)) for r in range(SIZE)),
    tuple(tuple(r * SIZE + c for r in range(SIZE)) for c in range(SIZE)),
)
INDEX = (tuple(divmod(i, SIZE) for i in range(SIZE * SIZE)),
         tuple(divmod(i, SIZE)[::-1] for i in range(SIZE * SIZE)))
NEIGHBORS = tuple(tuple(r * SIZE + c for r, c in ((row-1, col), (row+1, col), (row, col-1), (row, col+1))
                        if 0 <= r < SIZE and 0 <= c < SIZE) for row, col in INDEX[0])


def premium_layout():
    layout = [""] * (SIZE * SIZE)
    for code, cells in {
        "TW": ((0, 0), (0, 7)),
        "DW": ((1, 1), (2, 2), (3, 3), (4, 4), (7, 7)),
        "TL": ((1, 5), (5, 5)),
        "DL": ((0, 3), (2, 6), (3, 7), (6, 6)),
    }.items():
        for row, col in cells:
            for r, c in ((row, col), (col, row)):
                for y in (r, SIZE - 1 - r):
                    for x in (c, SIZE - 1 - c):
                        layout[y * SIZE + x] = code
    return tuple(layout)


PREMIUMS = premium_layout()
LETTER = tuple({"DL": 2, "TL": 3}.get(code, 1) for code in PREMIUMS)
WORD = tuple({"DW": 2, "TW": 3}.get(code, 1) for code in PREMIUMS)
TILE_LIMITS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ?",
                       (9, 2, 2, 4, 12, 2, 3, 2, 9, 1, 1, 4, 2, 6, 8, 2, 1, 6, 4, 6, 4, 2, 2, 1, 2, 1, 2)))


class Lexicon:
    def __init__(self, words):
        self.root = {}
        for word in words:
            if not 2 <= len(word) <= SIZE:
                continue
            node = self.root
            for letter in word:
                node = node.setdefault(letter, {})
            node[""] = word

    def __contains__(self, word):
        node = self.root
        for letter in word:
            node = node.get(letter)
            if node is None:
                return False
        return "" in node


class SortedPrefix:
    """A view into sorted keys; large editions need no object per trie edge."""

    __slots__ = ("words", "prefix", "lo", "hi")

    def __init__(self, words, prefix, lo, hi):
        self.words, self.prefix, self.lo, self.hi = words, prefix, lo, hi

    def get(self, letter, default=None):
        if not letter:
            return self.prefix if self.lo < self.hi and self.words[self.lo] == self.prefix else default
        prefix = self.prefix + letter
        lo = bisect_left(self.words, prefix, self.lo, self.hi)
        if lo == self.hi or not self.words[lo].startswith(prefix):
            return default
        hi = bisect_left(self.words, self.prefix + chr(ord(letter) + 1), lo, self.hi)
        return SortedPrefix(self.words, prefix, lo, hi)

    def __iter__(self):
        return (letter for letter, _ in self.items())

    def items(self):
        length = len(self.prefix)
        lo = self.lo
        if lo < self.hi and self.words[lo] == self.prefix:
            yield "", self.prefix
            lo += 1
        while lo < self.hi:
            letter = self.words[lo][length]
            hi = bisect_left(self.words, self.prefix + chr(ord(letter) + 1), lo, self.hi)
            yield letter, SortedPrefix(self.words, self.prefix + letter, lo, hi)
            lo = hi


class SortedLexicon:
    def __init__(self, words):
        words = sorted(words)
        self.root = SortedPrefix(words, "", 0, len(words))

    def __contains__(self, word):
        words = self.root.words
        i = bisect_left(words, word)
        return i < len(words) and words[i] == word


lexicon_lock = Lock()


@lru_cache(maxsize=1)
def load_lexicon(database, opener, stamp):
    with opener(database) as connection:
        return Lexicon(word for (word,) in connection.execute("SELECT word FROM dictionary"))


def dictionary_lexicon(database, opener):
    stamp = database.stat()
    with lexicon_lock:
        return load_lexicon(database, opener, (stamp.st_ino, stamp.st_mtime_ns, stamp.st_size))


def coordinate(square):
    row, col = INDEX[0][square]
    return f"{chr(65 + col)}{row + 1}"


class RackConflict(ValueError):
    """Rack tiles exceed the supply remaining after entering the board."""


def validate_tile_supply(board, rack, limits, rules_label):
    played = Counter(tile if tile.isupper() else "?" for tile in board if tile != ".")
    for tile, limit in limits:
        name = "blank tiles" if tile == "?" else f"{tile} tiles"
        if played[tile] > limit:
            kind = "an English Scrabble set" if rules_label == "English Scrabble" else f"the {rules_label} set"
            raise ValueError(f"The board has too many {name} for {kind}.")
        if played[tile] + rack.count(tile) > limit:
            raise RackConflict(f"The board and rack together have too many {name}. Check both entries.")


def validate_position(board, lexicon):
    occupied = {i for i, tile in enumerate(board) if tile != "."}
    if not occupied:
        return occupied
    if len(occupied) < 2 or CENTER not in occupied:
        raise ValueError("An existing position needs at least two tiles and must include H8, the center square.")
    seen, pending = {CENTER}, [CENTER]
    while pending:
        for square in NEIGHBORS[pending.pop()]:
            if square in occupied and square not in seen:
                seen.add(square)
                pending.append(square)
    if seen != occupied:
        square = min(occupied - seen)
        raise ValueError(f"The tile at {coordinate(square)} is disconnected. Connect all tiles to the center.")
    for direction in LINES:
        for line in direction:
            start = 0
            while start < SIZE:
                if board[line[start]] == ".":
                    start += 1
                    continue
                end = start + 1
                while end < SIZE and board[line[end]] != ".":
                    end += 1
                if end - start >= 2:
                    word = "".join(board[i].upper() for i in line[start:end])
                    if word not in lexicon:
                        raise ValueError(f"{word} at {coordinate(line[start])} is not in this word list. Check the existing tiles.")
                start = end
    return occupied


def cross_checks(board, values, anchors, direction, lexicon):
    """Return only squares that form a perpendicular word, including blocked ones."""
    cross = {}
    for square in anchors:
        line_index, pos = INDEX[1 - direction][square]
        line = LINES[1 - direction][line_index]
        lo, hi = pos, pos + 1
        while lo > 0 and board[line[lo - 1]] != ".":
            lo -= 1
        while hi < SIZE and board[line[hi]] != ".":
            hi += 1
        if hi - lo == 1:
            continue
        before, after = line[lo:pos], line[pos + 1:hi]
        prefix = "".join(board[i].upper() for i in before)
        suffix = "".join(board[i].upper() for i in after)
        node = lexicon.root
        for char in prefix:
            node = node.get(char, {})
        allowed = {char: prefix + char + suffix for char in node if char and prefix + char + suffix in lexicon}
        cross[square] = (allowed, line[lo], sum(values[i] for i in before + after))
    return cross


@lru_cache(maxsize=2)
def solve(board, rack, lexicon, tile_points, tile_limits=tuple(TILE_LIMITS.items()), rules_label="English Scrabble"):
    occupied = validate_position(board, lexicon)
    validate_tile_supply(board, rack, tile_limits, rules_label)
    anchors = ({neighbor for square in occupied for neighbor in NEIGHBORS[square] if neighbor not in occupied}
               if occupied else {CENTER})
    values_by_letter = dict(tile_points)
    board_values = [values_by_letter.get(tile, 0) for tile in board]
    rack_left = Counter(rack)
    moves = []
    singles = set()
    for direction, lines in enumerate(LINES):
        cross = cross_checks(board, board_values, anchors, direction, lexicon) if occupied else {}
        for line in lines:
            # A start can only contribute if its first reachable anchor fits in the rack.
            starts = []
            distance = len(rack) + 1
            for pos in range(SIZE - 1, -1, -1):
                square = line[pos]
                if square in anchors:
                    distance = 1
                elif board[square] == ".":
                    distance += 1
                if distance <= len(rack) and (not pos or board[line[pos - 1]] == "."):
                    starts.append(pos)
            if not starts:
                continue

            placed = []
            crosses = []

            def walk(pos, node, touches_anchor, left, subtotal, multiplier):
                word = node.get("")
                if word and touches_anchor and (pos == SIZE or board[line[pos]] == "."):
                    single = placed[0] if len(placed) == 1 else None
                    if single is None or single not in singles:
                        if single is not None:
                            singles.add(single)
                        bingo = 50 if len(placed) == 7 else 0
                        main = subtotal * multiplier
                        moves.append({"word": word, "start": coordinate(line[start]), "direction": DIRECTIONS[direction],
                                      "placed": placed.copy(), "used": "".join("?" if blank else letter for _, letter, blank in placed),
                                      "score": main + sum(row[3] for row in crosses) + bingo,
                                      "words": [(word, coordinate(line[start]), DIRECTIONS[direction], main,
                                                 subtotal, multiplier)] + crosses,
                                      "bonus": bingo})
                if pos == SIZE:
                    return
                square = line[pos]
                tile = board[square]
                if tile != ".":
                    child = node.get(tile.upper())
                    if child is not None:
                        walk(pos + 1, child, touches_anchor, left, subtotal + board_values[square], multiplier)
                    return
                if not left:
                    return
                check = cross.get(square)
                allowed = check[0] if check else None
                for letter, child in node.items():
                    if not letter or (allowed is not None and letter not in allowed):
                        continue
                    # Use either tile if both are possible: premiums can distinguish the placements.
                    for choice in (letter, "?"):
                        if not rack_left[choice]:
                            continue
                        blank = choice == "?"
                        points = 0 if blank else values_by_letter[letter] * LETTER[square]
                        rack_left[choice] -= 1
                        placed.append((square, letter, blank))
                        if check:
                            cross_subtotal = check[2] + points
                            crosses.append((allowed[letter], coordinate(check[1]), DIRECTIONS[1 - direction],
                                            cross_subtotal * WORD[square], cross_subtotal, WORD[square]))
                        walk(pos + 1, child, touches_anchor or square in anchors, left - 1,
                             subtotal + points, multiplier * WORD[square])
                        if check:
                            crosses.pop()
                        placed.pop()
                        rack_left[choice] += 1

            for start in starts:
                walk(start, lexicon.root, False, len(rack), 0, 1)
    moves.sort(key=lambda move: (-move["score"], move["word"], move["placed"]))
    return moves
