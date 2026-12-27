// Deliberately opt in. This sends the public samples to the running Gemini service.
import assert from "node:assert/strict";
import { samples } from "../lib/organiser.ts";

const date = "2026-12-31";
const expected = [
  [["Amina", "2027-01-01"], ["", date], ["", ""]],
  [["", "2027-01-01"], ["", ""]],
  [["", ""], ["", ""]],
  [["Thabo", "2027-01-01"], ["Sarah", "2027-01-01"], ["", ""]],
];

for (const [i, sample] of samples.entries()) {
  const started = Date.now();
  const res = await fetch(new URL("/api/organise", process.env.MIRA_TEST_ORIGIN || "http://127.0.0.1:3000"), {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: sample.text, date, time: "08:35" }),
  });
  assert.ok(res.ok, "Server returned " + res.status);
  const events = (await res.text()).trim().split("\n").map(line => JSON.parse(line));
  const { type, draft, code } = events.at(-1);
  assert.equal(type, "result", code);
  assert.ok(draft.summary.trim() && draft.title.trim());
  assert.ok(events.some(e => e.type === "checking"));
  assert.notEqual(draft.mode, "extractive");
  console.log(sample.title, Date.now() - started, "ms", draft.tasks.map(t => [t.title,t.owner,t.date]));
  assert.deepEqual(draft.tasks.filter(t => t.time).map(t => [t.owner, t.time]), i === 0 ? [["Amina", "14:30"]] : []);
  assert.ok(draft.highlights.every(q => sample.text.includes(q)));
  if (i === 3) assert.ok([...draft.highlights, ...(draft.insights ?? []).map(i => i.excerpt)].some(q => /hold|login/i.test(q)));
  if (sample.title === "Team transcript") {
    assert.ok(events.some(e => e.type === "reconciling"));
    assert.equal(draft.project, "Cedar");
    assert.ok(draft.tasks.some(t => t.owner === "Evan de Vries" && t.timestamp === "02:28" && /poster/i.test(t.title) && !t.date));
    assert.ok(draft.tasks.some(t => t.owner === "Nandi Khumalo" && t.date === "2027-01-01" && /budget/i.test(t.title)));
    assert.ok(draft.tasks.some(t => !t.owner && /room/i.test(t.title)));
    assert.ok(!draft.tasks.some(t => /welcome email|colour scheme|hear me/i.test(t.title)));
    assert.ok(draft.insights.every(item => sample.text.includes(item.excerpt)));
  } else {
    assert.deepEqual(draft.tasks.map(t => [t.owner, t.date]), expected[i]);
  }
  for (const t of draft.tasks) assert.ok(t.excerpt && sample.text.includes(t.excerpt));
  if (i === 2) assert.ok(draft.tasks[1].check);
}
