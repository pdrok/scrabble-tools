"use strict";

function letterCount(word) {
  let length = 0;
  for (const letter of word) length++;
  return length;
}

function lexiconSpelling(word) {
  const spelling = document.createElement("bdi");
  spelling.lang = lexiconPicker.current.locale;
  spelling.dir = "auto";
  spelling.textContent = word;
  return spelling;
}

function createWordResult({word, points, blanks = [], tile, base_start, base_length}, {base = "", pattern = "", hookSide = ""} = {}) {
  const item = document.createElement("li");
  item.className = "word-result";
  const spelling = lexiconSpelling("");
  spelling.className = "word-spelling";
  const offset = base_start == null && base && !hookSide ? word.indexOf(base) : -1;
  const start = base_start ?? (hookSide === "front" ? 1 : hookSide === "back" ? 0
    : offset < 0 ? -1 : letterCount(word.slice(0, offset)));
  const end = start + (base_length ?? letterCount(base));
  item.append(spelling);

  if (start < 0 && !pattern && !blanks.length) {
    spelling.textContent = word;
  } else {
    const letters = [...word];
    const slice = (from, to) => letters.slice(from, to).join("");
    const description = document.createElement("span");
    description.className = "visually-hidden";
    description.append(lexiconSpelling(word), ".");

    function appendLetters(from, to, added = false) {
      if (from === to) return;
      const part = added ? document.createElement("mark") : spelling;
      if (added) part.className = "added-letters";
      let next = from;
      for (const index of blanks) {
        if (index < from || index >= to) continue;
        const letter = document.createElement("span");
        letter.className = "blank-letter";
        letter.textContent = letters[index];
        if (next < index) part.append(slice(next, index));
        part.append(letter);
        next = index + 1;
      }
      if (next < to) part.append(slice(next, to));
      if (added) spelling.append(part);
    }

    if (pattern) {
      let placed = false;
      let from = 0;
      let to = 0;
      let added = pattern.startsWith("_");
      for (const square of pattern) {
        if ((square === "_") !== added) {
          appendLetters(from, to, added);
          from = to;
          added = !added;
        }
        if (added) {
          description.append(placed ? ", " : " Placed from rack: ", lexiconSpelling(letters[to]), ` at position ${to + 1}`);
          placed = true;
        }
        to++;
      }
      appendLetters(from, to, added);
      if (placed) description.append(".");
    } else if (start >= 0) {
      appendLetters(0, start, true);
      appendLetters(start, end);
      appendLetters(end, letters.length, true);
      const fixed = slice(start, end);
      if (start) description.append(" Add ", lexiconSpelling(slice(0, start)), " before ", lexiconSpelling(fixed), ".");
      if (end < letters.length) description.append(" Add ", lexiconSpelling(slice(end)), " after ", lexiconSpelling(fixed), ".");
    } else {
      appendLetters(0, letters.length);
    }
    if (blanks.length) {
      description.append(` Blank ${blanks.length === 1 ? "tile" : "tiles"}: `);
      for (const [i, index] of blanks.entries()) {
        if (i) description.append(" and ");
        description.append(lexiconSpelling(letters[index]), ` at position ${index + 1}`);
      }
      description.append(".");
    }
    spelling.setAttribute("aria-hidden", "true");
    item.append(description);
  }

  if (lexiconPicker.current.scoring && Number.isFinite(points)) {
    const score = document.createElement("span");
    score.className = "word-score";
    const abbreviation = document.createElement("span");
    abbreviation.textContent = `${points} pt`;
    abbreviation.setAttribute("aria-hidden", "true");
    const spoken = document.createElement("span");
    spoken.className = "visually-hidden";
    spoken.textContent = `${points} ${points === 1 ? "point" : "points"}`;
    score.append(abbreviation, spoken);
    item.append(score);
  }
  if (tile) {
    const note = document.createElement("span");
    note.className = "hook-tile";
    note.textContent = {letter: "Tile in rack", blank: "Needs a blank", unavailable: "Not in rack"}[tile];
    item.append(note);
  }
  const length = letterCount(word);
  const detail = document.createElement("small");
  detail.className = "word-detail";
  detail.textContent = `${length} ${length === 1 ? "letter" : "letters"}${blanks.length && !tile ? ` · ${blanks.length} ${blanks.length === 1 ? "blank" : "blanks"}` : ""}`;
  item.append(detail);
  return item;
}
