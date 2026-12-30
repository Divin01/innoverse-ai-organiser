import assert from "node:assert/strict";
import test from "node:test";
import { applyPlan, askMira, describe, isDestructive, isEmpty, makePlan, snapshot, stamp } from "../lib/assistant.ts";
import { exampleData, newTask, onScreen, plainView, projectSuggestion, saveReview } from "../lib/organiser.ts";

const today = "2026-12-25";
const edit = (list, id, fields) => ({ list, id, kind: "edit", fields });
const remove = (list, id) => ({ list, id, kind: "delete", fields: {} });

test("the page and the assistant read the same records", () => {
  const data = exampleData(today);
  const titles = (...place) => onScreen(data, ...place, today).tasks.map(t => t.id);
  assert.deepEqual(titles("Project", "design", { ...plainView, filter: "Open", sort: "Due date" }), ["a", "g"]);
  assert.deepEqual(titles("Calendar", "", { ...plainView, day: "2026-12-27" }), ["g"]);
  assert.deepEqual(titles("Calendar", "", plainView), ["b", "c", "d"]);
  assert.equal(titles("Notes", "", plainView).length, 7);
  assert.deepEqual(onScreen(data, "Notes", "", { ...plainView, noteSort: "Title" }, today).notes.map(n => n.id), ["sync", "sprint", "week"]);
  assert.equal(data.notes[0].id, "sync");
});

test("a plan is applied as a whole, undo restores the workspace and later edits are never overwritten", () => {
  const data = exampleData(today);
  const plan = makePlan(data, [
    { list: "projects", id: "club", kind: "add", fields: { id: "club", name: "Hiking club", colour: "mint" } },
    remove("notes", "sprint"),
    { list: "tasks", id: "new", kind: "add", fields: { id: "new", title: "Choose a trail", owner: "Nia", date: "2026-12-26", time: "09:30", projectId: "club", pinned: false, completed: "" } },
    edit("tasks", "f", { projectId: "club", pinned: true }),
    edit("tasks", "b", { noteId: null, excerpt: null }),
    remove("tasks", "c"),
    { list: "settings", id: "theme", kind: "edit", fields: { theme: "dark" } },
  ]);
  const next = applyPlan(data, plan);
  assert.deepEqual(next.tasks.map(t => t.id), ["new", "a", "b", "d", "e", "f", "g"]);
  assert.equal(next.projects.at(-1).name, "Hiking club");
  assert.equal(next.tasks[2].noteId, undefined);
  assert.ok(next.theme === "dark" && next.notes.length === 2);
  assert.deepEqual(applyPlan(next, plan, true), data);
  assert.equal(applyPlan(next, plan), next);
  const edited = { ...next, tasks: next.tasks.map(t => t.id === "f" ? { ...t, title: "Edited" } : t) };
  assert.equal(applyPlan(edited, plan, true), edited);
  const before = { ...data, tasks: data.tasks.map(t => t.id === "f" ? { ...t } : t) };
  assert.equal(applyPlan(before, plan), before);
});

test("a plan is refused if its project or note is missing or the name is already used", () => {
  const data = exampleData(today);
  const file = makePlan(data, [edit("tasks", "f", { projectId: "dev" })]);
  const gone = { ...data, projects: data.projects.filter(p => p.id !== "dev") };
  assert.equal(applyPlan(gone, file), gone);
  const add = makePlan(data, [{ list: "projects", id: "x", kind: "add", fields: { name: "Garden", colour: "rose" } }]);
  const taken = { ...data, projects: [...data.projects, { id: "y", name: "project garden", colour: "blue" }] };
  assert.equal(applyPlan(taken, add), taken);
  assert.throws(() => makePlan(data, [edit("tasks", "missing", { pinned: true })]));
  assert.throws(() => makePlan(data, [{ list: "tasks", id: "a", kind: "add", fields: { title: "Again" } }]));
});

test("the completion time is set on confirmation", () => {
  const data = exampleData(today);
  const plan = stamp(makePlan(data, [edit("tasks", "a", { completed: today, completedTime: "10:00" }), edit("tasks", "d", { completed: "", completedTime: null })]), "2026-12-26", "08:15");
  const { tasks } = applyPlan(data, plan);
  assert.deepEqual([tasks[0].completed, tasks[0].completedTime], ["2026-12-26", "08:15"]);
  assert.deepEqual([tasks[3].completed, tasks[3].completedTime], ["", undefined]);
});

test("a plan is described in plain words and groups dependent changes", () => {
  const data = exampleData(today);
  const plan = makePlan(data, [
    remove("projects", "dev"), edit("notes", "sprint", { projectId: "" }), edit("tasks", "b", { projectId: "" }), edit("tasks", "e", { projectId: "", owner: "" }),
    remove("notes", "sync"), edit("tasks", "g", { noteId: null, excerpt: null }),
    edit("notes", "week", { projectId: "design" }), edit("tasks", "c", { projectId: "design" }), edit("tasks", "f", { projectId: "design", date: "2027-01-08" }),
  ]);
  const rows = describe(plan, data, today);
  assert.deepEqual(rows.map(r => [r.label, r.title, r.lines]), [
    ["Remove project", "Development", ["Keeps 1 note and 2 tasks without a project"]],
    ["Delete note", "Design team sync", ["1 linked task will be kept"]],
    ["Edit note", "Weekly reset", ["Project: Personal → Design, with 2 tasks"]],
    ["Edit task", "Test the new authentication flow", ["Owner: Divin → Unassigned"]],
    ["Edit task", "Plan a weekend hike", ["Due: No date → Fri, 8 Jan 2027"]],
  ]);
  assert.ok(isDestructive(plan) && !isEmpty(plan));
  const small = makePlan(data, [edit("tasks", "a", { date: "2026-12-26" })]);
  assert.deepEqual(describe(small, data, today)[0].lines, ["Due: Yesterday, 24 Dec · 15:00 → Tomorrow, 26 Dec · 15:00"]);
  assert.ok(!isDestructive(small));
  const clear = makePlan(data, [], { action: "clear_workspace" });
  assert.match(describe(clear, data, today, "Aya")[0].lines[0], /3 notes, 7 tasks and 3 projects.*cannot be undone/);
  assert.ok(isDestructive(clear) && isEmpty(makePlan(data, [])));
});

test("a large workspace is shortened to the size limit", () => {
  const data = exampleData(today);
  assert.equal(snapshot(data).notes[0].text, data.notes[0].text);
  const notes = Array.from({ length: 30 }, (_, i) => ({ ...data.notes[0], id: "n" + i, text: "é".repeat(40000) }));
  const copy = snapshot({ ...data, notes, tasks: [newTask()] });
  assert.ok(new TextEncoder().encode(JSON.stringify(copy)).length <= 500000);
  assert.ok(copy.notes.every(n => n.cut && n.text.length > 5000) && copy.tasks.length === 1);
});

test("replies are validated before they are shown", async t => {
  const reply = { type: "result", answer: "Ready.", items: [], choices: [], changes: [], command: null, show: null, files: [], organise: null, confirm: false, local: false };
  let lines = [];
  t.mock.method(globalThis, "fetch", async () => new Response(lines.map(l => JSON.stringify(l) + "\n").join("")));
  const ask = () => askMira({}, new AbortController().signal, step => steps.push(step));
  const steps = [];
  lines = [{ type: "step", text: "Looking through your tasks" }, reply];
  assert.equal((await ask()).answer, "Ready.");
  assert.deepEqual(steps, ["Looking through your tasks"]);
  for (const change of [
    edit("tasks", "a", { date: "Friday" }), edit("tasks", "a", { title: "" }), edit("tasks", "a", { colour: "red" }),
    { list: "notes", id: "n", kind: "add", fields: {} }, edit("settings", "theme", { theme: "blue" }), edit("profiles", "x", {}),
  ]) {
    lines = [{ ...reply, changes: [change] }];
    await assert.rejects(ask, JSON.stringify(change));
  }
  lines = [{ type: "step", text: "Working on it" }];
  await assert.rejects(ask, /interrupted/);
});

test("a labelled project is created once on save with all tasks, and aliases reuse it", () => {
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
