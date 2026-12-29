# scrabble-tools

An offline Scrabble helper for finding rack plays, checking spellings, and solving board positions.

## 1. Supply a word list

This repository and its Docker image contain no dictionary data. Use Python **3.10 or newer** with the standard `sqlite3` module to prepare the files; no `pip` or Node install is needed.

- **Existing database:** Put your own compatible `dictionary.sqlite` beside `server.py`. It must contain `dictionary(position INTEGER PRIMARY KEY, word TEXT NOT NULL)` with one uppercase A–Z entry per word. Keep an existing working database to preserve its exact vocabulary.
- **Bring your own text list:** Use a list you have permission to use, with one ASCII A–Z word per line and no headings or comments. Run `python3 -B bootstrap_dictionary.py /path/to/words.txt`. The script uppercases and deduplicates entries, preserves their first occurrence order, and refuses to replace an existing `dictionary.sqlite`. An original local `dictionary.txt`, if you have it, is also a valid input.
- **Public-domain starting point:** ENABLE2K by Mendel Cooper and Alan Beale is a [public-domain alternative](https://github.com/BartMassey/wordlists/blob/main/README-enable2k.txt), not an official tournament dictionary. From a fresh checkout, with `curl` installed:

  ```sh
  mkdir -p data
  curl -fL https://raw.githubusercontent.com/danvk/hybrid-boggle/1a87cec388c82b2e0957ea205921bc56ab426dc3/wordlists/enable2k.txt -o data/enable2k.txt
  python3 -B bootstrap_dictionary.py data/enable2k.txt
  ```

The project owner obtained dictionary data from [Kamil Mielnik’s scrabble-dictionaries archive](https://github.com/kamilmielnik/scrabble-dictionaries), which aggregates word lists from multiple sources. Check each list’s terms before using or redistributing it; inclusion in the archive does not grant blanket redistribution rights. Keep your source, license notices, and generated files local.

The app calls the default English list **Local dictionary**, regardless of which source you supply. The original local English list’s edition is unverified. The default list determines accepted spellings, not tournament eligibility.

### Optional: add other word lists

The optional multilingual importer uses the scrabble-dictionaries format: a manifest in `README.md` and matching `.txt` files in language subdirectories. See the archive’s [manifest and source links](https://github.com/kamilmielnik/scrabble-dictionaries/tree/f5390ebf98e407b5f0022c4058510e43bbb8f3b9) for the layout. Get permitted files from their respective publishers or licensed distributors and keep only the matching manifest rows. For a one-list example, given the ENABLE2K download above:

```sh
mkdir -p data/word-lists/english
# The archive format uses LF; the linked ENABLE2K file uses CRLF.
tr -d '\r' < data/enable2k.txt > data/word-lists/english/enable2k.txt
cat > data/word-lists/README.md <<'EOF'
| [English](english) | ENABLE2K | [`enable2k.txt`](english/enable2k.txt) | 173,528 | [ENABLE2K](https://github.com/danvk/hybrid-boggle) |
EOF
python3 -B import_lexicons.py data/word-lists
```

For an existing lawful archive, run `python3 -B import_lexicons.py /path/to/archive` instead. With no positional argument, the importer looks for a sibling `scrabble-dictionaries/` directory. It writes `lexicons.sqlite` beside `server.py` by default, replaces that file atomically, and leaves the source and the default list unchanged. `--output PATH` changes the output location; `--json` emits an audit report. Allow room for both old and new catalogs during a re-import. Restart the local server afterward, or recreate the Compose container so its file mount sees the replacement.

## 2. Start the app

### Python

```sh
python3 server.py
```

Open <http://127.0.0.1:8000>. Stop with Ctrl+C. Direct startup looks for `dictionary.sqlite` and, if present, `lexicons.sqlite` beside `server.py`, regardless of the current directory. There are no runtime database path flags for direct Python. `--host` defaults to `127.0.0.1`; `--port` defaults to `8000`. If that port is busy, use `python3 server.py --port 8001` and open <http://127.0.0.1:8001>.

### Docker Compose

Start Docker with a current Docker Compose plugin. The image uses `python:3.14-slim`; building may need internet access to pull it, but lookups and board solving run offline. The container runs as a numeric non-root user and reads individually bound, read-only database files. On macOS or Linux, set the container user to the non-root account that owns the files, especially when `lexicons.sqlite` has mode `0600`:

```sh
export SCRABBLE_UID="$(id -u)" SCRABBLE_GID="$(id -g)"
```

If you prepared **both** databases, use the default Compose files:

```sh
docker compose up --build
```

For **English only** without `lexicons.sqlite`, select just the base file:

```sh
docker compose -f docker-compose.yml up --build
```

Both serve <http://127.0.0.1:8000>. Stop with Ctrl+C and remove the container and network with `docker compose down` (or `docker compose -f docker-compose.yml down` for English only). Use `docker compose up --force-recreate` after replacing the multilingual catalog. Compose will not create directories in place of missing database files.

| Compose setting | Default | Effect |
| --- | --- | --- |
| `SCRABBLE_PORT` | `8000` | Published host port on `127.0.0.1`. Inside the container the app binds `0.0.0.0:8000`. |
| `SCRABBLE_DICTIONARY_DB` | `./dictionary.sqlite` | Required host file, mounted at `/app/dictionary.sqlite`. |
| `SCRABBLE_LEXICONS_DB` | `./lexicons.sqlite` | Host file mounted at `/app/lexicons.sqlite` by `docker-compose.override.yml` only. |
| `SCRABBLE_UID` / `SCRABBLE_GID` | `501` / `20` | Non-root numeric user and group for the local workspace; override to match your host files. |

For example, `SCRABBLE_PORT=8001 docker compose up --build` publishes on <http://127.0.0.1:8001>; add `-f docker-compose.yml` after `compose` for English only. `docker compose config` shows the resolved configuration.

## Tools and rules

- **How to Play (`/how-to-play`):** An offline beginner guide and rules reference for standard English-language Scrabble: setup, placement, worked scoring examples, tile distribution, challenges, game endings, and retail versus tournament rules. The guide works without an optional word-list catalog.
- **Rack Finder (`/`):** Enter 1–7 tiles, using `?` for a blank (up to two). Find full-rack and shorter plays, sort by points, length, or spelling, or filter by prefix, suffix, total length, and seven-tile plays. In a board pattern, fixed letters are already on the board and `_` is a square to fill. For example, `C_T` with rack `AO` finds `CAT` and `COT`. Patterns do not check crosswords or score board premiums.
- **Word Finder (`/dictionary`):** Check exact spelling or search for a fragment. Add a rack to find extensions at either end, or use **Hooks** to find single-letter additions. Browse two-letter words and, for English lists, **Q without U**. Blank tiles are worth zero in scored lists.
- **Board Solver (`/board`):** Enter existing tiles on the 15×15 grid or leave the board empty for an opening move. Select a square and use the **Square** field, or use arrow keys to navigate and type a letter. Use Delete to erase and **Mark as blank** (or Shift + letter on the grid) to record a zero-point tile. Enter the rack, choose **Solve board**, and select a result to preview it without changing the board. The solver checks tile supply and all formed words, scores newly covered premiums and crosswords, and adds 50 points for a seven-tile play.

Choose **Word list** in any of the three search and solver tools. The browser remembers the selection across routes and visits on the same origin when local storage is enabled. A different port is a different origin. The default is `en-local`; a selection unavailable in the current catalog falls back to it.

All imported lists support exact and fragment lookup. Matching uses NFC and case normalization without folding accents, German `ß`, or meaningful punctuation. Scored tile search and Board Solver are available for English (except Words With Friends), French ODS, German Tanglet game spelling, Icelandic Netskrafl (standard board/new tiles), Italian ZINGA, Norwegian NSF Bokmål, Polish SJP.PL, and Romanian LOC without diacritics. Catalan DISC, Dutch OpenTaal, original-spelling German, accented Romanian, Spanish, Turkish, and Words With Friends support **unscored letter search**, not board solving. Each letter is counted separately; digraphs are not tiles in this mode. The Persian lists support **spelling only**. See each list’s note and rules in `GET /api/lexicons`. On lookup or board-layout requests use `lexicon=<id>`; on a board solve request use the JSON field `lexicon`. Unknown IDs are rejected.

## Tests

Run the data-independent tests from a fresh checkout:

```sh
python3 -B -m unittest -v test_bootstrap_dictionary test_import_lexicons test_board_solver.SolverTest
```

The original regression tests assume specific words and results from the original local lists. If you have the matching datasets, run `python3 -B -m unittest -v test_server test_board_solver test_multilingual`. The multilingual integration tests skip when `lexicons.sqlite` is absent; a different list such as ENABLE2K is valid for the app but will not reproduce all original regression expectations.

## Troubleshooting

- **Address already in use:** Choose another port with `--port` or `SCRABBLE_PORT`. Use the same port in the browser URL.
- **Missing file or mount error:** Verify the configured path points to a regular SQLite file. Run the bootstrap step for the default list, import the optional catalog, or use the English-only Compose command.
- **Permission denied:** Check that Docker can share the database paths and that `SCRABBLE_UID` / `SCRABBLE_GID` match an account that can read both files. Do not make a private catalog world-readable.
- **Missing language, score, or board mode:** Check the selected list and its available rules. English-only startup does not load a multilingual catalog, and no English tile values are substituted for an unscored list.
