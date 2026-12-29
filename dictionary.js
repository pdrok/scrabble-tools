"use strict";

const form = document.querySelector("#dictionary-form");
const mode = form.elements.namedItem("mode");
const input = document.querySelector("#dictionary-query");
const queryLabel = document.querySelector("#dictionary-query-label");
const queryHint = document.querySelector("#dictionary-hint");
const hooksMode = document.querySelector("#hooks-mode");
const hooksInput = hooksMode.querySelector("input");
const unsupported = document.querySelector("#dictionary-unsupported");
const unsupportedReason = document.querySelector("#dictionary-unsupported-reason");
const quickLists = document.querySelector("#dictionary-quick-lists");
const qWithoutU = quickLists.querySelector('[data-word-list="q-without-u"]');
const extensionField = document.querySelector("#extension-field");
const rackLabel = document.querySelector("#extension-rack-label");
const listButtons = document.querySelectorAll("[data-word-list]");
const extensionPurpose = document.querySelector("#extension-purpose");
const rackInput = document.querySelector("#extension-rack");
const rackError = document.querySelector("#extension-error");
const title = document.querySelector("#dictionary-results-title");
const sortControl = document.querySelector("#dictionary-sort");
const sort = document.querySelector("#result-sort");
const scoreNote = document.querySelector("#dictionary-score-note");
const extensionKey = document.querySelector("#extension-key");
const extensionBlankPoints = document.querySelector("#extension-blank-points");
const searchButton = document.querySelector("#dictionary-search");
const searchError = document.querySelector("#dictionary-error");
const status = document.querySelector("#dictionary-status");
const groups = document.querySelector("#dictionary-groups");
const pager = document.querySelector("#dictionary-pagination");
const pageForm = document.querySelector("#page-form");
const pageInput = document.querySelector("#page-number");
const previous = document.querySelector("#previous-page");
const next = document.querySelector("#next-page");
const go = document.querySelector("#go-page");
const pageError = document.querySelector("#page-error");
const count = new Intl.NumberFormat("en");
let request;
let shown;
let activeList;

function isExact() {
  return mode.value === "exact";
}

function readyMessage() {
  if (isExact()) return "Enter a whole word to check.";
  if (mode.value === "hooks") return "Enter a whole word to find one-letter hooks.";
  return !rackInput.disabled && rackInput.value.trim() ? "Search to find words that use your rack tiles." : "Enter a word or fragment to search.";
}

function showStatus(message, state = "idle") {
  status.dataset.state = state;
  if (Array.isArray(message)) status.replaceChildren(...message);
  else status.textContent = message;
}

function syncPager() {
  pager.hidden = !(shown?.pages > 1);
  previous.setAttribute("aria-disabled", String(!!request || !shown || shown.page <= 1));
  next.setAttribute("aria-disabled", String(!!request || !shown || shown.page >= shown.pages));
  go.setAttribute("aria-disabled", String(!!request));
}

function setBusy(busy) {
  searchButton.disabled = busy;
  searchButton.textContent = busy ? (isExact() ? "Checking…" : "Searching…")
    : isExact() ? "Check word" : mode.value === "hooks" ? "Find hooks"
      : !rackInput.disabled && rackInput.value.trim() ? "Find extensions" : "Search dictionary";
  groups.setAttribute("aria-busy", String(busy));
  syncPager();
}

function clearSearch() {
  request?.abort();
  request = undefined;
  shown = undefined;
  input.removeAttribute("aria-invalid");
  rackInput.removeAttribute("aria-invalid");
  searchError.textContent = "";
  rackError.textContent = "";
  const exact = isExact();
  const hooks = mode.value === "hooks";
  const letters = lexiconPicker.current.letters;
  const extending = letters && !exact && !hooks && Boolean(rackInput.value.trim());
  queryLabel.textContent = exact ? "Word to check" : hooks ? "Word to hook" : "Word or fragment";
  queryHint.textContent = lexiconPicker.current.id === "en-local" ? "A–Z letters only."
    : hooks || extending ? "Use letters from the selected list."
      : "Use the spelling in this list, including any accents or punctuation.";
  rackLabel.textContent = hooks ? "Rack to check" : "Rack to extend with";
  extensionPurpose.textContent = hooks ? "Each one-letter hook is a separate option." : "Adds tiles at either end.";
  extensionField.hidden = rackInput.disabled = exact || !letters;
  scoreNote.hidden = true;
  sort.disabled = sortControl.hidden = exact && !activeList;
  for (const button of listButtons) {
    const selected = button.dataset.wordList === activeList;
    button.setAttribute("aria-pressed", String(selected));
    if (selected) title.textContent = button.textContent;
  }
  if (!activeList) {
    title.textContent = exact ? "Word check result" : hooks ? "One-letter hooks"
      : extending ? "Rack extensions" : "Dictionary matches";
  }
  scoreNote.textContent = hooks && !activeList ? "Points count the added letter only."
    : extending && !activeList ? "Points count the added tiles only."
    : activeList ? "Points count the whole word."
    : "Points count the whole word. Exact matches stay first.";
  scoreNote.append(" No board premiums, crosswords, or bingo bonus.");
  extensionKey.hidden = true;
  pageError.hidden = true;
  groups.replaceChildren();
  setBusy(false);
}

function createGroup(title, words, start, end, base = "", hookSide = "") {
  const section = document.createElement("section");
  section.className = "result-section";
  const heading = document.createElement("h3");
  heading.textContent = title;
  const list = document.createElement("ul");
  list.className = "word-list";
  list.setAttribute("role", "list");
  for (let i = start; i < end; i++) {
    list.append(createWordResult(words[i], {base, hookSide}));
  }
  section.append(heading, list);
  return section;
}

function showPage(data) {
  const { query, rack, list, words, total, offset, page, pages } = data;
  shown = data;
  pageInput.value = page;
  pageInput.max = pages;
  if (!total) {
    showStatus(list ? "No words in this list."
      : rack ? ["No extensions for ", lexiconSpelling(query), " with ", lexiconSpelling(rack), ". Try a different rack or spelling."]
        : ["No dictionary matches for ", lexiconSpelling(query), ". Try another spelling or a shorter fragment."], "empty");
    return;
  }

  const results = document.createDocumentFragment();
  if (rack) {
    extensionKey.hidden = false;
    results.append(createGroup("Words you can make", words, 0, words.length, query));
  } else if (list) {
    results.append(createGroup("Words in the local list", words, 0, words.length));
  } else {
    const exact = (words[0].exact ?? (words[0].word === query)) ? 1 : 0;
    if (exact) results.append(createGroup("Exact match", words, 0, 1));
    if (words.length > exact) results.append(createGroup("Substring matches", words, exact, words.length));
  }
  groups.replaceChildren(results);

  const summary = list ? [`${count.format(total)} ${total === 1 ? "word" : "words"} in this list.`]
    : rack ? [`${count.format(total)} ${total === 1 ? "extension" : "extensions"} for `, lexiconSpelling(query), " with ", lexiconSpelling(rack), "."]
      : [`${count.format(total)} ${total === 1 ? "match" : "matches"} for `, lexiconSpelling(query), "."];
  if (pages > 1) summary.push(` Showing ${count.format(offset + 1)}–${count.format(offset + words.length)}. Page ${count.format(page)} of ${count.format(pages)}.`);
  scoreNote.hidden = !lexiconPicker.current.scoring;
  showStatus(summary, "ready");
}

function showHooks({query, found, front, back}) {
  if (!found) {
    showStatus([lexiconSpelling(query), " is not in this word list. Enter a word from the list to find hooks."], "empty");
    return;
  }
  const total = front.length + back.length;
  if (!total) {
    showStatus(["No one-letter hooks for ", lexiconSpelling(query), " in this word list."], "empty");
    return;
  }
  for (const [side, rows] of [["Front", front], ["Back", back]]) {
    const section = createGroup(`${side} hooks`, rows, 0, rows.length, query, side.toLowerCase());
    if (!rows.length) {
      const empty = document.createElement("p");
      empty.className = "hook-empty";
      empty.textContent = `No ${side.toLowerCase()} hooks.`;
      section.lastElementChild.replaceWith(empty);
    }
    groups.append(section);
  }
  scoreNote.hidden = !lexiconPicker.current.scoring;
  showStatus([`${total} ${total === 1 ? "hook" : "hooks"} for `, lexiconSpelling(query), "."], "ready");
}

function showLoadError(message) {
  if (shown) {
    pageError.hidden = false;
    pageError.textContent = message;
  } else {
    showStatus(message, "error");
  }
}

async function loadPage(query, rack, page) {
  const list = activeList;
  const lexicon = lexiconPicker.current;
  const exact = !list && isExact();
  const hooks = !list && mode.value === "hooks";
  const current = new AbortController();
  request = current;
  pageError.hidden = true;
  pageError.textContent = "";
  setBusy(true);
  if (!shown) showStatus(exact ? "Checking this word list…" : hooks ? "Looking for hooks…"
    : list ? "Loading the word list…" : "Searching the dictionary…", "loading");
  try {
    const params = new URLSearchParams(list ? {list} : {q: query});
    params.set("lexicon", lexicon.id);
    if (!exact) params.set("sort", sort.value);
    if (!list && !exact && lexicon.letters) params.set("rack", rack);
    if (!exact && !hooks) params.set("page", page);
    const endpoint = list ? "/api/dictionary/list" : hooks ? "/api/dictionary/hooks"
      : exact ? "/api/dictionary/check" : "/api/dictionary";
    const response = await fetch(`${endpoint}?${params}`, { signal: current.signal });
    const data = await response.json();
    if (request !== current) return;
    if (response.ok) {
      if (exact) {
        const verdict = data.found ? "In this word list" : "Not in this word list";
        showStatus([lexiconSpelling(data.word), ` — ${verdict}.`], data.found ? "found" : "not-found");
      } else if (hooks) {
        shown = data;
        showHooks(data);
      } else {
        showPage(data);
      }
    } else if (response.status === 400 && !shown && !list) {
      showStatus(readyMessage());
      const field = data.field === "rack" ? rackInput : input;
      const error = field === rackInput ? rackError : searchError;
      field.setAttribute("aria-invalid", "true");
      error.textContent = data.error;
      field.focus();
    } else {
      showLoadError(`${exact ? "Couldn’t check this word list." : "Couldn’t load dictionary results."} ${data.error}`);
    }
  } catch {
    if (request === current) {
      showLoadError("Couldn’t reach the dictionary search. Check that the local server is running, then try again.");
    }
  } finally {
    if (request === current) {
      request = undefined;
      setBusy(false);
    }
  }
}

function changePage(page) {
  if (!request && shown?.pages > 1 && page !== shown.page && page >= 1 && page <= shown.pages) {
    loadPage(shown.query, shown.rack ?? "", page);
  }
}

function resetResults() {
  activeList = undefined;
  clearSearch();
  showStatus(readyMessage());
}

function applyLexicon() {
  const list = lexiconPicker.current;
  hooksMode.hidden = hooksInput.disabled = !list.letters;
  if (!list.letters && mode.value === "hooks") mode.value = "search";
  quickLists.hidden = !list.letters;
  qWithoutU.hidden = qWithoutU.disabled = !list.letters || list.locale !== "en";
  unsupported.hidden = list.letters;
  unsupportedReason.textContent = !list.letters && list.reason ? ` ${list.reason}` : "";
  extensionBlankPoints.hidden = !list.scoring;
  resetResults();
}

form.addEventListener("input", resetResults);
form.addEventListener("reset", () => queueMicrotask(applyLexicon));
document.addEventListener("lexiconchange", applyLexicon);
form.addEventListener("submit", event => {
  event.preventDefault();
  activeList = undefined;
  searchDictionary();
});
sort.addEventListener("change", () => {
  if (shown || request || activeList) searchDictionary();
});
for (const button of listButtons) {
  button.addEventListener("click", () => {
    const list = button.dataset.wordList;
    if (activeList === list) {
      activeList = undefined;
      clearSearch();
      showStatus(readyMessage());
    } else {
      activeList = list;
      searchDictionary();
    }
  });
}

function searchDictionary() {
  clearSearch();
  loadPage(input.value, rackInput.disabled ? "" : rackInput.value, 1);
}
previous.addEventListener("click", () => { if (shown) changePage(shown.page - 1); });
next.addEventListener("click", () => { if (shown) changePage(shown.page + 1); });
pageForm.addEventListener("submit", event => {
  event.preventDefault();
  changePage(pageInput.valueAsNumber);
});

applyLexicon();
