import assert from "node:assert/strict";
import test from "node:test";
import { addExamples, clearWorkspace, compareDue, draftNote, exampleData, focusTasks, initialiseWorkspace, isOverdue, keyQuotes, localDateTime, newTask, projectSuggestion, saveReview, timeKey, withTime } from "../lib/organiser.ts";
import { isExample, samples } from "../lib/samples.ts";

const reference = "2026-12-31";

test("meeting actions keep their evidence and cross the year boundary from the note date", () => {
  const { note, tasks } = draftNote(samples[0].text, reference, "design");
  assert.deepEqual(tasks.map(t => [t.title, t.owner, t.date, t.time]), [
    ["Update the checkout screens", "Amina", "2027-01-01", "14:30"],
    ["Test the error messages with a screen reader", "Ravi", "2027-01-01", undefined],
    ["Send the prototype to the team", "", reference, undefined],
    ["Invite the three users", "Zoë", "2027-01-04", undefined],
    ["Confirm the testing schedule", "", "", undefined],
  ]);
  for (const task of tasks) {
    assert.equal(task.noteId, note.id);
    assert.equal(task.projectId, "design");
    assert.ok(note.text.includes(task.excerpt));
  }
});

test("local clocks include midnight without adding a time to all-day items", () => {
  assert.equal(timeKey(new Date(2026, 11, 31, 0, 5)), "00:05");
  assert.equal(withTime("Today", "00:00"), "Today · 00:00");
  assert.equal(withTime("Today"), "Today");
  assert.equal(localDateTime(reference), reference);
  assert.equal(localDateTime(reference, "23:48"), reference + "T23:48");
});

test("offline draft separates the reference time from quoted deadlines", () => {
  const text = "Amina will send the files tomorrow at 2:15 pm. Review the draft today by 09h00. Call Pat today.";
  const { note, tasks } = draftNote(text, reference, "", "19:35");
  assert.equal(note.time, "19:35");
  assert.deepEqual(tasks.map(t => [t.title, t.date, t.time]), [
    ["Send the files", "2027-01-01", "14:15"],
    ["Review the draft", reference, "09:00"],
    ["Call Pat", reference, undefined],
  ]);
});

test("relative minutes roll over locally and need a known note time", () => {
  const text = "Call Pat in 40 minutes. Post results Friday at noon.";
  const { tasks } = draftNote(text, reference, "", "23:30");
  assert.deepEqual(tasks.map(t => [t.date, t.time]), [["2027-01-01", "00:10"], ["2027-01-01", "12:00"]]);
  assert.equal(draftNote(text, reference).tasks[0].date, "");
});

test("deadlines sort to the minute and all-day tasks stay open throughout their day", () => {
  const allDay = newTask("", reference);
  const morning = { ...newTask("", reference), time: "09:30" };
  const evening = { ...newTask("", reference), time: "21:00" };
  const undated = newTask();
  assert.deepEqual([undated, allDay, evening, morning].sort(compareDue), [morning, evening, allDay, undated]);
  assert.deepEqual(focusTasks([allDay, evening, morning], reference), [morning, evening, allDay]);
  assert.equal(isOverdue(morning, reference, "09:30"), false);
  assert.equal(isOverdue(morning, reference, "09:31"), true);
  assert.equal(isOverdue({ ...morning, completed: reference }, reference, "09:31"), false);
  assert.equal(isOverdue(allDay, reference, "23:59"), false);
  assert.equal(isOverdue(allDay, "2027-01-01", "00:00"), true);
  assert.equal(isOverdue(undated, "2027-01-01", "00:00"), false);
});

test("the transcript keeps discussion separate from commitments", () => {
  const { tasks } = draftNote(samples[1].text, reference);
  assert.deepEqual(tasks.map(t => [t.title, t.date]), [
    ["Check the analytics", "2027-01-01"],
    ["Call the printer about the banners tomorrow before 11:00", ""],
    ["Send the launch recap to Leo", ""],
  ]);
  assert.ok(tasks.every(t => !t.owner));
});

test("missing dates and owners stay unknown, including an ambiguous week", () => {
  const { tasks } = draftNote(`Project catch-up, new website

We might change the colour palette at some point.

TODO: Review the accessibility feedback.
TODO: Find out why messages from the contact form end up in spam.
- Organise a planning session next week.
- Femi will replace the two small photos by tomorrow.
- Helena will write the privacy text and send it to the client by Friday at 12:00.`, reference);
  const [known, unknown] = [tasks.filter(t => t.owner), tasks.filter(t => !t.owner)];
  assert.deepEqual(known.map(t => [t.owner, t.date, t.time]), [["Femi", "2027-01-01", undefined], ["Helena", "2027-01-01", "12:00"]]);
  assert.equal(unknown.length, 3);
  assert.ok(unknown.every(t => !t.date));
  assert.match(unknown[2].title, /next week/);
  assert.equal(draftNote("We might revisit this later.", reference).tasks.length, 0);
  assert.equal(draftNote("Send report by 2026-02-30", reference).tasks[0].date, "");
});

test("examples are complete meetings, and only one has fixed dates", () => {
  const months = "january|february|march|april|may|june|july|august|september|october|november|december";
  for (const { title, text } of samples) {
    // Notes of at least 1,200 characters are read twice.
    assert.ok(text.length >= 1200, title);
    const dates = new RegExp("\\b(?:\\d{1,2} (?:" + months + ")|(?:" + months + ") \\d|20\\d\\d|\\d{1,2}/\\d)", "i");
    assert.equal(dates.test(text), title === "Meeting transcript", title);
    // A line such as "Venue: about 60 people" would be parsed as a speaker turn.
    if (!["Team transcript", "Meeting transcript"].includes(title)) assert.doesNotMatch(text, /^(?!TODO)[A-Z][\w ]{1,30}:/m, title);
    assert.ok(isExample("\n" + text + "\n"));
    assert.ok(!isExample(text + "\nAlso call Sam."));
  }
  assert.deepEqual(samples.map(sample => sample.title).reverse(),
    ["Meeting transcript", "Launch handover", "Team transcript", "Voice-note transcript", "Design review"]);
  // Topic words such as "design" must not suggest an unrelated project.
  const { projects } = exampleData(reference);
  assert.deepEqual(samples.filter(({ text }) => projectSuggestion(text, undefined, projects)?.existing).map(({ title }) => title), ["Design review"]);
});

test("Today keeps pinned undated work, overdue work and today's completions without duplicates", () => {
  const pinned = { ...newTask(), pinned: true };
  const late = { ...newTask("", "2026-12-30"), pinned: true };
  const completed = { ...newTask(), completed: reference };
  const tasks = [newTask(), pinned, completed, { ...late, completed: "2026-12-30" }, newTask("", "2027-01-01"), late];
  assert.deepEqual(focusTasks(tasks, reference), [late, pinned, completed]);
});

test("only initialise an empty workspace once, including after an explicit clear", () => {
  const guest = { name: "Guest", theme: "dark", tasks: [], projects: [], notes: [] };
  const data = initialiseWorkspace(guest, reference);
  assert.deepEqual([data.projects.length, data.notes.length, data.tasks.length], [3, 3, 7]);
  assert.equal(initialiseWorkspace(data, "2027-01-01"), data);
  assert.ok(data.tasks.every(task => data.notes.some(n => n.id === task.noteId && n.text.includes(task.excerpt))));
  const cleared = clearWorkspace(data);
  assert.equal(initialiseWorkspace(cleared, "2027-01-02"), cleared);
  assert.equal(cleared.tasks.length, 0);
  assert.equal(cleared.name, "Guest");
  assert.equal(cleared.theme, "dark");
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

test("key points never repeat a quote that an insight already covers", () => {
  const note = { ...exampleData("2027-01-08").notes[0], highlights: ["Hard no on the Rust rewrite."] };
  assert.deepEqual(keyQuotes(note), note.highlights);
  assert.deepEqual(keyQuotes({ ...note, insights: [{ kind: "Decision", text: "The adapter stays in Java.", excerpt: "Keep the existing Java service as-is." }] }), []);
});
