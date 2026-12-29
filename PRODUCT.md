# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Python standard library and SQLite on the server; plain HTML, CSS, and JavaScript in the browser. No service or dependency installation.

## Users

Scrabble players looking up playable words from a rack or a board position, or checking a spelling.

## Product Purpose

Find words from a rack or a partial board pattern, check spellings and hooks, and score full-board moves. The selected word list determines accepted spellings; the selected list’s configured rules determine which tools and scores are available.

## Capabilities and Constraints

- Letters are case-insensitive, each tile can be used once, and a word can use fewer tiles than the rack holds.
- `?` stands for one blank; at most two blanks are allowed. The app uses a standard seven-tile rack (inferred from the Scrabble brief).
- Read locally provisioned `dictionary.sqlite` and optional `lexicons.sqlite` without writing to them. Keep the server local and make validation, no matches, and dictionary load errors distinguishable.

## Brand Commitments

A board-first workbench with restrained Scrabble tile styling.

## Accessibility & Inclusion

The lookup must work at desktop and mobile widths, support keyboard input, and communicate state without relying on color.
