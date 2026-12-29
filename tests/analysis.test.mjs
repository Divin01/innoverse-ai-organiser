import assert from "node:assert/strict";
import test from "node:test";
import { analyse } from "../lib/analysis.ts";
import { advance, begin } from "../lib/progress.ts";

const text = "Ana: Can somebody call the bank?\nBo: I'll do it tomorrow.";
const request = { kind: "organise", text, date: "2027-01-08", time: "09:00", reference: "auto", projectId: "", fromHome: true };
const thought = { type: "thinking", question: "Did Bo take it on?", answer: "Yes, at the end." };
const task = { title: "Call the bank", owner: "Bo", date: "2027-01-09", excerpt: "I'll do it tomorrow.", check: "" };
const draft = { title: "Bank", summary: "Bo calls the bank.", tasks: [task], referenceDate: "2027-01-08", referenceTime: "09:00", highlights: [], state: { opaque: true } };

/** Answer one request with the given events. Returns the outcome, the progress and what was sent. */
async function run(request, events, reply) {
  const seen = [];
  let sent;
  const before = globalThis.fetch;
  globalThis.fetch = async (path, { body }) => {
    sent = { path, ...JSON.parse(body) };
    return new Response(events.map(event => JSON.stringify(event) + "\n").join(""));
  };
  try {
    const outcome = await analyse(request, new AbortController().signal, event => seen.push(event), reply);
    return { outcome, seen, sent };
  } finally {
    globalThis.fetch = before;
  }
}

test("an open day is asked before anything else is shown", async () => {
  const question = { type: "clarify", dates: ["2027-01-08", "2027-01-07"], excerpt: "", reason: "The note doesn’t say which day it was.", decides: "Bo's call" };
  const { outcome, seen, sent } = await run(request, [{ type: "reading" }, question]);
  assert.deepEqual(outcome, question);
  assert.deepEqual(seen, [{ type: "reading" }]);
  assert.deepEqual([sent.path, sent.reference], ["/api/organise", "auto"]);
  assert.equal(begin(request).current, 0);
});

test("the chosen day starts the complete analysis with the first step done", async () => {
  const confirmed = { ...request, date: "2027-01-07", time: "", reference: "confirmed" };
  assert.equal(begin(confirmed).current, 1);
  const { outcome, sent } = await run(confirmed, [{ type: "reading" }, { type: "result", draft: { ...draft, referenceDate: "2027-01-07" } }]);
  assert.deepEqual([sent.date, sent.reference, sent.time], ["2027-01-07", "confirmed", undefined]);
  assert.deepEqual([outcome.kind, outcome.note.date, outcome.tasks[0].owner], ["review", "2027-01-07", "Bo"]);
});

test("the review explains how the day was found", async () => {
  const why = "“Tuesday, 5 January” dates it to Tuesday 5 January 2027.";
  const { outcome } = await run(request, [{ type: "result", draft: { ...draft, meeting: { why } } }]);
  assert.deepEqual([outcome.kind, outcome.day], ["review", why]);
});

test("a detail that stayed open is asked together with its task", async () => {
  const ask = [{ field: "owner", question: "Who calls the bank?", why: "Nobody agreed.", options: ["Ana", "Bo"] }];
  const { outcome } = await run(request, [{ type: "result", draft: { ...draft, tasks: [{ ...task, ask }] } }]);
  assert.equal(outcome.type, "details");
  assert.deepEqual(outcome.fields, [{ ...ask[0], task: 0, taskId: outcome.review.tasks[0].id }]);
});

test("a step is only done once its result has arrived", () => {
  const events = [
    [{ type: "reading" }, 0],
    [{ type: "thinking", question: "Which day did this happen?", answer: "A Tuesday." }, 0],
    [{ type: "reference", date: "2027-01-05", time: "" }, 1],
    [{ type: "reading", found: 1 }, 1],
    [{ type: "reading", found: 9 }, 1],
    [thought, 2],
    [{ type: "actions", summary: "Bo calls the bank.", count: 6 }, 2],
    [{ type: "checking" }, 3],
    [{ type: "reconciling" }, 3],
    [thought, 3],
    [{ type: "resolving" }, 3],
  ];
  let steps = begin(request);
  for (const [event, current] of events) {
    steps = advance(steps, event);
    assert.equal(steps.current, current, event.type);
  }
  // The results of earlier steps stay visible.
  assert.deepEqual([steps.found, steps.summary, steps.count], [9, "Bo calls the bank.", 6]);
});

test("a new attempt reads the note again and keeps the day", () => {
  const late = { current: 2, found: 9, summary: "Bo calls the bank.", count: 3, doing: "" };
  const again = advance(late, { type: "retry" });
  assert.deepEqual([again.current, again.found, again.summary, again.count], [1, 0, "", 0]);
  assert.match(again.doing, /incomplete/);
  // The next step no longer mentions it.
  const next = advance(advance(again, { type: "reading", found: 4 }), thought);
  assert.deepEqual([next.current, next.doing], [2, ""]);
});

test("answers and a corrected day continue at the last step", async () => {
  const reply = { state: { opaque: true }, round: 1, date: "2027-01-08", time: "09:00", answers: [{ task: 0, field: "owner", question: "Who?", answer: "Bo" }] };
  const answered = begin(request, reply);
  assert.deepEqual([answered.current, answered.doing], [3, "Rethinking the draft with your answers"]);
  assert.match(begin(request, { ...reply, answers: [] }).doing, /new day/);
  const { sent, outcome } = await run(request, [{ type: "applying" }, { type: "result", draft }], reply);
  assert.equal(sent.path, "/api/organise/resume");
  assert.deepEqual(sent.note, { text, date: "2027-01-08", time: "09:00", reference: "confirmed" });
  assert.equal(outcome.round, 2);
});
