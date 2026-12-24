import assert from "node:assert/strict";
import test from "node:test";
import { draftNote, focusTasks, newTask, samples } from "../lib/organiser.ts";

const reference = "2026-12-31";

test("meeting actions keep their evidence and cross the year boundary from the note date", () => {
  const { note, tasks } = draftNote(samples[0].text, reference, "design");
  assert.equal(tasks.length, 3);
  assert.equal(tasks[0].owner, "Amina");
  assert.equal(tasks[0].date, "2027-01-01");
  assert.equal(tasks[1].date, reference);
  assert.equal(tasks[2].date, "");
  for (const task of tasks) {
    assert.equal(task.noteId, note.id);
    assert.equal(task.projectId, "design");
    assert.ok(note.text.includes(task.excerpt));
  }
});

test("the transcript keeps discussion separate from commitments", () => {
  const { tasks } = draftNote(samples[1].text, reference);
  assert.deepEqual(tasks.map(t => [t.title, t.date]), [
    ["Check the analytics", "2027-01-01"],
    ["Send the launch recap to Leo", ""],
  ]);
  assert.ok(tasks.every(t => !t.owner));
});

test("missing dates and owners stay unknown, including an ambiguous week", () => {
  const { tasks } = draftNote(samples[2].text, reference);
  assert.equal(tasks.length, 2);
  assert.ok(tasks.every(t => !t.date && !t.owner));
  assert.match(tasks[1].title, /next week/);
  assert.equal(draftNote("We might revisit this later.", reference).tasks.length, 0);
  assert.equal(draftNote("Send report by 2026-02-30", reference).tasks[0].date, "");
});

test("Today keeps pinned undated work, overdue work and today's completions without duplicates", () => {
  const pinned = { ...newTask(), pinned: true };
  const late = { ...newTask("", "2026-12-30"), pinned: true };
  const completed = { ...newTask(), completed: reference };
  const tasks = [newTask(), pinned, completed, { ...late, completed: "2026-12-30" }, newTask("", "2027-01-01"), late];
  assert.deepEqual(focusTasks(tasks, reference), [late, pinned, completed]);
});
