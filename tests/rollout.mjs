// Explicit opt-in. Only the supplied rollout example goes through the configured AI service.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const text = (await readFile(new URL("./rollout.txt", import.meta.url), "utf8")).trim();
const origin = process.env.MIRA_TEST_ORIGIN || "http://127.0.0.1:3000";
const response = await fetch(new URL("/api/organise", origin), {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ text, date: "2026-12-25", time: "16:30", reference: "auto" }),
});
assert.ok(response.ok);
const events = (await response.text()).trim().split("\n").map(line => JSON.parse(line));
const { draft, code } = events.at(-1);
assert.ok(draft, code);
assert.ok(events.some(e => e.type === "reconciling"));
assert.notEqual(draft.mode, "extractive");
assert.equal(draft.referenceDate, "2027-01-04");
assert.equal(draft.referenceTime, "");
assert.equal(draft.project, "Q1 Client Portal Rollout");
console.table(draft.tasks.map(({title,owner,date,timestamp}) => ({title,owner,date,timestamp})));
assert.equal(draft.tasks.length, 5);
for (const [what, owner, date] of [
  [/safari|oauth/i, "Keagan", "2027-01-06"],
  [/popia|onboarding|pdf/i, "", ""],
  [/webhook/i, "Lerato", "2027-01-05"],
  [/email|arrival|travel/i, "Keagan", "2027-01-07"],
  [/rate.limit|1,?000/i, "Sipho", "2027-01-29"],
]) {
  const task = draft.tasks.find(t => what.test(t.title));
  assert.ok(task, String(what));
  assert.deepEqual([task.owner, task.date], [owner, date]);
  assert.ok(!task.time && !task.ask?.length);
  assert.ok(task.timestamp && task.excerpt && text.includes(task.excerpt));
}
assert.ok(!draft.tasks.some(t => /book.*room|migration|teal|colour/i.test(t.title)));
assert.ok(draft.insights.every(i => text.includes(i.excerpt)));
assert.ok(draft.insights.some(i => /15 February 2027/i.test(i.excerpt)));
console.log("Verified the rollout date, five actions, assignments, timing, evidence and launch decision.");
