import { z } from "zod";
import type { Data, Note, Task } from "./organiser";

export const responseSchema = z.object({
  answer: z.string().trim().min(1).max(460),
  references: z.array(z.number().int().nonnegative()).max(5),
  operation: z.enum(["pin", "unpin", "complete", "reopen", "tomorrow"]).nullable(),
  local: z.boolean(),
});
export type Reply = z.infer<typeof responseSchema>;
export type Operation = NonNullable<Reply["operation"]>;
export type Source = { kind: "note"; item: Note } | { kind: "task"; item: Task };

export const verbs: Record<Operation, string> = {
  pin: "Pin to Today", unpin: "Unpin from Today", complete: "Mark done",
  reopen: "Reopen", tomorrow: "Move to tomorrow",
};

export function prepareView(data: Data, tasks: Task[], notes: Note[], now: string, question: string, previous: string[]) {
  const project = new Map(data.projects.map(p => [p.id, p.name]));
  // The row subtitle can show a note title even on a page without any note cards.
  const linkedNotes = new Map(data.notes.map(note => [note.id, note.title]));
  const words = [...new Set(question.toLowerCase().match(/[\p{L}\p{N}]{3,}/gu) || [])];
  const counts = { tasks: tasks.length, notes: notes.length, open: 0, done: 0, pinned: 0, unassigned: 0, undated: 0, overdue: 0 };
  const records: { source: Source; score: number; row: Record<string, string | boolean> }[] = [];
  function add(source: Source, detail: string, fields: Record<string, string | boolean>, priority: number) {
    const item = source.item;
    const row = { kind: source.kind, title: item.title.slice(0,300), date: [item.date, item.time].filter(Boolean).join(" "),
      project: project.get(item.projectId) || "", detail: detail.slice(0,1000), ...fields };
    const label = [row.title, row.project, fields.owner || "", fields.sourceNote || ""].join(" ").toLowerCase();
    const body = detail.toLowerCase();
    const weight = words.reduce((total, word) => total + (label.includes(word) ? 5 : body.includes(word) ? 2 : 0), 0);
    records.push({ source, row, score: priority + weight + (previous.includes(item.id) ? 6 : 0) });
  }
  for (const task of tasks) {
    const overdue = !!task.date && !task.completed && task.date + " " + (task.time || "23:59") < now;
    if (task.completed) counts.done++;
    else {
      counts.open++;
      if (overdue) counts.overdue++;
      if (task.pinned) counts.pinned++;
      if (!task.owner) counts.unassigned++;
      if (!task.date) counts.undated++;
    }
    const priority = (overdue ? 3 : 0) + (task.pinned ? 1 : 0) + (!task.owner && /unassigned|owner/i.test(question) ? 4 : 0);
    add({ kind: "task", item: task }, task.description || task.excerpt || "", {
      owner: task.owner, pinned: task.pinned, overdue, done: [task.completed,task.completedTime].filter(Boolean).join(" "),
      sourceNote: task.noteId ? linkedNotes.get(task.noteId) || "" : "",
    }, priority);
  }
  for (const note of notes) {
    const points = [...(note.insights || []).map(i => i.kind + " · " + i.text), ...(note.insights?.length ? [] : note.highlights || [])];
    const info = [note.summary, ...points].filter(Boolean).join("\n");
    add({kind: "note", item: note}, info, {}, /note|summar|decision|risk/i.test(question) ? 5 : 0);
  }
  // Maintain the page order for ordinary views and rank the overflow on larger ones.
  if (records.length > 48) records.sort((a,b) => b.score - a.score);
  const selection = records.slice(0,48);
  return { counts, records: selection.map(x => x.row), sources: selection.map(x => x.source) };
}

export function sourcesFor(reply: Reply, sources: Source[]) {
  const selected = [...new Set(reply.references)].map(i => sources[i]);
  if (selected.some(s => !s) || (reply.operation && (!selected.length || selected.some(s => s.kind !== "task")))) {
    throw new Error("The suggested records couldn’t be verified.");
  }
  return selected;
}

export function proposeChanges(tasks: Task[], operation: Operation, today: string, time: string, tomorrow: string) {
  return tasks.map(before => {
    const after = { ...before };
    if (operation === "pin" || operation === "unpin") after.pinned = operation === "pin";
    if (operation === "reopen" || operation === "complete") {
      after.completed = operation === "complete" ? today : "";
      after.completedTime = operation === "complete" ? time : undefined;
    }
    if (operation === "tomorrow") after.date = tomorrow;
    return { before, after };
  });
}

export type Changes = ReturnType<typeof proposeChanges>;

// Immutable records make it possible to reject a stale preview or undo without clobbering another edit.
export function applyChanges(data: Data, changes: Changes, undo = false): Data {
  const replacements = new Map(changes.map(({ before, after }) => undo ? [after, before] : [before, after]));
  if (!changes.length || changes.length > 5 || replacements.size !== changes.length ||
    [...replacements.keys()].some(t => !data.tasks.includes(t))) return data;
  return { ...data, tasks: data.tasks.map(task => replacements.get(task) ?? task) };
}
