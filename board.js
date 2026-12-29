"use strict";

const size = 15;
const center = 112;
const grid = document.querySelector("#board-grid");
const form = document.querySelector("#board-form");
const rack = document.querySelector("#board-rack");
const updateRackTiles = bindRackTiles(rack);
const solveButton = document.querySelector("#solve-board");
const letter = document.querySelector("#board-letter");
const squareName = document.querySelector("#square-name");
const markBlank = document.querySelector("#mark-blank");
const erase = document.querySelector("#erase-square");
const entryDirection = document.querySelector("#entry-direction");
const status = document.querySelector("#board-status");
const boardError = document.querySelector("#board-error");
const boardInit = document.querySelector("#board-init");
const previewActions = document.querySelector("#preview-actions");
const viewPreview = document.querySelector("#view-preview");
const backToPlays = document.querySelector("#back-to-plays");
const jumpToRack = document.querySelector("#jump-to-rack");
const moves = document.querySelector("#board-moves");
const pagination = document.querySelector("#board-pagination");
const centerButton = document.querySelector("#board-center");
const pageForm = document.querySelector("#board-page-form");
const pageNumber = document.querySelector("#board-page-number");
const previous = document.querySelector("#board-previous");
const next = document.querySelector("#board-next");
const clearPreviewButton = document.querySelector("#clear-preview");
const previewStatus = document.querySelector("#preview-status");
const board = Array(size * size).fill(".");
const cells = [];
const premiumNames = {DL: "double letter", TL: "triple letter", DW: "double word", TW: "triple word"};
const positions = new Map();
let game = lexiconPicker.current;
let layoutRequest;
const number = new Intl.NumberFormat("en");
let premiums;
let selected = center;
let preview;
let shown;
let request;

function coordinate(i) {
  return `${String.fromCharCode(65 + i % size)}${Math.floor(i / size) + 1}`;
}

function paint(i, tile = board[i], proposed = false) {
  const cell = cells[i];
  const filled = tile !== ".";
  const blank = filled && tile === tile.toLowerCase();
  cell.classList.toggle("board-tile", filled);
  cell.classList.toggle("board-preview", proposed);
  cell.classList.toggle("board-blank", blank);
  const face = cell.firstElementChild;
  const glyph = tile.toUpperCase();
  const points = filled ? blank ? 0 : game.tile_points[glyph] : "";
  face.firstElementChild.textContent = filled ? glyph : premiums[i];
  face.lastElementChild.textContent = points;
  const value = filled ? `${proposed ? "preview" : "existing"} ${blank ? "blank as " : ""}${glyph}, tile value ${points}` : "empty";
  const premium = premiums[i] && (!filled || proposed) ? `, ${premiumNames[premiums[i]]}` : "";
  cell.setAttribute("aria-label", `${coordinate(i)}${i === center ? ", center" : ""}, ${value}${premium}`);
}

function panToSquare(i) {
  const scroller = grid.parentElement;
  if (scroller.clientWidth >= scroller.scrollWidth) return;
  const cell = cells[i];
  scroller.scrollLeft = cell.offsetLeft - (scroller.clientWidth - cell.offsetWidth) / 2;
}

function focusSquare(i) {
  cells[i].focus({preventScroll: true});
  cells[i].scrollIntoView({block: "nearest", inline: "nearest"});
}

function select(i, focus = false) {
  cells[selected].tabIndex = -1;
  cells[selected].setAttribute("aria-selected", "false");
  selected = i;
  cells[i].tabIndex = 0;
  cells[i].setAttribute("aria-selected", "true");
  squareName.textContent = coordinate(i);
  letter.setAttribute("aria-label", `Letter for ${coordinate(i)}`);
  letter.value = board[i] === "." ? "" : board[i].toUpperCase();
  erase.disabled = board[i] === ".";
  markBlank.disabled = erase.disabled || Boolean(game.blank_only?.includes(board[i].toUpperCase()));
  markBlank.setAttribute("aria-pressed", String(board[i] !== "." && board[i] === board[i].toLowerCase()));
  if (focus) focusSquare(i);
}

function initialize(layout) {
  premiums = layout;
  const header = grid.createTHead().insertRow();
  header.insertCell();
  for (let col = 0; col < size; col++) {
    const label = document.createElement("th");
    label.scope = "col";
    label.textContent = String.fromCharCode(65 + col);
    header.append(label);
  }
  const body = grid.createTBody();
  for (let row = 0; row < size; row++) {
    const line = body.insertRow();
    const label = document.createElement("th");
    label.scope = "row";
    label.textContent = row + 1;
    line.append(label);
    for (let col = 0; col < size; col++) {
      const i = row * size + col;
      const cell = line.insertCell();
      cell.className = "board-cell";
      cell.dataset.index = i;
      cell.dataset.premium = premiums[i];
      cell.tabIndex = -1;
      cell.setAttribute("role", "gridcell");
      cell.setAttribute("aria-selected", "false");
      const face = document.createElement("span");
      face.className = "board-face";
      face.setAttribute("aria-hidden", "true");
      const value = document.createElement("small");
      value.className = "face-value";
      face.append(document.createElement("span"), value);
      cell.append(face);
      cells.push(cell);
      paint(i);
    }
  }
  select(center);
  grid.parentElement.hidden = false;
  panToSquare(center);
  document.querySelector("#board-controls").hidden = false;
  boardInit.hidden = true;
  solveButton.disabled = centerButton.disabled = false;
}

function showStatus(text, state = "idle") {
  status.dataset.state = state;
  status.textContent = state === "error" ? "" : text;
  boardError.hidden = state !== "error";
  boardError.textContent = state === "error" ? text : "";
}

function clearPreview() {
  if (!preview) return;
  for (const [i] of preview.placed) paint(i);
  preview = undefined;
  moves.querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
  previewStatus.textContent = "";
  previewActions.hidden = backToPlays.hidden = true;
}

function refreshControls() {
  solveButton.disabled = !game.board || !premiums || Boolean(request);
  solveButton.textContent = request ? "Solving…" : "Solve board";
  moves.setAttribute("aria-busy", String(Boolean(request)));
  pagination.hidden = !(shown?.pages > 1);
  previous.setAttribute("aria-disabled", String(Boolean(request) || shown?.page <= 1));
  next.setAttribute("aria-disabled", String(Boolean(request) || shown?.page >= shown?.pages));
  pageForm.querySelector("button").setAttribute("aria-disabled", String(Boolean(request)));
}

function resetResults() {
  request?.abort();
  request = undefined;
  shown = undefined;
  rack.removeAttribute("aria-invalid");
  clearPreview();
  moves.replaceChildren();
  refreshControls();
  showStatus("Add your rack to see legal plays ranked by score.");
}

function writeTile(tile, advance, focus) {
  resetResults();
  board[selected] = tile;
  paint(selected);
  let nextSquare = selected;
  if (advance && entryDirection.value === "Across" && selected % size < size - 1) nextSquare++;
  if (advance && entryDirection.value === "Down" && selected < size * (size - 1)) nextSquare += size;
  select(nextSquare, focus);
  if (!focus && advance) {
    cells[nextSquare].scrollIntoView({block: "nearest", inline: "nearest"});
    letter.select();
  }
}

grid.addEventListener("focusin", event => {
  if (event.target.matches(".board-cell")) select(Number(event.target.dataset.index));
});
grid.addEventListener("click", event => {
  const cell = event.target.closest(".board-cell");
  if (cell) focusSquare(Number(cell.dataset.index));
});
grid.addEventListener("keydown", event => {
  if (!event.target.matches(".board-cell") || event.altKey || event.ctrlKey || event.metaKey) return;
  const key = event.key;
  const row = Math.floor(selected / size);
  const col = selected % size;
  const offsets = {ArrowLeft: col > 0 ? -1 : 0, ArrowRight: col < size - 1 ? 1 : 0,
                   ArrowUp: row > 0 ? -size : 0, ArrowDown: row < size - 1 ? size : 0};
  if (Object.hasOwn(offsets, key)) select(selected + offsets[key], true);
  else if (key === "Backspace" || key === "Delete") writeTile(".", false, true);
  else if (key === "Enter") { letter.focus(); letter.select(); }
  else if (tileLetter(key)) writeTile(boardTile(key, event.shiftKey), true, true);
  else return;
  event.preventDefault();
});
function tileLetter(value) {
  const normalized = value.normalize("NFC");
  if ([...normalized].length !== 1) return "";
  const glyph = normalized.toUpperCase();
  return game.tile_points && (Object.hasOwn(game.tile_points, glyph) ||
    glyph && game.blank_only?.includes(glyph)) ? glyph : "";
}

function boardTile(value, blank = false) {
  const glyph = tileLetter(value);
  return blank || game.blank_only?.includes(glyph) ? glyph.toLowerCase() : glyph;
}

function enterLetter() {
  if (tileLetter(letter.value)) writeTile(boardTile(letter.value), true, false);
  else if (!letter.value) writeTile(".", false, false);
  else select(selected);
}
letter.addEventListener("focus", () => letter.select());
letter.addEventListener("input", event => { if (!event.isComposing) enterLetter(); });
erase.addEventListener("click", () => writeTile(".", false, true));
markBlank.addEventListener("click", () => {
  const tile = board[selected];
  if (!game.blank_only?.includes(tile.toUpperCase())) {
    writeTile(boardTile(tile, tile === tile.toUpperCase()), false, false);
  }
});
centerButton.addEventListener("click", () => select(center, true));

function previewMove(move, button) {
  clearPreview();
  preview = move;
  for (const [i, tile, blank] of move.placed) paint(i, blank ? tile.toLowerCase() : tile, true);
  button.setAttribute("aria-pressed", "true");
  previewActions.hidden = backToPlays.hidden = false;
  previewStatus.textContent = `Preview: ${move.word}, ${move.start} ${move.direction.toLowerCase()}, ${move.score} points. Board unchanged.`;
  select(move.placed[0][0]);
  panToSquare(selected);
}

function addMove(move) {
  const row = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.className = "board-move";
  button.setAttribute("aria-pressed", "false");
  const heading = document.createElement("strong");
  heading.textContent = move.word;
  heading.lang = game.locale;
  heading.dir = "auto";
  const scoreLabel = document.createElement("span");
  scoreLabel.className = "move-score";
  scoreLabel.textContent = `${move.score} pt`;
  const position = document.createElement("span");
  position.className = "move-position";
  position.textContent = `${move.start} ${move.direction.toLowerCase()}`;
  const placement = document.createElement("span");
  placement.className = "move-tiles";
  placement.textContent = move.placed.map(([i, tile, blank]) => `${tile}${blank ? " (blank)" : ""} at ${coordinate(i)}`).join(", ");
  button.append(heading, position, scoreLabel, placement);
  button.addEventListener("click", () => previewMove(move, button));
  const breakdown = document.createElement("p");
  breakdown.className = "move-breakdown";
  const scores = move.words.map(([word, start, direction, score, subtotal, multiplier]) =>
    `${word} ${start} ${direction.toLowerCase()}: ${multiplier === 1 ? score : `${subtotal} × ${multiplier} = ${score}`}`);
  if (move.bonus) scores.push(`Seven tiles: +${move.bonus}`);
  breakdown.textContent = scores.join("; ");
  row.append(button, breakdown);
  return row;
}

async function findMoves(page = 1) {
  if (!game.board || !premiums) return;
  request?.abort();
  const current = new AbortController();
  request = current;
  if (page === 1 && !shown) moves.replaceChildren();
  showStatus("Finding legal plays…", "loading");
  refreshControls();
  try {
    const response = await fetch("/api/board/solve", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({board: board.join(""), rack: rack.value, page, lexicon: game.id}), signal: current.signal});
    const data = await response.json();
    if (request !== current) return;
    if (!response.ok) {
      showStatus(response.status === 503 ? `Couldn’t load the dictionary. ${data.error}` : data.error, "error");
      if (data.field === "rack") {
        rack.setAttribute("aria-invalid", "true");
        rack.focus();
      }
      return;
    }
    clearPreview();
    shown = data;
    pageNumber.max = data.pages;
    pageNumber.value = data.page;
    const list = document.createDocumentFragment();
    for (const move of data.moves) list.append(addMove(move));
    moves.start = data.offset + 1;
    moves.replaceChildren(list);
    const total = number.format(data.total);
    const range = ` Showing ${number.format(data.offset + 1)}–${number.format(data.offset + data.moves.length)}. Page ${number.format(data.page)} of ${number.format(data.pages)}.`;
    showStatus(data.total ? `${total} legal ${data.total === 1 ? "play" : "plays"}.${data.pages > 1 ? range : ""}`
      : "No legal plays with this rack and position. Check the entered tiles or try a different rack.", data.total ? "ready" : "empty");
  } catch {
    if (request === current) showStatus("Couldn’t reach the board solver. Check that the local server is running and try again.", "error");
  } finally {
    if (request === current) {
      request = undefined;
      refreshControls();
    }
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  if (!premiums) return;
  resetResults();
  findMoves();
});
rack.addEventListener("input", () => {
  updateRackTiles();
  resetResults();
});
jumpToRack.addEventListener("click", event => {
  event.preventDefault();
  rack.focus();
});
viewPreview.addEventListener("click", () => focusSquare(preview.placed[0][0]));
backToPlays.addEventListener("click", event => {
  event.preventDefault();
  moves.querySelector('[aria-pressed="true"]')?.focus();
});
clearPreviewButton.addEventListener("click", () => {
  const button = moves.querySelector('[aria-pressed="true"]');
  clearPreview();
  button?.focus();
});
previous.addEventListener("click", () => { if (!request && shown?.page > 1) findMoves(shown.page - 1); });
next.addEventListener("click", () => { if (!request && shown?.page < shown?.pages) findMoves(shown.page + 1); });
pageForm.addEventListener("submit", event => {
  event.preventDefault();
  const page = pageNumber.valueAsNumber;
  if (!request && shown && page !== shown.page) findMoves(page);
});

function gameKey(list) {
  return list.board ? list.rules || "English Scrabble" : null;
}

async function loadLayout() {
  if (!game.board || premiums) return;
  layoutRequest?.abort();
  const current = new AbortController();
  layoutRequest = current;
  boardInit.dataset.state = "loading";
  boardInit.textContent = "Loading the board…";
  try {
    const response = await fetch(`/api/board/layout?${new URLSearchParams({lexicon: game.id})}`, {signal: current.signal});
    if (!response.ok) throw new Error("Board layout could not load");
    const layout = await response.json();
    if (layoutRequest === current) {
      layoutRequest = undefined;
      initialize(layout);
    }
  } catch {
    if (layoutRequest === current) {
      layoutRequest = undefined;
      boardInit.dataset.state = "error";
      boardInit.textContent = "Couldn’t load the board. Check the local server and reload this page.";
    }
  }
}

document.addEventListener("lexiconchange", () => {
  const oldKey = gameKey(game);
  const next = lexiconPicker.current;
  const newKey = gameKey(next);
  resetResults();
  layoutRequest?.abort();
  layoutRequest = undefined;
  if (oldKey !== newKey && oldKey) positions.set(oldKey, {board: board.slice(), rack: rack.value, selected});
  game = next;
  if (oldKey !== newKey && newKey) {
    const position = positions.get(newKey);
    for (let i = 0; i < board.length; i++) {
      board[i] = position?.board[i] ?? ".";
      if (premiums) paint(i);
    }
    rack.value = position?.rack ?? "";
    if (premiums) {
      select(position?.selected ?? center);
      panToSquare(selected);
    }
  }
  updateRackTiles();
  refreshControls();
  if (game.board) loadLayout();
});
lexiconPicker.ready.then(() => {
  game = lexiconPicker.current;
  if (!layoutRequest) loadLayout();
});
