import assert from "node:assert/strict";
import test from "node:test";
import { applyChanges, prepareView, proposeChanges, responseSchema, sourcesFor } from "../lib/assistant.ts";
import { exampleData, newTask, projectSuggestion, saveReview, visibleTasks } from "../lib/organiser.ts";

const today = "2026-12-25";
const now = today + " 15:12";

test("the selected view determines totals and sources, without raw notes or unrelated projects", () => {
  const data = exampleData(today);
  const design = data.tasks.filter(t => t.projectId === "design");
  const tasks = visibleTasks(design, "Open", "Due date", today);
  const { counts, records, sources } = prepareView(data, tasks, data.notes.slice(0, 1), now, "Status?", []);
  assert.deepEqual(counts, { tasks: 2, notes: 1, open: 2, done: 0, overdue: 1, pinned: 1, unassigned: 0, undated: 0 });
  assert.equal(records[0].sourceNote, "Design team sync");
  assert.ok(records.every(row => row.project === "Design" && !("id" in row)));
  assert.ok(!JSON.stringify(records).includes(data.notes[0].text));
  assert.equal(sources[2].item, data.notes[0]);
  const done = visibleTasks(data.tasks, "Done", "Default order", today);
  assert.equal(done.length, 1);
  const completed = prepareView(data, done, [], now, "", []);
  assert.equal(completed.counts.open, 0);
  assert.equal(completed.records[0].sourceNote, "Design team sync");
  assert.equal(completed.counts.notes, 0);
  assert.ok(!JSON.stringify(completed.records).includes(data.notes[0].summary));
});

test("large views count all tasks and retain the best matching records and previous source", () => {
  const data = exampleData(today);
  const tasks = Array.from({ length: 90 }, (_, i) => ({
    ...newTask("", today), title: i === 89 ? "Reconcile payments" : "Task " + i,
    time: i === 10 ? "13:00" : undefined, description: "x".repeat(1100),
  }));
  const view = prepareView(data, tasks, [], now, "Check payments", [tasks[82].id]);
  assert.equal(view.counts.tasks, 90);
  assert.equal(view.counts.overdue, 1);
  assert.equal(view.records.length, 48);
  assert.ok(view.records.every(r => r.detail.length === 1000));
  for (const i of [82,89,10]) assert.ok(view.sources.some(s => s.item === tasks[i]));
});

test("unsupported references and operations cannot become action targets", () => {
  const data = exampleData(today);
  const { sources } = prepareView(data, data.tasks.slice(0, 1), data.notes, now, "", []);
  const reply = { answer: "Preview", operation: "pin", references: [0,0], local: false };
  assert.equal(sourcesFor(reply, sources).length, 1);
  for (const references of [[-1], [1], [75], []]) assert.throws(() => sourcesFor({ ...reply, references }, sources));
  assert.throws(() => responseSchema.parse({ ...reply, operation: "delete" }));
  assert.throws(() => responseSchema.parse({ ...reply, references: [0,1,2,3,4,5] }));
});

test("a preview is reversible, preserves due times and cannot overwrite a subsequent edit", () => {
  const data = exampleData(today);
  const changes = proposeChanges(data.tasks.slice(0, 2), "tomorrow", today, "15:12", "2026-12-26");
  const updated = applyChanges(data, changes);
  assert.equal(updated.tasks[0].date, "2026-12-26");
  assert.equal(updated.tasks[0].time, "15:00");
  assert.equal(updated.tasks[2], data.tasks[2]);
  assert.deepEqual(applyChanges(updated, changes, true), data);
  assert.equal(applyChanges(updated, changes), updated);
  const edited = { ...updated, tasks: updated.tasks.map((t, i) => i ? t : { ...t, title: "Edited" }) };
  assert.equal(applyChanges(edited, changes, true), edited);
  assert.equal(applyChanges(data, proposeChanges(data.tasks, "complete", today, "15:12", "")), data);
  const done = applyChanges(data, proposeChanges([data.tasks[0]], "complete", today, "15:12", ""));
  assert.equal(done.tasks[0].completedTime, "15:12");
  const reopened = applyChanges(done, proposeChanges([done.tasks[0]], "reopen", today, "15:12", ""));
  assert.equal(reopened.tasks[0].completedTime, undefined);
});

test("project headers create one folder on save, including all tasks, and aliases reuse it", () => {
  const data = exampleData(today);
  const hint = projectSuggestion("WhatsApp Group: Project Cedar — Ops\nHi!", undefined, data.projects);
  assert.equal(hint.identified, true);
  const project = { name: hint.name, colour: "mint", id: "cedar" };
  const first = saveReview(data, { ...data.notes[0], id: "one" }, [newTask(), newTask()], project);
  const next = projectSuggestion("Project: CEDAR\r\nSend the plan.", undefined, first.projects);
  assert.equal(next.existing, project);
  const saved = saveReview(first, { ...data.notes[1], id: "two" }, [newTask()], { ...project, name: "Cedar", id: "alias" });
  assert.equal(saved.projects.length, 4);
  assert.deepEqual(saved.tasks.slice(0,3).map(t => [t.noteId, t.projectId]), [["two","cedar"],["one","cedar"],["one","cedar"]]);
  assert.equal(saved.notes[0].projectId, saved.notes[1].projectId);
});

test("conflicting project labels and ordinary discussion never create a project by default", () => {
  for (const text of ["Project: Cedar\nProject: Birch", "Project Cedar and Project Birch", "Project meeting", "Discuss Project Cedar and Project Birch."]) {
    assert.ok(!projectSuggestion(text, "Cedar", [])?.identified);
  }
  assert.equal(projectSuggestion("Development call", undefined, exampleData(today).projects).identified, false);
  assert.equal(projectSuggestion("Quick sync — Q1 Client Portal Rollout (Jan 4, 2027)", "Q1 Client Portal Rollout", []).identified, true);
});
