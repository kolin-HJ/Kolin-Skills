import assert from "node:assert/strict";
import test from "node:test";
import { InvariantError, assertNever, invariant } from "./invariant.ts";
import { effect } from "./effects.ts";
import { transition, type State, type Event } from "./state.ts";

const idle: State = { kind: "idle" };

test("idle plus submit becomes pending", () => {
  assert.deepEqual(transition(idle, { type: "submit", id: "a" }), { kind: "pending", id: "a" });
});

test("pending plus succeed becomes done", () => {
  assert.deepEqual(transition({ kind: "pending", id: "a" }, { type: "succeed", id: "a", result: "ok" }), {
    kind: "done",
    id: "a",
    result: "ok",
  });
});

test("pending plus fail becomes failed", () => {
  assert.deepEqual(transition({ kind: "pending", id: "a" }, { type: "fail", id: "a", reason: "no" }), {
    kind: "failed",
    id: "a",
    reason: "no",
  });
});

test("done plus reset becomes idle", () => {
  assert.deepEqual(transition({ kind: "done", id: "a", result: "ok" }, { type: "reset" }), idle);
});

test("failed plus reset becomes idle", () => {
  assert.deepEqual(transition({ kind: "failed", id: "a", reason: "no" }, { type: "reset" }), idle);
});

test("invariant throws structured InvariantError when violated", () => {
  assert.throws(
    () => invariant(false, "NEGATIVE_BALANCE", "balance cannot go below zero", { balance: -1 }),
    (error: unknown) =>
      error instanceof InvariantError &&
      error.code === "NEGATIVE_BALANCE" &&
      error.context.balance === -1,
  );
});

test("assertNever throws structured InvariantError on unexpected runtime variant", () => {
  assert.throws(
    () => assertNever("ghost" as never),
    (error: unknown) => error instanceof InvariantError && error.code === "UNREACHABLE_STATE",
  );
});

test("a delayed completion cannot finish a different submission", () => {
  const pending = transition(idle, { type: "submit", id: "new" });
  assert.equal(transition(pending, { type: "succeed", id: "old", result: "late" }), pending);
});

test("all reachable states respect ownership and emit effects only for accepted events", () => {
  const events: Event[] = [{ type: "reset" }];
  for (const id of ["a", "b"]) {
    events.push({ type: "submit", id }, { type: "succeed", id, result: "ok" }, { type: "fail", id, reason: "no" });
  }
  const states = new Map<string, State>([[JSON.stringify(idle), idle]]);
  for (const state of states.values()) {
    for (const event of events) {
      const next = transition(state, event);
      const output = effect(state, event);
      if (event.type === "reset" && (state.kind === "done" || state.kind === "failed")) {
        assert.deepEqual(next, idle);
        assert.equal(output.kind, "none");
      } else if (event.type === "submit" && state.kind === "idle") {
        assert.deepEqual(next, { kind: "pending", id: event.id });
        assert.deepEqual(output, { kind: "start", id: event.id });
      } else if (state.kind === "pending" && (event.type === "fail" || event.type === "succeed") && state.id === event.id) {
        assert.equal(next.kind, event.type === "fail" ? "failed" : "done");
        assert.equal(output.kind, event.type === "fail" ? "report" : "announce");
      } else {
        assert.equal(next, state);
        assert.equal(output.kind, "none");
      }
      states.set(JSON.stringify(next), next);
    }
  }
  assert.equal(states.size, 7);
});
