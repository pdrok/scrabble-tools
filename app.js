"use strict";

const form = document.querySelector("#rack-form");
const input = document.querySelector("#rack");
const findWords = document.querySelector("#find-words");
const scoreNote = document.querySelector("#rack-score-note");
const blankKey = document.querySelector("#rack-blank-key");
const unsupported = document.querySelector("#rack-unsupported");
const unsupportedReason = document.querySelector("#rack-unsupported-reason");
const rackResults = document.querySelector("#rack-results");
const patternScore = document.querySelector("#pattern-score");
const patternExample = document.querySelector("#pattern-example");
const options = form.querySelector("details");
const seven = form.elements.namedItem("seven");
const rackError = document.querySelector("#rack-error");
const optionsError = document.querySelector("#options-error");
const patternKey = document.querySelector("#pattern-key");
const pager = document.querySelector("#pattern-pagination");
const previous = document.querySelector("#pattern-previous");
const next = document.querySelector("#pattern-next");
const status = document.querySelector("#result-status");
const groups = document.querySelector("#result-groups");
const sort = document.querySelector("#result-sort");
const tiles = form.querySelectorAll(".tile");
const count = new Intl.NumberFormat("en");
const ready = "Enter a rack to see its playable words.";
let request;
let shown;

function showStatus(message, state = "idle") {
  status.dataset.state = state;
  if (Array.isArray(message)) status.replaceChildren(...message);
  else status.textContent = message;
}

function setBusy(busy) {
  findWords.disabled = busy || !lexiconPicker.current.letters;
  const hasWords = Boolean(shown?.words.length);
  scoreNote.hidden = !hasWords || !lexiconPicker.current.scoring;
  blankKey.hidden = !hasWords || lexiconPicker.current.scoring;
  findWords.textContent = busy ? "Finding words…" : "Find words";
  groups.setAttribute("aria-busy", String(busy));
  pager.hidden = !(shown?.pages > 1);
  previous.setAttribute("aria-disabled", String(busy || shown?.page <= 1));
  next.setAttribute("aria-disabled", String(busy || shown?.page >= shown?.pages));
}

function clearError() {
  rackError.textContent = "";
  optionsError.textContent = "";
  form.querySelectorAll('[aria-invalid="true"]').forEach(field => field.removeAttribute("aria-invalid"));
}

function previewRack(value) {
  const {id, locale, tile_points: points} = lexiconPicker.current;
  const legacy = id === "en-local";
  const trimmed = value.trim();
  const rack = (legacy ? trimmed : trimmed.normalize())[Symbol.iterator]();
  for (const tile of tiles) {
    const {value: character = ""} = rack.next();
    let letter = "";
    if (character === "?") letter = character;
    else if (legacy ? /^[A-Za-z]$/.test(character) : /^\p{L}$/u.test(character)) {
      const upper = character.toLocaleUpperCase(locale);
      if (!points || Object.hasOwn(points, upper)) letter = /^\p{L}$/u.test(upper) ? upper : character;
    }
    tile.textContent = letter;
    tile.toggleAttribute("data-blank", letter === "?");
  }
}

function addResultSection(results, title) {
  const section = document.createElement("section");
  section.className = "result-section";
  const heading = document.createElement("h3");
  heading.textContent = title;
  section.append(heading);
  results.append(section);
  return section;
}

function showWords(rack, words) {
  if (!words.length) {
    showStatus([seven.checked ? "No seven-tile plays for " : "No playable words for ", lexiconSpelling(rack),
      seven.checked ? ". Check the rack or turn off the filter." : ". Try a different rack."], "empty");
    return;
  }

  const results = document.createDocumentFragment();
  const rackLength = letterCount(rack);
  let hasFullRack = false;
  const groupByLength = sort.value === "length";
  let shorter;
  let fullList;
  let shortList;
  let lastLength;
  for (const row of words) {
    const length = letterCount(row.word);
    if (length === rackLength) {
      hasFullRack = true;
      fullList ??= appendWordList(addResultSection(results, "Uses all tiles"));
      fullList.append(createWordResult(row));
      continue;
    }
    shorter ??= addResultSection(results, "Shorter words");
    if (groupByLength && length !== lastLength) {
      const group = document.createElement("div");
      group.className = "word-group";
      const heading = document.createElement("h4");
      heading.textContent = `${length} ${length === 1 ? "letter" : "letters"}`;
      group.append(heading);
      shorter.append(group);
      shortList = appendWordList(group);
      lastLength = length;
    }
    shortList ??= appendWordList(shorter);
    shortList.append(createWordResult(row));
  }
  groups.replaceChildren(results);
  const unit = words.length === 1 ? "word" : "words";
  const summary = [`${count.format(words.length)} ${unit} for `, lexiconSpelling(rack)];
  if (!hasFullRack) summary.push(". None use all tiles.");
  showStatus(summary, "ready");
}

function showPattern({rack, pattern, words, total, offset, page, pages}) {
  patternKey.hidden = !total;
  if (!total) {
    groups.replaceChildren();
    showStatus([seven.checked ? "No seven-tile plays fit " : "No words fit ", lexiconSpelling(pattern), " with ", lexiconSpelling(rack),
      seven.checked ? ". Board letters don’t count toward seven." : ". Try a different rack, pattern, or filter."], "empty");
    return;
  }
  const results = document.createDocumentFragment();
  const list = appendWordList(addResultSection(results, "Board pattern matches"));
  for (const row of words) list.append(createWordResult(row, {pattern}));
  groups.replaceChildren(results);
  const summary = [`${count.format(total)} ${total === 1 ? "match" : "matches"} for `, lexiconSpelling(pattern), " with ", lexiconSpelling(rack), "."];
  if (pages > 1) summary.push(` Showing ${count.format(offset + 1)}–${count.format(offset + words.length)}. Page ${count.format(page)} of ${count.format(pages)}.`);
  showStatus(summary, "ready");
}

function appendWordList(parent) {
  const list = document.createElement("ul");
  list.className = "word-list";
  list.setAttribute("role", "list");
  parent.append(list);
  return list;
}

function resetResults() {
  shown = undefined;
  patternKey.hidden = true;
  request?.abort();
  request = undefined;
  setBusy(false);
  clearError();
  previewRack(input.value);
  groups.replaceChildren();
  showStatus(ready);
}

function applyLexicon() {
  const list = lexiconPicker.current;
  form.inert = form.hidden = rackResults.hidden = !list.letters;
  unsupported.hidden = list.letters;
  unsupportedReason.textContent = list.letters ? "" : list.reason ?? "";
  patternScore.hidden = !list.scoring;
  patternExample.hidden = list.locale !== "en";
  resetResults();
}

form.addEventListener("input", resetResults);
form.addEventListener("reset", () => queueMicrotask(resetResults));
document.addEventListener("lexiconchange", applyLexicon);

form.addEventListener("submit", event => {
  event.preventDefault();
  searchRack();
});
sort.addEventListener("change", () => {
  if (shown || request) searchRack();
});

function changePage(delta) {
  if (request || !shown?.pattern) return;
  const page = shown.page + delta;
  if (page >= 1 && page <= shown.pages) searchRack(page, false);
}
previous.addEventListener("click", () => changePage(-1));
next.addEventListener("click", () => changePage(1));

async function searchRack(page = 1, reset = true) {
  const list = lexiconPicker.current;
  if (!list.letters) return;
  request?.abort();
  const current = new AbortController();
  request = current;
  clearError();
  previewRack(input.value);
  if (reset) {
    shown = undefined;
    groups.replaceChildren();
    patternKey.hidden = true;
  }
  setBusy(true);
  showStatus("Finding playable words…", "loading");

  try {
    const query = new URLSearchParams(new FormData(form));
    query.set("lexicon", list.id);
    query.set("sort", sort.value);
    query.set("page", page);
    const response = await fetch(`/api/words?${query}`, { signal: current.signal });
    const data = await response.json();
    if (request !== current) return;
    if (response.ok) {
      shown = data;
      if (data.pattern) showPattern(data);
      else showWords(data.rack, data.words);
    } else if (response.status === 400) {
      shown = undefined;
      showStatus(ready);
      const field = form.elements.namedItem(data.field ?? "rack") ?? input;
      const error = field === input ? rackError : optionsError;
      if (field !== input) options.open = true;
      field.setAttribute("aria-invalid", "true");
      error.textContent = data.error;
      field.focus();
    } else {
      showStatus(`Couldn’t load the dictionary. ${data.error}`, "error");
    }
  } catch {
    if (request === current) {
      showStatus("Couldn’t reach Rack Finder. Check that the local server is running, then try again.", "error");
    }
  } finally {
    if (request === current) {
      request = undefined;
      setBusy(false);
    }
  }
}

applyLexicon();
