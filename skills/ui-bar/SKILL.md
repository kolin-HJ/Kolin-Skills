---
name: ui-bar
description: Kolin's UI and UX quality bar. Use whenever building, editing or reviewing React, Next.js or Shopify UI components, pages, layouts, tables, forms, modals, drawers or responsive styles.
---

# UI bar

Applies to every repo with a UI. Goal: the screen is obvious at a glance, calm, fast, and satisfying to use all day, by keyboard, mouse and touch.

## Precedence

Kolin's request, then the repo's AGENTS.md, DESIGN.md and installed hj-ui skill (components, tokens, spacing, motion, formats, page layout), then this skill. Where they differ, the repo wins on look and parts; this skill wins on proof.

## Load by task

Open only what the task needs. Paths are relative to this skill.

- New screen, redesign, layout, or visual hierarchy: [flows and hierarchy](references/flows-and-hierarchy.md).
- Table, grid, filters, saved views, form, dialog, drawer or bulk action: [operational screens](references/operational-screens.md).
- Loading, empty, error, saving, optimistic, undo or destructive flow: [states and feedback](references/states-and-feedback.md).
- Reviewing a UI diff or PR: [review](references/review.md).

## Core rules

- Before building, write one line: who uses this screen and the decision or action they came for. Put that answer and its action first.
- The work is the brightest region. Navigation, toolbars, borders and icons recede. Separate with space before borders.
- One primary action per view. Secondary actions are quieter or in a menu.
- Hierarchy comes from weight, contrast and space. If it only works through color, fix it. Color means status, action, focus or selection, never decoration, and never carries meaning alone.
- Use the words the team uses for the work, never field, column or table names.
- Keep the person's place. Filters, search, sort, tab, page, selection and scroll survive save, drawer close, reload and Back. Shareable view state lives in the URL when the repo supports it.
- After finishing an item in a queue, show the next item or the updated row. Do not send people back to the top.
- Every action ends in a visible settled state next to where it happened: saved, or failed with the reason and a retry. Never silent success on an important action, never silent failure.
- Prefer undo for reversible actions. Confirm only serious or irreversible ones, naming the object, the count and what will happen.
- Every async surface handles loading, empty-because-new, empty-because-filtered, error and stale data. Nothing jumps.
- Keyboard reaches every action; focus is visible and never hidden behind sticky bars; focus returns to the trigger when a dialog or drawer closes. Shortcuts speed up repeat work and are never required.
- Frequent and keyboard-started interactions do not animate. Motion explains where something came from or that something changed, or it goes.

## Proof

- Drive the changed task at 390 px and 1440 px. Check the result after reload, keyboard focus, zero horizontal scroll and tap targets (44 px on touch; desktop follows the repo's control height, 36 px in hj-ui; WCAG 2.2 AA floor 24 px). Inspect both screenshots. Label them `390 px:` and `1440 px:` in PR Visual proof. For timing bugs, replay a short recording when supported. Report any device or action left untested.
- Also drive the states the change can reach: loading, empty, filtered-empty, error, and a failed save. Check light and dark when the repo has both.
- Do the task twice in a row, as a daily user would. Confirm filters, scroll and selection are still where the person left them.
- Tab through the changed flow once. Report any control that cannot be reached, used or left by keyboard.
- A screen's primary action (checkout, add to bag, save, submit) stays visible and reachable on a short phone, with the keyboard open, with browser toolbars shown and inside safe areas, and every modal or slide-out panel keeps a reachable close button. A change to a sticky bar or checkout needs a real iPhone Safari check.
- A data table never shrinks onto a phone: below 768 px it renders designed cards from the same row type and column definitions. Charts get a simple form on phones.
- Colors come from design tokens only, never raw hex or rgb values in components. Theme every third-party library to the tokens behind one wrapper.
- Where the repo ships a UI audit (for example `hj-ui audit <url> --width 390 --width 1440`), run it on the changed screen and report the result.
- Library picks: use the repo's shared UI library (hj-ui or the repo docs) and its wrappers. Do not add a second component, icon, toast or grid library.
- Craft bar: Linear (calm, dense lists where chrome recedes), Stripe (plain error reason, totals, drawer beside the page), Superhuman (next action obvious, instant feedback), Raycast (fast, simple, shortcuts shown), Shopify admin (index tables and saved views), Mercury (calm finance screens).
