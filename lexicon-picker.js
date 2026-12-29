"use strict";

window.lexiconPicker = (() => {
  const defaultList = {
    id: "en-local", locale: "en", language: "English", edition: "Local dictionary",
    scoring: true, board: true, letters: true, rules: null,
    tile_points: Object.fromEntries([[1, "AEILNORSTU"], [2, "DG"], [3, "BCMP"], [4, "FHVWY"],
      [5, "K"], [8, "JX"], [10, "QZ"]].flatMap(([points, letters]) => [...letters].map(tile => [tile, points]))),
  };
  const preference = "scrabble.lexicon";
  const select = document.querySelector("#lexicon-select");
  const caption = document.querySelector("#lexicon-source");
  const status = document.querySelector("#lexicon-status");
  const languageFields = document.querySelectorAll("[data-lexicon-language]");
  const blankHint = document.querySelector("[data-blank-only-hint]");
  const sort = document.querySelector("[data-unscored-sort]");
  const pointsOption = sort?.querySelector('option[value="points"]');
  const boardWorkspace = document.querySelector("#board-workspace");
  const boardNote = document.querySelector("#board-unsupported");
  const boardReason = document.querySelector("#board-unsupported-reason");
  const lists = new Map([[defaultList.id, defaultList]]);
  let current = defaultList;

  function selectList(id) {
    const next = lists.get(id) ?? lists.get(defaultList.id);
    const changed = current.id !== next.id;
    current = next;
    select.value = current.id;
    if (current.id === defaultList.id) {
      caption.textContent = "Local dictionary, edition unverified";
    } else {
      const modes = current.scoring ? "tile points available" : current.letters ? "letter search, no tile points" : "spelling search only";
      caption.textContent = current.scoring ? `${current.rules} · ${modes}` : `${current.edition} · ${modes}`;
    }
    for (const field of languageFields) field.lang = current.locale;
    blankHint.textContent = current.blank_only ? ` ${[...current.blank_only].join(", ")} can only be played as blanks.` : "";
    if (pointsOption && current.scoring !== Boolean(pointsOption.parentNode)) {
      if (current.scoring) sort.prepend(pointsOption);
      else {
        if (sort.value === "points") sort.value = sort.dataset.unscoredSort;
        pointsOption.remove();
      }
    }
    if (boardWorkspace) {
      boardWorkspace.hidden = boardWorkspace.inert = !current.board;
      boardNote.hidden = current.board;
      boardReason.textContent = current.board ? "" : current.reason ?? "";
    }
    if (changed) {
      status.textContent = `Selected word list: ${current.language} — ${current.edition}.`;
      document.dispatchEvent(new CustomEvent("lexiconchange", {detail: current}));
    }
  }

  function restore() {
    let id;
    try {
      id = localStorage.getItem(preference);
    } catch {
      id = current.id;
    }
    selectList(id);
  }

  select.addEventListener("change", () => {
    selectList(select.value);
    try {
      localStorage.setItem(preference, current.id);
    } catch {
      // Choosing a list still works when storage is blocked.
    }
  });

  selectList(defaultList.id);

  const ready = (async () => {
    try {
      const response = await fetch("/api/lexicons");
      if (!response.ok) throw new Error("Could not load word lists");
      const {lexicons} = await response.json();
      const languages = new Map();
      for (const list of lexicons) {
        lists.set(list.id, list);
        let group = languages.get(list.language);
        if (!group) {
          group = document.createElement("optgroup");
          group.label = list.language;
          languages.set(list.language, group);
        }
        group.append(new Option(`${list.language} — ${list.edition}`, list.id));
      }
      select.replaceChildren(...languages.values());
      select.disabled = false;
      restore();
      window.addEventListener("pageshow", event => {
        if (event.persisted) restore();
      });
      window.addEventListener("storage", event => {
        if (event.key === preference || event.key === null) restore();
      });
    } catch {
      status.classList.remove("visually-hidden");
      status.textContent = "Other word lists couldn’t load. You can still use the local English list or reload to try again.";
    }
    return current;
  })();

  return {get current() { return current; }, ready};
})();

function bindRackTiles(input) {
  const rack = input.form.querySelector(".tiles");
  const summary = input.form.querySelector(".tile-summary");
  const faces = Array.from({length: 7}, () => {
    const tile = document.createElement("span");
    tile.className = "tile";
    const glyph = document.createElement("bdi");
    const points = document.createElement("small");
    points.className = "face-value";
    tile.append(glyph, points);
    rack.append(tile);
    return tile;
  });
  function update() {
    const {id, locale, letters, scoring, tile_points: points} = lexiconPicker.current;
    const legacy = id === "en-local";
    const trimmed = input.value.trim();
    const tiles = (legacy ? trimmed : trimmed.normalize("NFC"))[Symbol.iterator]();
    rack.lang = locale;
    const values = [];
    for (const face of faces) {
      const {value: character = ""} = tiles.next();
      let glyph = "";
      if (letters && character === "?") glyph = character;
      else if (letters && (legacy ? /^[A-Za-z]$/.test(character) : /^\p{L}$/u.test(character))) {
        const upper = character.toLocaleUpperCase(locale);
        if (!points || Object.hasOwn(points, upper)) glyph = /^\p{L}$/u.test(upper) ? upper : character;
      }
      const blank = glyph === "?";
      const value = scoring && glyph ? (blank ? 0 : points?.[glyph] ?? "") : "";
      face.firstElementChild.textContent = glyph;
      face.lastElementChild.textContent = value;
      if (value !== "") values.push(`${blank ? "blank" : glyph}: ${value} ${value === 1 ? "point" : "points"}`);
      face.toggleAttribute("data-tile", Boolean(glyph));
      face.toggleAttribute("data-blank", blank);
    }
    summary.textContent = values.length ? `Tile values: ${values.join("; ")}.` : "";
  }
  lexiconPicker.ready.then(update);
  return update;
}
