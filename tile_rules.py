"""Verified single-square tile sets, independent of the selected word list."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TileRules:
    label: str
    source: str | None
    points: tuple
    limits: tuple
    blank_only: str = ""
    board: bool = True


def _rules(label, source, rows, *, blank_only="", board=True):
    # Each group is (letter value, space-separated letter/count pairs).
    tiles = tuple((tile[0], value, int(tile[1:])) for value, group in rows for tile in group.split())
    return TileRules(label, source, tuple((letter, value) for letter, value, _ in tiles),
                     tuple((letter, count) for letter, _, count in tiles) + (("?", 2),), blank_only, board)


ENGLISH = _rules("English Scrabble", None, (
    (1, "A9 E12 I9 L4 N6 O8 R6 S4 T6 U4"), (2, "D4 G3"), (3, "B2 C2 M2 P2"),
    (4, "F2 H2 V2 W2 Y2"), (5, "K1"), (8, "J1 X1"), (10, "Q1 Z1"),
))
FRENCH = _rules("French Scrabble", "https://www.ffsc.fr/classique.php?page=reglements", (
    (1, "A9 E15 I8 L5 N6 O6 R6 S6 T6 U6"), (2, "D3 G2 M3"), (3, "B2 C2 P2"),
    (4, "F2 H2 V2"), (8, "J1 Q1"), (10, "K1 W1 X1 Y1 Z1"),
))
POLISH = _rules("Polish Scrabble", "https://pfs.org.pl/regulaminy.php", (
    (1, "A9 E7 I8 N5 O6 R4 S4 W4 Z5"), (2, "C3 D3 K3 L3 M3 P3 T3 Y4"),
    (3, "B2 G2 H2 J2 Ł2 U2"), (5, "Ą1 Ę1 F1 Ó1 Ś1 Ż1"), (6, "Ć1"), (7, "Ń1"), (9, "Ź1"),
))
NORWEGIAN = _rules("Norwegian board Scrabble", "https://www2.scrabbleforbundet.no/?page_id=891", (
    (1, "A7 D5 E9 I5 L5 N6 R6 S6 T6"), (2, "F4 G4 K4 M3 O4"), (3, "H3"),
    (4, "B3 J2 P2 U3 V3 Å2"), (5, "Ø2"), (6, "Y1 Æ1"), (8, "W1"), (10, "C1"),
), blank_only="QXZ")  # NSF: https://www2.scrabbleforbundet.no/?page_id=1485
ICELANDIC = _rules("Netskrafl · Icelandic new tiles, standard board",
                   "https://github.com/mideind/Netskrafl/blob/master/src/languages.py", (
    (1, "A11 I7 N7 R8 S7"), (2, "Ð4 K4 L5 M3 T6 U6"), (3, "Á2 E3 F3 G3 Ó2"),
    (4, "H1 Í1 Ú1 Æ2"), (5, "B1 D1 O1 P1 V1 Ý1"), (6, "J1 Y1 Ö1"), (7, "É1 Þ1"), (10, "X1"),
))
GERMAN = _rules("German Scrabble · 102-tile set", "https://scrabble-info.de/allgemeine-scrabble-spielregeln/", (
    (1, "A5 D4 E15 I6 N9 R6 S7 T6 U6"), (2, "G3 H4 L3 O3"), (3, "B2 M4 W1 Z1"),
    (4, "C2 F2 K2 P1"), (6, "Ä1 J1 Ü1 V1"), (8, "Ö1 X1"), (10, "Q1 Y1"),
))
ITALIAN = _rules("Italian FIGS Scrabble · 120-tile set", "https://www.scrabbleitalia.com/test/regnaz.pdf", (
    (1, "A14 E11 I12 O15"), (2, "C6 R6 S6 T6"), (3, "L5 M5 N5 U5"),
    (5, "B3 D3 F3 P3 V3"), (8, "G2 H2 Z2"), (10, "Q1"),
), blank_only="JKWXY")
ROMANIAN = _rules("Romanian FRS Scrabble", "https://www.scrabblero.ro/reg/Regulament%20duplicat%202026.pdf", (
    (1, "A11 C5 E9 I10 L4 N6 O5 R7 S5 T7 U6"), (2, "D4 P4"), (4, "M3"),
    (8, "F2 V2"), (9, "B2 G2"), (10, "H1 J1 X1 Z1"),
), blank_only="KQWY")


def rules_for(lexicon_id, locale):
    if locale == "en" and lexicon_id != "en-words-with-friends":
        return ENGLISH
    if lexicon_id == "de-german":
        return GERMAN
    if lexicon_id.startswith("ro-loc-reduse-"):
        return ROMANIAN
    return {"fr": FRENCH, "pl": POLISH, "nb": NORWEGIAN, "is": ICELANDIC, "it": ITALIAN}.get(locale)
