import { transition, type Event, type State } from "./state.ts";

export type Effect =
  | { kind: "none" }
  | { kind: "start"; id: string }
  | { kind: "announce"; result: string }
  | { kind: "report"; reason: string };

export function effect(state: State, event: Event): Effect {
  const next = transition(state, event);
  if (next === state || next.kind === "idle") return { kind: "none" };
  if (next.kind === "pending") return { kind: "start", id: next.id };
  if (next.kind === "done") return { kind: "announce", result: next.result };
  return { kind: "report", reason: next.reason };
}
