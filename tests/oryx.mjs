// Opt in with node tests/oryx.mjs. Sends two synthetic transcripts to the configured AI service.
// Mira has to find the meeting day, follow every change of mind and ask only what the note can't answer.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const origin = process.env.MIRA_TEST_ORIGIN || "http://127.0.0.1:3000";
async function send(path, body) {
  const response = await fetch(new URL(path, origin), {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  assert.ok(response.ok, path + " returned HTTP " + response.status);
  return (await response.text()).trim().split("\n").map(line => JSON.parse(line));
}

async function decidesAlone() {
  const text = (await readFile(new URL("./oryx.txt", import.meta.url), "utf8")).trim();
  const events = await send("/api/organise", { text, date: "2026-12-26", time: "17:00", reference: "auto" });
  const { draft } = events.at(-1);
  assert.ok(draft, JSON.stringify(events.at(-1)));
  assert.notEqual(draft.mode, "extractive");
  assert.ok(events.filter(e => e.type === "thinking").length >= 3, "Mira should question itself first");
  // "We agreed yesterday" points to Tuesday. Monday also fits the calendar.
  assert.ok(["2027-01-04", "2027-01-05"].includes(draft.referenceDate), draft.referenceDate);
  const tomorrow = draft.referenceDate === "2027-01-05" ? "2027-01-06" : "2027-01-05";
  console.table(draft.tasks.map(({ title, owner, date, time }) => ({ title: title.slice(0, 60), owner, date, time })));
  assert.equal(draft.tasks.length, 6);
  for (const [what, owner, date, time] of [
    [/runbook/i, "Devin", "2027-01-08"],
    [/failover/i, "Marcus", "2027-01-15"],
    [/backoff|webhook/i, "Priya", "2027-01-08", "15:59"],
    [/oauth|rotation/i, "Kabelo", tomorrow, "10:29"],
    [/popia/i, "Naledi", "2027-01-07"],
    [/cybershield/i, "", ""],
  ]) {
    const task = draft.tasks.find(t => what.test(t.title));
    assert.ok(task, String(what));
    assert.deepEqual([task.owner, task.date, task.time], [owner, date, time]);
    assert.ok(task.excerpt && text.includes(task.excerpt));
    assert.ok(!task.ask?.length, "The note already answers this: " + task.title);
  }
}

async function asksThenRethinks() {
  const text = "[00:10] Ana: So the pilot demo is on Tuesday, 14 January. Sam, you're presenting it?\n[00:18] Sam: Yes, I'll present the pilot demo then.\n[00:25] Ana: Great. Priya, please get the slides to Sam two days before the demo.\n[00:31] Priya: Will do.";
  const note = { text, date: "2027-01-08", reference: "confirmed" };
  const { draft } = (await send("/api/organise", note)).at(-1);
  // 14 January 2027 is a Thursday, and nothing in the note says which half is wrong.
  const task = draft.tasks.findIndex(t => t.owner === "Sam");
  const question = draft.tasks[task].ask?.[0];
  assert.equal(question?.field, "deadline");
  assert.deepEqual([...question.options].sort(), ["2027-01-12", "2027-01-14"]);
  console.log("Asked:", question.question);
  const answers = [{ task, field: "deadline", question: question.question, answer: "2027-01-14" }];
  const final = (await send("/api/organise/resume", { note, state: draft.state, answers, round: 1 })).at(-1).draft;
  assert.equal(final.tasks.find(t => t.owner === "Sam").date, "2027-01-14");
  assert.equal(final.tasks.find(t => t.owner === "Priya").date, "2027-01-12", "The slides depend on the answer");
  assert.ok(final.tasks.every(t => !t.ask?.length));
}

await Promise.all([decidesAlone(), asksThenRethinks()]);
console.log("Verified the meeting day, six decisions, one necessary question and its knock-on deadline.");
