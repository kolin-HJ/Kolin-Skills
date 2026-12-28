# Operational screens

## Keep the person's place
- Filters, search, sort, tab, page, column layout and selected row survive save, drawer close, reload and Back.
- Shareable view state goes in the URL when the repo supports it. Returning from detail restores scroll.
- After an inline edit, the row stays where it is and shows its settled state.

## Tables and grids
- Know the job: find, compare, edit one row, or act on many. Put the columns for that job first and next to each other.
- Use a table when people compare values across rows. Cards are for phones, or where the image is how the team identifies the item.
- First column is the human-readable identifier. Freeze header and identifier column when the table scrolls.
- Text left, numbers right with tabular figures, dates and codes left. Headers match their column.
- Light row rules, row hover, no vertical rules unless the repo says otherwise. One default density per app.
- Totals sit in a footer or pinned summary, aligned with the columns they summarize, when people need them.
- Truncated cells show the full value on hover and on focus or tap.
- Column show, hide and reorder is discoverable, works without drag, shows when columns are hidden, and offers reset.
- One or two row actions inline; more in a row menu. Hover-only actions also appear on focus and on touch.
- Selection reveals the bulk action bar with the count. At zero selection the table stays quiet.

## Filters, search, saved views
- Filters are visible, fast and clearly active. Applied filters appear as removable chips, with one clear or reset.
- Search trims spaces, ignores case, and accepts pasted lists of SKUs or POs where people work that way.
- Saved views restore filters, sort, columns and density, and show which view is active and if it changed.
- Filtered-empty says no rows match and offers "Clear filters".

## Dashboards and reporting
- Every headline number has context: unit, comparison or target, and as-of time. Mark stale data.
- Highlight only what needs attention. A trend beside a number can be a small sparkline with no frame or ticks.
- Drill from overview to detail without rearranging the overview.
- Check figures against the source.

## Forms
- Every field has a visible label in the team's words. Never use placeholder text as the label.
- Group related fields under headings in one column. Known value sets use a select or combobox. Sensible defaults.
- Validate on blur or submit, not on every keystroke. Error sits at the field and says how to fix it. On submit, focus the first error.
- Never block paste or typing; accept messy input and normalize it.
- Submit stays enabled until the request starts; then show pending in the button and block a second submit. A disabled submit explains what is missing.
- Enter submits; Esc cancels. Keep entered values after an error. Show unsaved changes and warn before discarding them.

## Detail, dialogs, drawers, popovers
- Detail opens beside the list (drawer or split pane) when the person moves from row to row.
- One field: inline or popover. One-step confirm: inline. Multi-step form: dialog. Never a modal from a modal.
- Record header puts the name, key facts and primary action together where the eye lands first.
- Focus moves in on open, stays inside, returns to the trigger on close. Esc closes. Scroll stays inside the overlay.
- On phones, dialogs become full-width sheets and keep a reachable close and primary action.

## Keyboard
- Every action has a visible control. Shortcuts speed up repeat work and are shown next to the action when the app has them.
