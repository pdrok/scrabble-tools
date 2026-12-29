---
name: Scrabble tools
description: A compact, Vital-inspired work surface for local word and board searches.
colors:
  ground: '#fafafa'
  surface: '#ffffff'
  ink: '#292929'
  text: '#444444'
  muted: '#595959'
  rule: '#dedede'
  row-rule: '#eeeeee'
  edge: '#888888'
  subtle: '#f2f2f2'
  pressed: '#e9e9e9'
  accent: '#c9282e'
  accent-hover: '#ad2027'
  accent-active: '#8f181e'
  focus: '#24578c'
  selection: '#eaf1f8'
  error: '#9b1d25'
  error-surface: '#fff0f1'
  board-empty: '#edf0f2'
  premium-dl: '#d9e7ef'
  premium-tl: '#c0d8e7'
  premium-dw: '#f1dedf'
  premium-tw: '#e5bfc3'
typography:
  title:
    fontFamily: 'Helvetica Neue, Helvetica, Arial, Liberation Sans, sans-serif'
    fontSize: '1.875rem'
    fontWeight: 400
    lineHeight: 1.25
    letterSpacing: normal
  title-phone:
    fontSize: '1.625rem'
    fontWeight: 400
    lineHeight: 1.25
  heading:
    fontSize: '1.25rem'
    fontWeight: 400
    lineHeight: 1.35
  body:
    fontSize: '1rem'
    fontWeight: 400
    lineHeight: 1.55
  metadata:
    fontSize: '0.875rem'
  caption:
    fontSize: '0.75rem'
  tile-value:
    fontSize: '0.625rem'
rounded:
  control: '0.1875rem'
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
    textColor: '{colors.surface}'
    rounded: '{rounded.control}'
    height: '2.9375rem'
  input:
    backgroundColor: '{colors.surface}'
    textColor: '{colors.text}'
    rounded: '{rounded.control}'
    height: '2.9375rem'
  tile:
    backgroundColor: '{colors.surface}'
    textColor: '{colors.ink}'
    rounded: '{rounded.control}'
---

# Design System: Scrabble tools

## Overview

**Compact work surface.** Use Vital’s regular-weight hierarchy, near-white surfaces, exact control alignment and ruled lists. Put the tool before the styling: input above results on the finders, a board and adjacent score rail on wide screens. The active tool and the main submit have restrained red cues. The rest of the affordances use shape, text, and neutral contrast.

References: [Vital](https://vitalcss.com/), [Get Started](https://vitalcss.com/get-started/), [Components](https://vitalcss.com/components/), [Layouts](https://vitalcss.com/layouts/), and [Doximity’s source](https://github.com/doximity/vital). The live components use 17px/28.9px body, 34px and 25.5px regular headings, approximately 47–48px form controls, and roughly 2.6px corners. The app uses a denser 16px/24.8px body, 30px/37.5px title (26px on phones), 20px/27px section headings, and 47px main controls. Keep the app CSS native: do not vendor the Apache-2.0 compiled file. Its global normalization and outline suppression, grid/header/hero classes, and legacy browser rules would require large overrides for the board, responsive forms and focus behavior. The demo banner and marketing layout are not references for app chrome.

## Colors

Gray text on a near-white field, charcoal for headings and letters, and white for inputs, entered tiles and score ledgers. Use the accent only for submit, current navigation and native selection marks; blue focus, previews and exact success are separate from red validation. Use the control edge for actionable boundaries and the lighter row rule for grouping. Board letter premiums are blue and word premiums rose, each printed as DL, TL, DW or TW; the quieter ordinary cell is neutral. Never rely on a hue to identify a square, blank, or interaction state.

## Typography

Use one local stack for UI and board: Helvetica Neue, Helvetica, Arial, Liberation Sans, sans-serif. Regular headings and labels carry hierarchy through size and spacing; medium word faces and semibold tile letters remain easy to pick out. Use 14px for score and helper roles, 12px for provenance and board coordinates, and 10px only for the value printed inside a board tile. Right-align tabular scores and use tabular figures for ranks, coordinates and tile values. No downloaded fonts, separate display face, or tracking treatment.

## Layout

- Use the 4/8/12/16/24/32px rhythm and shared container edges. Lookup routes align masthead and content to a 61rem measure; Board Solver takes up to 70rem.
- At **54rem (864px)** split the board and analysis; below it, show the rack and results below the full-width board and expose a jump to the rack. Only the grid region can pan horizontally. Keep row coordinates sticky and square targets readable.
- Below **36rem (576px)** shrink the heading one step, place navigation beneath the product name, and stack dictionary fields with the submit across the reading column. Rack and solver forms can retain inline actions when there is room.

## Elevation & Depth

Flat at rest; rules and fill changes distinguish state. No ornamental shadows. A 100ms control-color change is disabled when reduced motion is requested. Nothing animates position, scale, or layout.

## Shapes

Use 3px corners and 1px borders on standard controls. Square slots stay stable as letters enter or clear; a 2px dash marks a blank. Blue 2px keyboard rings sit outside controls; board focus is inset so the panning region cannot clip it.

## Components

- **Navigation:** native links in DOM order, with underline and `aria-current` for the current tool, and a visible-on-focus skip link.
- **Forms:** one red submit per page, persistent labels and adjacent guidance/errors, native radio/checkbox/select and disclosure, visible hover/active/disabled and keyboard states. Controls have 47px main or 44px compact minimum height at default font size.
- **Results:** white ledgers with fine horizontal separators, distinct result groups and right-aligned scores. Live feedback differentiates idle, loading, no matches, exact verdicts and failure. Pager controls keep labeled native navigation. Underlines show added letters and dashed marks identify blanks.
- **Board:** prioritize the grid, with editing controls above it and solve beside the rack. Show entered tiles with a solid face and value, previews with a blue border and plus, and blanks with dashed edges and zero values. Focus and selection are distinct; result buttons expose pressed state. Show word, coordinate/direction and score together, with tile placement and scoring breakdown below. A preview never changes the entered position. Keep the view/back/clear paths.

## Do's and Don'ts

- Do use measured Vital proportions as a reference, not a reason to copy its weak control borders, focus resets, or narrow demo overflow.
- Do test native keyboard order and visible focus, actual rendered fonts, reduced motion, touch and root overflow at desktop, tablet and phone widths.
- Don't reintroduce ivory, cream, beige, forest, gold, serif headings, wood effects, ornamental typography, gradients, marketing-scale banners, or idle panels that take space from results.
- Don't let row labels detach from their input or score, or use color alone to signal status.
