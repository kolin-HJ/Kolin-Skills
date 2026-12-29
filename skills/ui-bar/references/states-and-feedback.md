# States and feedback

| State | Rule |
|---|---|
| Any action | Feedback on the control within 100 ms: pressed, pending or selected. Stay under 400 ms, or show progress in place |
| Loading, under ~300 ms | Show nothing new; avoid flicker. Delay a loader ~150–300 ms and keep it ~300–500 ms if shown |
| Loading, longer | Skeleton that matches the final layout, or inline pending on the control used. Keep previous data visible when refreshing |
| Long task, over ~10 s | Show progress and, when known, how far along |
| Empty, new | Say what belongs here and offer the action that adds it |
| Empty, filtered | Say nothing matches these filters and offer to clear them |
| Error | What happened, why if known, and the fix or Retry. Keep the user's input. Put it where the failure happened |
| Stale or partial | Show the as-of time and mark stale data; never show old numbers as current |
| Saving | Pending on the control or cell, then saved shown quietly in place, or failed in place with the reason and retry |
| Unsaved | Dirty marker or save bar. Warn before leaving with unsaved changes |
| Optimistic | Only when success is likely and failure is easy to undo. On failure roll back and explain |
| External write | Push, sync or publish to another system shows pending until confirmed, then the confirmed result |
| Bulk result | Report counts: all succeeded, or how many failed, with failed rows named and a retry |
| Destructive | Reversible: act and offer Undo. Serious or irreversible: confirm, naming the object, count and consequence, with buttons that name the outcome |
| Success | Quiet, non-blocking, next to the change. Say what happened and, when useful, what comes next. No dialog, no confetti |
| Finished workflow | Ends with explicit confirmation and the next action |

## Undo and confirm
- Prefer undo for reversible actions. Do not confirm routine actions; repeated confirms get clicked through.
- Confirmations never ask only "Are you sure?". Name what changes. No default confirm button on dangerous actions.
- Before a bulk change, show how many rows and what will change.
- The most dangerous actions ask for a deliberate extra step, such as typing the name.

## Feedback placement
- Feedback appears next to its trigger. Temporary feedback after an action can be a short toast only if the repo uses toasts. A problem that stays on the page is an inline banner above the content it relates to.

## Layout shift
- Reserve space for async content, images, badges and validation messages. Do not change font weight on hover or selection. Keep button width steady while pending.

## Motion and completion
- Frequent and keyboard-started actions do not animate. Repeated flourishes get shorter, then disappear.
- Motion shows origin or change, is interruptible, and respects reduced motion.
- Unfinished work stays visible with counts: open steps, pending approvals, failed syncs.
