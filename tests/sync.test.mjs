import assert from "node:assert/strict";
import test from "node:test";
import { exampleData, newTask } from "../lib/organiser.ts";
import { changes, loadWorkspace, marks, merge, saveWorkspace, workspaceSchema } from "../lib/sync.ts";

const base = { ...exampleData("2026-12-25"), name: "Alex Gray" };
const known = marks(base);
const edit = (data, id, fields) => ({ ...data, tasks: data.tasks.map(t => t.id === id ? { ...t, ...fields } : t) });
const without = (data, id) => ({ ...data, tasks: data.tasks.filter(t => t.id !== id) });
const ids = rows => rows.map(row => row.id);

test("a save contains only changed records and the complete order", () => {
  const first = changes({}, base);
  assert.deepEqual([first.data.projects.length, first.data.notes.length, first.data.tasks.length], [3, 3, 7]);
  assert.equal(first.data.name, "Alex Gray");
  assert.deepEqual(first.known, known);
  assert.equal(changes(known, base), null);
  // The order of fields and undefined optional fields are ignored.
  const shuffled = { ...base, tasks: base.tasks.map(t => Object.fromEntries(Object.entries({ ...t, speaker: undefined }).reverse())) };
  assert.equal(changes(known, shuffled), null);

  const added = { ...newTask("design", "2026-12-30"), id: "new", title: "Book the venue" };
  const next = without(edit({ ...base, tasks: [added, ...base.tasks] }, "a", { completed: "2026-12-25" }), "f");
  const { data, known: after } = changes(known, next);
  assert.deepEqual(ids(data.tasks), ["new", "a"]);
  assert.deepEqual([data.notes, data.projects], [[], []]);
  assert.deepEqual(data.removed, { projects: [], notes: [], tasks: ["f"] });
  assert.deepEqual(data.order.tasks, ids(next.tasks));
  assert.deepEqual(data.order.notes, ids(base.notes));
  assert.equal(changes(after, next), null);
  const { data: look } = changes(known, { ...base, theme: "dark" });
  assert.deepEqual([look.theme, look.tasks], ["dark", []]);
});

test("work saved by earlier versions keeps its dark mode", () => {
  const { theme, ...before } = base;
  assert.equal(theme, "auto");
  assert.deepEqual(workspaceSchema.parse({ ...before, dark: false }), workspaceSchema.parse(base));
  assert.equal(workspaceSchema.parse({ ...before, dark: true }).theme, "dark");
  assert.equal(workspaceSchema.parse({ ...base, dark: true }).theme, "auto");
});

test("a large workspace is saved in parts within the size limit", () => {
  const notes = Array.from({ length: 30 }, (_, i) => ({ ...base.notes[0], id: "n" + i, text: "é".repeat(20000) }));
  const large = { ...base, notes };
  let held = {}, parts = 0;
  const seen = [];
  for (let part; (part = changes(held, large)); held = part.known) {
    assert.ok(new TextEncoder().encode(JSON.stringify(part.data)).length < 700000);
    // The order only lists saved records.
    seen.push(...ids(part.data.notes));
    assert.deepEqual(part.data.order.notes, seen);
    assert.ok(++parts < 20);
  }
  assert.ok(parts > 3);
  assert.deepEqual(seen, ids(notes));
  const huge = { ...base, notes: [{ ...notes[0], text: "x".repeat(400000) }] };
  assert.equal(changes({}, huge).data.notes.length, 0, "a large note is saved in its own part");
  assert.equal(changes(changes({}, huge).known, huge).data.notes.length, 1);
});

test("changes from two tabs are merged", () => {
  const added = { ...newTask(), id: "mine", title: "From this tab" };
  const mine = edit({ ...base, tasks: [added, ...base.tasks], theme: "dark" }, "a", { owner: "Nia" });
  const theirs = without(edit({ ...base, projects: [...base.projects, { id: "club", name: "Hiking club", colour: "mint" }] }, "b", { title: "Renamed there" }), "g");
  const both = merge(known, mine, theirs);
  assert.deepEqual(ids(both.tasks), ["mine", "a", "b", "c", "d", "e", "f"]);
  assert.equal(both.tasks[1].owner, "Nia");
  assert.equal(both.tasks[2].title, "Renamed there");
  assert.equal(both.projects.at(-1).name, "Hiking club");
  assert.equal(both.theme, "dark");
  // A side without changes accepts the other one.
  assert.equal(changes(marks(theirs), merge(known, base, theirs)), null);
  assert.equal(changes(marks(mine), merge(known, mine, base)), null);
  assert.equal(changes(known, merge({}, base, base)), null);
});

test("deletions are applied, edits win over deletions and real conflicts are reported", () => {
  assert.ok(!ids(merge(known, base, without(base, "a")).tasks).includes("a"));
  assert.ok(!ids(merge(known, without(base, "a"), base).tasks).includes("a"));
  const edited = edit(base, "a", { title: "Edited" });
  for (const both of [merge(known, edited, without(base, "a")), merge(known, without(base, "a"), edited)]) {
    assert.equal(both.tasks.find(t => t.id === "a").title, "Edited");
  }
  assert.equal(merge(known, edited, edit(base, "a", { title: "Edited there" })), null);
  assert.ok(merge(known, edited, edit(base, "a", { title: "Edited" })));
  // Without a common state, all records are kept.
  assert.equal(merge({}, without(base, "a"), without(base, "b")).tasks.length, 7);
  assert.equal(merge({}, base, edited), null);
});

test("requests contain the profile and failures have a code", async t => {
  const calls = [];
  let answer = () => Response.json({ enabled: true, guest: "abc", revision: 2, data: base, profiles: [{ id: "a".repeat(32), name: "Work" }] });
  t.mock.method(globalThis, "fetch", async (url, init) => { calls.push([url, init]); return answer(); });
  const found = await loadWorkspace("b".repeat(32));
  assert.equal(calls[0][0], "/api/workspace");
  assert.equal(calls[0][1].headers.get("x-mira-profile"), "b".repeat(32));
  assert.deepEqual([found.revision, found.guest, found.data.tasks.length, found.profiles[0].name], [2, "abc", 7, "Work"]);
  answer = () => Response.json({ enabled: false });
  assert.deepEqual(await loadWorkspace(""), { enabled: false, guest: "", profiles: [], data: null, revision: 0 });
  assert.equal(calls[1][1].headers.get("x-mira-profile"), null);
  answer = () => Response.json({ revision: 3 });
  assert.equal(await saveWorkspace("", { revision: 2, save: "x", data: null }), 3);
  assert.deepEqual([calls[2][1].method, calls[2][1].keepalive], ["PUT", true]);
  for (const [code, name] of [[409, "conflict"], [413, "large"], [422, "outdated"], [403, "denied"], [503, "unavailable"]]) {
    answer = () => new Response(null, { status: code });
    await assert.rejects(saveWorkspace("", { revision: 2, save: "x", data: null }), { message: name });
  }
  // A response without `enabled` is incomplete.
  answer = () => Response.json({ revision: 3, data: base, profiles: [] });
  await assert.rejects(loadWorkspace(""), "an incomplete response is rejected");
});
