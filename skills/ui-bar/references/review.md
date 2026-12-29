# UI review

1. Scope. Review the diff and the surfaces it renders in (direct importers). Read removed lines too. Report what the change caused.
2. Look at it. Drive the changed flow at 390 and 1440 px, light and dark, with keyboard only once. Do it twice like a daily user. Check loading, empty, filtered-empty, error and failed save.
3. Check the six pillars in this order:
   - Clarity and calm: work first, chrome recedes, one primary action, color means something.
   - Flow: place kept, next action obvious, detail beside the list, no modal stacks.
   - Confidence: settled state visible, unsaved state visible, undo or specific confirm, team words.
   - Data density: identifier first, alignment, sticky header, active filter chips, totals and context.
   - Speed and feel: feedback within the moment, no layout shift, no animation on frequent actions, quiet completion.
   - Accessibility: keyboard, focus, contrast, targets, no color-only meaning.
4. Severity.
   - Block: cannot complete the task, wrong data shown, lost input, lost place on a core loop, keyboard trap, unreadable contrast, destructive action without confirm or undo, silent failure.
   - Fix: missing state, unclear label, layout shift, inconsistent placement, hidden focus, any never-ship item below.
   - Polish: spacing, alignment, optical tweaks, copy tightening.
5. Output. Group by file, one line each: `path:line - severity - issue → fix`. Then list what was driven and what was not. No praise section.

## Never ship (report as Fix)
- KPI card wall above the work queue; a card per number; cards inside cards.
- Rainbow badges, or status by color alone.
- Modal on modal, or detail that throws the person back to the top of the list.
- Filters, scroll, selection or sort lost after save, close, reload or Back.
- Raw schema names in labels, errors or exports.
- Wall-of-inputs forms; placeholder text used as a label.
- Disabled buttons with no explanation.
- Silent failure, or silent success on an important action.
- Layout jump when data, badges or errors arrive.
- "Are you sure?" on routine actions, or confirms that do not name what changes.
- Cards where people need to compare rows.
- Decorative gradients, glows, icon tiles, entrance or staggered animations in the work area.
- Hover-only actions with no keyboard or touch path.
- Numbers without units, alignment or as-of time; stale data shown as current.
- Bulk actions with no count, or no report of partial failure.
- Shortcuts required for normal work, or shortcuts with no visible control.
- Raw colors, arbitrary values, restyled library parts, or a second UI library.
