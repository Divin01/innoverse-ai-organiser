// Deliberately opt in. This sends the public samples to the running Gemini service.
import assert from "node:assert/strict";
import { samples } from "../lib/organiser.ts";

const date = "2026-12-31";
const expected = [
  [["Amina", "2027-01-01"], ["", date], ["", ""]],
  [["", "2027-01-01"], ["", ""]],
  [["", ""], ["", ""]],
];

for (const [i, sample] of samples.entries()) {
  const res = await fetch("http://127.0.0.1:3000/api/organise", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: sample.text, date }),
  });
  assert.ok(res.ok, "Server returned " + res.status);
  const events = (await res.text()).trim().split("\n").map(line => JSON.parse(line));
  const { type, draft, code } = events.at(-1);
  assert.equal(type, "result", code);
  assert.ok(draft.summary.trim() && draft.title.trim());
  console.log(sample.title, draft);
  assert.deepEqual(draft.tasks.map(t => [t.owner, t.date]), expected[i]);
  for (const t of draft.tasks) assert.ok(t.excerpt && sample.text.includes(t.excerpt));
  if (i === 2) assert.ok(draft.tasks[1].check);
}
