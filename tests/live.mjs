// Deliberately opt in. This sends the public examples to the running model service.
import assert from "node:assert/strict";
import { samples } from "../lib/samples.ts";

const date = "2026-12-31", next = "2027-01-01", monday = "2027-01-04";
// Owner, day, time and a word from the title. `open` may also become a task without an owner or a
// day, because nobody has taken it yet. `never` was finished, turned down or only an idea.
const expected = {
  "Design review": {
    tasks: [["Amina", next, "14:30", /screen/i], ["Ravi", next, "", /error|reader/i], ["", date, "", /prototype/i],
      ["Zoë", monday, "", /user|invite/i], ["", "", "", /schedule/i]],
    open: /text/i, never: /dark|progress|address form/i,
  },
  "Voice-note transcript": {
    tasks: [["", next, "", /analytics/i], ["", next, "10:59", /printer|banner/i], ["", next, "", /budget/i],
      ["", "", "", /recap/i], ["", "", "", /table|lunch/i]],
    open: /translat|portuguese|language/i, never: /podcast|webinar|video/i,
  },
  "Project catch-up": {
    tasks: [["", "", "", /accessibility/i], ["", "", "", /spam|contact form/i], ["", "", "", /planning/i],
      ["Femi", next, "", /photo/i], ["Helena", next, "12:00", /privacy/i]],
    open: /chat/i, never: /blog|colour|german|photographer/i,
  },
  "Launch handover": {
    tasks: [["Thabo", next, "", /login/i], ["Sarah", next, "", /deck/i], ["", "", "", /venue/i],
      ["Mandla", "", "", /login|phone/i], ["Joost", date, "16:59", /quote/i]],
    open: /guest|door/i, never: /stream|press release/i,
  },
  "Team transcript": {
    tasks: [["Evan de Vries", "", "", /poster/i], ["Nandi Khumalo", next, "", /budget|totals/i], ["", "", "", /room/i],
      ["Lwazi Mokoena", next, "", /pack/i], ["Tumi Radebe", next, "15:00", /snack/i], ["", "", "", /author|record/i],
      ["Lwazi Mokoena", "", "", /question/i], ["Nandi Khumalo", date, "", /logo/i]],
    open: /rain|roof/i, never: /welcome email|colour|hear me|chair|stream|newspaper|small group/i,
  },
};

for (const sample of samples) {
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
  console.log(sample.title, Date.now() - started, "ms", draft.tasks.map(t => [t.title, t.owner, t.date, t.time || ""]));

  const { tasks, open, never } = expected[sample.title];
  const fits = (t, [owner, day, time, word]) => t.owner === owner && t.date === day && (t.time || "") === time && word.test(t.title);
  for (const wanted of tasks) assert.ok(draft.tasks.some(t => fits(t, wanted)), sample.title + " misses " + wanted.join(" | "));
  for (const t of draft.tasks) {
    assert.ok(tasks.some(wanted => fits(t, wanted)) || (!t.owner && !t.date && open.test(t.title)), "Unexpected task: " + t.title);
    assert.doesNotMatch(t.title, never);
    assert.ok(t.excerpt && sample.text.includes(t.excerpt));
  }
  const quotes = [...draft.highlights, ...(draft.insights ?? []).map(item => item.excerpt)];
  assert.ok(quotes.every(quote => sample.text.includes(quote)));
  if (sample.title === "Launch handover") assert.ok(quotes.some(quote => /hold|login/i.test(quote)));
  if (sample.title === "Project catch-up") assert.ok(draft.tasks.find(t => /planning/i.test(t.title)).check);
  if (sample.title === "Team transcript") {
    assert.ok(events.some(e => e.type === "reconciling"));
    assert.equal(draft.project, "Cedar");
    assert.ok(draft.tasks.some(t => t.timestamp === "02:28" && /poster/i.test(t.title)));
  }
}
