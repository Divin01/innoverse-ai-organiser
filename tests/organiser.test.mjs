import assert from "node:assert/strict";
import test from "node:test";
import { addExamples, clearWorkspace, draftNote, exampleData, focusTasks, initialiseWorkspace, newTask, projectSuggestion, samples, saveReview } from "../lib/organiser.ts";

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

test("only initialise an empty workspace once, including after an explicit clear", () => {
  const guest = { name: "Guest", dark: true, tasks: [], projects: [], notes: [] };
  const data = initialiseWorkspace(guest, reference);
  assert.deepEqual([data.projects.length, data.notes.length, data.tasks.length], [3, 3, 7]);
  assert.equal(initialiseWorkspace(data, "2027-01-01"), data);
  assert.ok(data.tasks.every(task => data.notes.some(n => n.id === task.noteId && n.text.includes(task.excerpt))));
  const cleared = clearWorkspace(data);
  assert.equal(initialiseWorkspace(cleared, "2027-01-02"), cleared);
  assert.equal(cleared.tasks.length, 0);
  assert.equal(cleared.name, "Guest");
  assert.equal(cleared.dark, true);
});

test("import examples by choice into existing work without replacing it", () => {
  const work = { ...clearWorkspace(exampleData(reference)), projects: [{ id:"old", name:"Design", colour:"rose" }], tasks:[newTask("old")] };
  assert.equal(initialiseWorkspace(work,reference),work);
  const imported = addExamples(work,reference);
  assert.equal(imported.projects.length,3);
  assert.equal(imported.tasks[0],work.tasks[0]);
  assert.equal(imported.tasks[1].projectId,"old");
  assert.equal(imported.notes[0].colour,"rose");
  assert.equal(addExamples(imported,reference),imported);
});

test("require a source for a project and commit its related records once", () => {
  const guest = exampleData(reference);
  assert.equal(projectSuggestion("Development call",undefined,guest.projects).existing.id,"dev");
  assert.equal(projectSuggestion("Design and Development",undefined,guest.projects),undefined);
  assert.equal(projectSuggestion("Update the plans","Invented",guest.projects),undefined);
  assert.equal(projectSuggestion("Project: Cedar",undefined,guest.projects).name,"Cedar");
  const draft = draftNote("Book the room tomorrow.",reference);
  const folder = { name: "Cedar", id:"new", colour:"mint" };
  const saved = saveReview(guest,draft.note,draft.tasks,folder);
  assert.equal(saved.notes[0].projectId,folder.id);
  assert.equal(saved.tasks[0].projectId,folder.id);
  assert.equal(saved.tasks[0].noteId,draft.note.id);
  assert.equal(saveReview(saved,draft.note,draft.tasks,folder),saved);
  const again = draftNote("Email the team.",reference);
  const linked = saveReview(saved,again.note,again.tasks,{...folder,id:"extra",name:"cedar"});
  assert.equal(linked.projects.length,4);
  assert.equal(linked.tasks[0].projectId,folder.id);
});
