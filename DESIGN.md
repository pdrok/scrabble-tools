---
name: Scrabble tools
description: Dark, board-first word analysis with a warm tile ledger and amber game readouts.
colors:
  ground: '#060405'
  surface: '#0b0607'
  panel: '#12090a'
  ink: '#f4e8dc'
  text: '#e1d6cd'
  muted: '#bbaca4'
  rule: '#392e2d'
  edge: '#77655a'
  subtle: '#201817'
  pressed: '#2c221d'
  accent: '#f08724'
  accent-hover: '#ffaa53'
  accent-active: '#df7e25'
  mint: '#5ee39b'
  success-surface: '#092015'
  fault: '#e31c18'
  error: '#ff9d93'
  error-surface: '#250e10'
  focus: '#4c96ff'
  selection: '#182434'
  tile: '#2b241f'
  board-empty: '#191415'
  premium-dl: '#192632'
  premium-tl: '#1e3649'
  premium-dw: '#35251b'
  premium-tw: '#4a3223'
typography:
  title:
    fontFamily: 'Barlow Condensed, system-ui, sans-serif'
    fontSize: '2.5rem'
    fontWeight: 600
    lineHeight: 1
    letterSpacing: '0.055em'
  title-phone:
    fontFamily: 'Barlow Condensed, system-ui, sans-serif'
    fontSize: '2rem'
  heading:
    fontFamily: 'Barlow Condensed, system-ui, sans-serif'
    fontSize: '1.375rem'
    fontWeight: 600
    lineHeight: 1.15
  group:
    fontSize: '1.125rem'
  body:
    fontFamily: 'system-ui, sans-serif'
    fontSize: '1rem'
    lineHeight: 1.5
  metadata:
    fontSize: '0.875rem'
  caption:
    fontSize: '0.75rem'
  score:
    fontFamily: 'Share Tech Mono, ui-monospace, monospace'
    fontSize: '1rem'
    fontWeight: 400
    lineHeight: 1.25
  tile-value:
    fontSize: '0.6875rem'
rounded:
  square: '0px'
spacing:
  xs: '0.25rem'
  sm: '0.5rem'
  md: '0.75rem'
  lg: '1rem'
  xl: '1.5rem'
  section: '2rem'
components:
  button-primary:
    backgroundColor: '{colors.accent}'
    textColor: '{colors.ground}'
    rounded: '{rounded.square}'
    height: '2.75rem'
  input:
    backgroundColor: '{colors.surface}'
    textColor: '{colors.text}'
    rounded: '{rounded.square}'
    height: '2.75rem'
  tile:
    backgroundColor: '{colors.tile}'
    textColor: '{colors.ink}'
    rounded: '{rounded.square}'
---

# Design System: Scrabble tools

## Overview

**Amber workbench.** The board and lookup ledgers are the interface, not decoration. A dark ground, condensed headings, and compact, aligned readouts frame actual word-list and board data.

Reference: Soham Waychal’s [Evangelion UI](https://www.ff.bio/ui/evangelion), its [Theming](https://www.ff.bio/ui/evangelion/docs/theming), [Installation](https://www.ff.bio/ui/evangelion/docs/installation), [Typeset](https://www.ff.bio/ui/evangelion/typeset), and [MIT component registry](https://www.ff.bio/r/eva-ui.json). Original supplies palette, type and solid primary actions; Modern supplies framing restraint; Mono is the test that states still read in grayscale. The rendered square controls and tightly ruled tables informed the layout. App HTML, CSS and JavaScript are original native implementations; no registry source, branding, demo art or effects are shipped.

## Colors

Near-black ground, warmer panels and ink make the work surface. Amber is for primary actions, active navigation, selected board coordinates and scores. Mint is for a positive exact verdict; light fault text and vermilion edges are reserved for errors. Blue is for keyboard focus and move previews; a plus and text identify previews independently of blue. Use neutral rules and a higher-contrast edge for actionable controls. Premium colors supplement the printed DL, TL, DW and TW codes; they never replace them.

## Typography

Use locally hosted **Barlow Condensed 600** for short English headings, primary actions and navigation, and **Share Tech Mono 400** for scores, coordinates and values. Keep body, form text, result spellings and tile glyphs in the system sans stack for readable letters and multilingual fallback. Do not uppercase result spellings in CSS. Use tabular figures, right-aligned scores and bidi-isolated spelling spans. The Latin WOFF2 files use `font-display: swap`; [Barlow](https://github.com/google/fonts/tree/main/ofl/barlowcondensed) and [Share Tech Mono](https://github.com/google/fonts/tree/main/ofl/sharetechmono) each ship with their verbatim SIL OFL 1.1 notice in `fonts/`.

## Layout

Use the 4/8/12/16/24/32px rhythm. Wide lookup pages pair a 288–352px input panel with results. Rack stacks below 720px and Word Finder stacks below 800px; tablet dictionary fields share a baseline when both are visible. Desktop Board Solver has an up-to-688px board area and adjacent rack and analysis; above 1024×800 the score rail scrolls independently. Below 928px the board centers and the rack and results follow. Only the grid pans horizontally on phones. At narrow widths the four route links reflow into two rows and form controls may stack. The board fits its region above the minimum and has 225 coordinate-addressable cells.

The rules guide uses a system-sans reading column capped at 70ch. Contents sit in a sticky rail when width and height permit, and precede the article on smaller screens. Diagrams use existing board colors and square faces; captions and coordinate tables carry the same information without hue or script.

## Elevation & Depth

Flat surfaces; no glow, texture or gradient. Control fills and edges change over 120ms; reduced motion removes these transitions. Keyboard focus appears immediately. Preview is a persistent state until cleared, not an animation.

## Shapes

Square controls with one-pixel boundaries and 44px minimum height at the default root size. Focus uses an offset two-pixel ring except inside the board, where it is inset. Board tiles use a solid face, dash for an assigned blank, and plus for proposed placement. A corner mark and inset frame show the selected square independently of its face.

## Components

- **Forms and navigation:** Native controls, persistent labels, an amber main action, neutral secondary controls, checks and radios with native marks, and a skip link. Word lookup modes are a native radio group with a visible selection line. Invalid fields receive an error message, not red alone.
- **Rack:** Seven stable cells, explicit question mark and dashed edge for blanks. Values appear only for scored lists, sourced from current game metadata; a description on the input exposes the values to assistive technology.
- **Lookup ledger:** Preserve list order and source spellings. Show points when applicable, with actual length and blank usage under the spelling. Underline added letters and outline assigned blanks with dashes. Exact hits, misses, loading and errors have distinct text.
- **Board and move ledger:** Grid coordinates and premium codes are always textual. Occupied tiles carry their face value; existing and proposed blanks each retain a dash and zero. Moves retain rank, spelling, start/direction, total and actual score breakdown. The selected move has a border, pressed state and a separate preview summary. View/back/clear controls never commit a move.

## Do's and Don'ts

- Do check state with shape and text as well as hue, native focus order, and narrow board panning.
- Do keep dictionary spellings in the language of the selected list and use tile scores only when rules exist.
- Don't add theme switching, fictional telemetry, ornament, motion effects, or amber borders around every region.
- Don't replace browser inputs or move spelling, coordinate or score away from their row.
