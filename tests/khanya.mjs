// Opt in with node tests/khanya.mjs. Sends one synthetic transcript to the configured AI service.
// Two days fit this meeting equally well and "Tuesday, 14 January" does not exist. Mira has to ask
// about both at once, decide everything else alone and recount when the day is corrected.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const origin = process.env.MIRA_TEST_ORIGIN || "http://127.0.0.1:3000";
const text = (await readFile(new URL("./khanya.txt", import.meta.url), "utf8")).trim();
async function send(path, body) {
  const started = Date.now();
  const response = await fetch(new URL(path, origin), {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  assert.ok(response.ok, path + " returned HTTP " + response.status);
  const { draft, ...last } = (await response.text()).trim().split("\n").map(line => JSON.parse(line)).at(-1);
  assert.ok(draft, JSON.stringify(last));
  assert.ok(!draft.mode && !draft.unchecked);
  console.log(path, Math.round((Date.now() - started) / 1000) + "s");
  return draft;
}
const find = (draft, what) => draft.tasks.findIndex(t => what.test(t.title));
const [tuesday, wednesday, thursday] = ["2027-01-05", "2027-01-06", "2027-01-07"];

function check(draft, day, guide) {
  assert.equal(draft.referenceDate, day);
  assert.equal(draft.tasks.length, 6);
  for (const [what, owner, date, time] of [
    [/3DS|certificate/i, "Lerato", day === tuesday ? wednesday : thursday, "10:59"],
    [/cybervault|swagger/i, "", ""],
    [/popia/i, "Annelise", thursday],
    [/failover/i, "Tshepo", "2027-01-18"],
    [/dead.letter/i, "Bongani", "2027-01-11", "09:29"],
    ...(guide ? [[/guide/i, "Lerato", guide]] : []),
  ]) {
    const task = draft.tasks[find(draft, what)];
    assert.ok(task, String(what));
    assert.deepEqual([task.owner, task.date, task.time], [owner, date, time], task.title);
    assert.ok(task.excerpt && text.includes(task.excerpt) && !task.ask);
  }
}

const first = await send("/api/organise", { text, date: "2026-12-27", time: "17:00", reference: "auto" });
check(first, first.referenceDate);
assert.deepEqual([...first.meeting.options].sort(), [tuesday, wednesday]);
console.log("Asked for the day:", first.meeting.why, "| Depends on it:", first.meeting.decides);
const guide = find(first, /guide/i);
assert.deepEqual([...first.tasks[guide].ask[0].options].sort(), ["2027-01-12", "2027-01-14"]);
assert.ok(first.insights.length && !first.highlights.length, "Key points are listed once");

const answers = [{ task: guide, field: "deadline", question: first.tasks[guide].ask[0].question, answer: "2027-01-12" }];
await Promise.all([tuesday, wednesday].map(async day => {
  const final = await send("/api/organise/resume", { note: { text, date: day, reference: "confirmed" }, state: first.state, answers, round: 1 });
  check(final, day, "2027-01-12");
  assert.ok(!final.meeting?.options && final.tasks.every(t => !t.ask));
}));
console.log("Verified two necessary questions, five decisions and both answers to the meeting day.");
