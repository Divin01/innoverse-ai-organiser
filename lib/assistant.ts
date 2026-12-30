import { z } from "zod";
import { colours, newTask, pretty, projectKey, relative, withTime, type Data, type Note, type Project, type Task } from "./organiser.ts";
import { events } from "./stream.ts";
import { themes, type Theme } from "./theme.ts";

const text = z.string();
const day = z.union([z.iso.date(), z.literal("")]);
const time = z.iso.time({ precision: -1 }).nullable();
const optional = text.nullable();
const kind = z.enum(["add", "edit", "delete"]);
const colour = z.enum(colours);
const taskFields = z.strictObject({
  id: text, title: text.trim().min(1).max(300), description: optional, noteId: optional, excerpt: optional, speaker: optional,
  timestamp: optional, owner: text.max(80), date: day, time, projectId: text, pinned: z.boolean(), completed: day, completedTime: time,
}).partial();
const noteFields = z.strictObject({ title: text.trim().min(1).max(120), summary: text, date: z.iso.date(), time, projectId: text, colour }).partial();
const projectFields = z.strictObject({ id: text, name: text.trim().min(1).max(40), colour }).partial();
const change = z.discriminatedUnion("list", [
  z.object({ list: z.literal("tasks"), id: text, kind, fields: taskFields }),
  z.object({ list: z.literal("notes"), id: text, kind: kind.exclude(["add"]), fields: noteFields }),
  z.object({ list: z.literal("projects"), id: text, kind, fields: projectFields }),
  z.object({ list: z.literal("settings"), fields: z.object({ theme: z.enum(themes) }) }),
]);
const command = z.object({
  action: z.enum(["clear_workspace", "add_examples", "enable_sync", "delete_sync", "use_cloud_copy", "keep_browser_copy", "delete_chats", "switch_profile", "create_profile"]),
  name: text.max(50).optional(),
});
const show = z.object({
  open: z.enum(["here", "home", "tasks", "notes", "calendar", "project", "item", "new note", "search", "notifications", "settings", "help", "past chats", "new chat"]),
  project: text.optional(), kind: z.enum(["task", "note"]).optional(), id: text.optional(), edit: z.boolean().optional(),
  day: day.optional(), layout: z.enum(["grid", "list"]).optional(), sidebar: z.enum(["collapsed", "expanded"]).optional(),
  filter: z.enum(["All", "Today", "Due", "Open", "Done"]).optional(),
  sort: z.enum(["Default order", "Due date", "Pinned first", "Recently added", "Note date", "Title"]).optional(),
});
const result = z.object({
  type: z.literal("result"),
  answer: text.trim().min(1).max(1500),
  items: z.array(z.object({ kind: z.enum(["task", "note"]), id: text })).max(8),
  choices: z.array(text.max(80)).max(4),
  changes: z.array(change),
  command: command.nullable(),
  show: show.nullable(),
  files: z.array(z.object({ note: text, format: z.enum(["pdf", "copy"]) })).max(6),
  organise: z.object({ text: text.min(1).max(50000), date: day, time: text.max(5), project: text }).nullable(),
  confirm: z.boolean(),
  local: z.boolean(),
});
const event = z.discriminatedUnion("type", [z.object({ type: z.literal("step"), text }), result]);

export type Reply = z.infer<typeof result>;
export type Change = z.infer<typeof change>;
export type Command = z.infer<typeof command>;
export type Show = z.infer<typeof show>;
export type Status = "waiting" | "applied" | "dismissed" | "undone" | "stale" | "replaced";
export type Turn = { day: string; question: string; answer: string; items: string[]; plan: string[]; status: Status | "" };
export type Question = {
  question: string; now: string; workspace: unknown; earlier: Turn[]; confirmable: boolean;
  view: { screen: string; label: string; project: string; day: string; items: string[] };
  profile: string; profiles: string[]; sync: "off" | "saved" | "busy" | "conflict" | "error"; chats: boolean;
};

/** Send a message to Ask Mira. `onStep` receives the progress until the reply arrives. */
export async function askMira(question: Question, signal: AbortSignal, onStep: (label: string) => void): Promise<Reply> {
  const response = await fetch("/api/assistant", {
    method: "POST", headers: { "Content-Type": "application/json" }, signal, body: JSON.stringify(question),
  });
  if (response.status === 429) throw new Error("busy");
  if (response.status === 413) throw new Error("large");
  if (!response.ok || !response.body) throw new Error("offline");
  for await (const line of events(response.body)) {
    const message = event.parse(line);
    if (message.type === "result") return message;
    onStep(message.text);
  }
  throw new Error("interrupted");
}

/** Copy the workspace for a request. The longest notes are shortened if it exceeds the size limit. */
export function snapshot({ starter, theme, projects, notes, tasks }: Data, limit = 500000) {
  let room = 50000;
  while (true) {
    const copy = { starter, theme, projects, tasks,
      notes: notes.map(({ id, title, text, summary, insights, date, time, projectId, colour }) => ({
        id, title, summary, insights, date, time, projectId, colour, text: text.slice(0, room), cut: text.length > room })) };
    if (room < 200 || new TextEncoder().encode(JSON.stringify(copy)).length <= limit) return copy;
    room /= 2;
  }
}

type Step<T> = { before?: T; after?: T; at: number };
export type Plan = {
  projects: Step<Project>[]; notes: Step<Note>[]; tasks: Step<Task>[];
  theme?: { before: Theme; after: Theme }; command?: Command;
};

/** Create a plan that links each change to the current version of its record. */
export function makePlan(data: Data, changes: Change[], command?: Command | null): Plan {
  const plan: Plan = { projects: [], notes: [], tasks: [], command: command ?? undefined };
  function step<T extends { id: string }>(rows: T[], blank: Partial<T>, { id, kind, fields }: Exclude<Change, { list: "settings" }>): Step<T> {
    const at = rows.findIndex(row => row.id === id);
    const before = rows[at] as T | undefined;
    if (kind === "add" ? before : !before) throw new Error("unknown record");
    if (kind === "delete") return { before, at };
    const given = Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, value ?? undefined]));
    return { before, at, after: { ...(before ?? blank), ...given, id } as T };
  }
  for (const item of changes) {
    if (item.list === "settings") plan.theme = { before: data.theme, after: item.fields.theme };
    else if (item.list === "tasks") plan.tasks.push(step(data.tasks, newTask(), item));
    else if (item.list === "notes") plan.notes.push(step(data.notes, {}, item));
    else plan.projects.push(step(data.projects, { name: "", colour: "violet" }, item));
  }
  return plan;
}

export const isEmpty = (plan: Plan) => !plan.command && !plan.theme && !plan.projects.length && !plan.notes.length && !plan.tasks.length;

/** Whether a plan deletes data. Such plans can only be confirmed with the button. */
export function isDestructive(plan: Plan) {
  return [...plan.projects, ...plan.notes, ...plan.tasks].some(s => !s.after)
    || !!plan.command && ["clear_workspace", "delete_sync", "use_cloud_copy", "keep_browser_copy", "delete_chats"].includes(plan.command.action);
}

/** Set the completion time to the moment of confirmation. */
export function stamp(plan: Plan, today: string, clock: string): Plan {
  return { ...plan, tasks: plan.tasks.map(s => s.after?.completed && !s.before?.completed
    ? { ...s, after: { ...s.after, completed: today, completedTime: clock } } : s) };
}

function swap<T extends { id: string }>(rows: T[], steps: Step<T>[], undo: boolean, atEnd = false): T[] | null {
  const replaced = new Map<T, T | undefined>();
  const added: { row: T; at: number }[] = [];
  for (const { before, after, at } of steps) {
    const [from, to] = undo ? [after, before] : [before, after];
    // Records are immutable, so a different object means that the record was edited.
    if (from ? !rows.includes(from) : rows.some(row => row.id === to?.id)) return null;
    if (from) replaced.set(from, to);
    else if (to) added.push({ row: to, at });
  }
  const next = rows.flatMap(row => replaced.has(row) ? replaced.get(row) ?? [] : row);
  if (undo) {
    for (const { row, at } of added.sort((a, b) => a.at - b.at)) next.splice(at, 0, row);
    return next;
  }
  const fresh = added.map(item => item.row);
  return atEnd ? [...next, ...fresh] : [...fresh, ...next];
}

/** Apply or undo a complete plan. Returns the unchanged data if any part no longer applies. */
export function applyPlan(data: Data, plan: Plan, undo = false): Data {
  const projects = swap(data.projects, plan.projects, undo, true);
  const notes = swap(data.notes, plan.notes, undo);
  const tasks = swap(data.tasks, plan.tasks, undo);
  if (!projects || !notes || !tasks) return data;
  const folders = new Set(projects.map(p => p.id));
  const sources = new Set(notes.map(n => n.id));
  const names = projects.map(p => projectKey(p.name));
  const landed = <T,>(steps: Step<T>[]) => steps.flatMap(s => {
    const [from, to] = undo ? [s.after, s.before] : [s.before, s.after];
    return to ? [{ from, to }] : [];
  });
  const lost = [...landed<Note | Task>(plan.notes), ...landed<Note | Task>(plan.tasks)].some(({ from, to }) =>
    (to.projectId && to.projectId !== from?.projectId && !folders.has(to.projectId))
    || ("noteId" in to && to.noteId && to.noteId !== (from as Task | undefined)?.noteId && !sources.has(to.noteId)));
  const clash = landed(plan.projects).some(({ to }) => names.filter(name => name === projectKey(to.name)).length > 1);
  if (lost || clash) return data;
  return { ...data, projects, notes, tasks, ...(plan.theme && { theme: plan.theme[undo ? "before" : "after"] }) };
}

export type Row = { key: string; kind: "add" | "edit" | "delete"; label: string; title: string; lines: string[] };

const count = (n: number, word: string) => n + " " + word + (n === 1 ? "" : "s");

/** Describe a plan as a list of changes for the confirmation. */
export function describe(plan: Plan, data: Data, today: string, profile = "", chats = false): Row[] {
  const rows: Row[] = [];
  const names = new Map([...data.projects, ...plan.projects.flatMap(s => s.after ?? s.before ?? [])].map(p => [p.id, p.name]));
  const folder = (id: string) => names.get(id) || "No project";
  function when({ date, time }: { date: string; time?: string }) {
    if (!date) return "No date";
    // Relative days include the exact date, because past chats show the same text later.
    const near = ["Today", "Tomorrow", "Yesterday"].find(name => name === relative(date, today));
    return withTime((near ? near + ", " : "") + pretty(date, { ...(!near && { weekday: "short" }), day: "numeric", month: "short",
      ...(date.slice(0, 4) !== today.slice(0, 4) && { year: "numeric" }) }), time);
  }
  const removed = new Set(plan.projects.filter(s => !s.after).map(s => s.before!.id));
  // Tasks that only move with their note or lose a deleted project are counted, not listed.
  const followers = new Map<string, { tasks: number; notes: number }>();
  function follow(id: string, list: "tasks" | "notes") {
    const total = followers.get(id) ?? { tasks: 0, notes: 0 };
    total[list]++;
    followers.set(id, total);
  }
  function edits(before: Task | Note, after: Task | Note) {
    const lines: string[] = [];
    if (before.title !== after.title) lines.push("Renamed from “" + before.title + "”");
    if (before.date !== after.date || before.time !== after.time) lines.push(("owner" in after ? "Due: " : "Date: ") + when(before) + " → " + when(after));
    return lines;
  }
  const taskRows: Row[] = plan.tasks.flatMap(({ before, after }): Row[] => {
    const item = (after ?? before)!;
    const row = { key: "tasks" + item.id, title: item.title, lines: [] as string[] };
    if (!after) return [{ ...row, kind: "delete", label: "Delete task" }];
    if (!before) {
      const source = data.notes.find(n => n.id === after.noteId);
      row.lines = [[after.owner || "Unassigned", after.date ? "Due " + when(after).replace(/^(?:Today|Tomorrow|Yesterday)/, word => word.toLowerCase()) : "No due date", after.projectId && folder(after.projectId)].filter(Boolean).join(" · "),
        after.description || "", source ? "From “" + source.title + "”" : "", after.pinned ? "Pin to Today" : ""].filter(Boolean);
      return [{ ...row, kind: "add", label: "New task" }];
    }
    row.lines = edits(before, after);
    if (before.owner !== after.owner) row.lines.push("Owner: " + (before.owner || "Unassigned") + " → " + (after.owner || "Unassigned"));
    if (before.description !== after.description) row.lines.push(after.description ? "Description: " + after.description : "Remove the description");
    if (before.pinned !== after.pinned) row.lines.push(after.pinned ? "Pin to Today" : "Unpin from Today");
    if (!before.completed !== !after.completed) row.lines.push(after.completed ? "Mark done" : "Reopen");
    if (before.projectId !== after.projectId) {
      const source = plan.notes.find(s => s.after && s.after.id === before.noteId && s.before?.projectId !== s.after.projectId && s.after.projectId === after.projectId);
      if (!after.projectId && removed.has(before.projectId)) follow(before.projectId, "tasks");
      else if (source) follow(before.noteId!, "tasks");
      else row.lines.push("Project: " + folder(before.projectId) + " → " + folder(after.projectId));
    }
    if (before.noteId && !after.noteId) follow(before.noteId, "tasks");
    return row.lines.length ? [{ ...row, kind: "edit", label: "Edit task" }] : [];
  });
  const noteRows: Row[] = plan.notes.flatMap(({ before, after }): Row[] => {
    const item = (after ?? before)!;
    const row = { key: "notes" + item.id, title: item.title, lines: [] as string[] };
    const tasks = followers.get(item.id)?.tasks ?? 0;
    if (!after) return [{ ...row, kind: "delete", label: "Delete note", lines: tasks ? [count(tasks, "linked task") + " will be kept"] : [] }];
    row.lines = edits(before!, after);
    if (before!.summary !== after.summary) row.lines.push(after.summary ? "Summary: " + after.summary : "Remove the summary");
    if (before!.projectId !== after.projectId) {
      if (!after.projectId && removed.has(before!.projectId)) follow(before!.projectId, "notes");
      else row.lines.push("Project: " + folder(before!.projectId) + " → " + folder(after.projectId) + (tasks ? ", with " + count(tasks, "task") : ""));
    }
    return row.lines.length ? [{ ...row, kind: "edit", label: "Edit note" }] : [];
  });
  for (const { before, after } of plan.projects) {
    const item = (after ?? before)!;
    const row = { key: "projects" + item.id, title: item.name, lines: [] as string[] };
    const kept = followers.get(item.id);
    if (!after) rows.push({ ...row, kind: "delete", label: "Remove project",
      lines: kept ? ["Keeps " + [kept.notes && count(kept.notes, "note"), kept.tasks && count(kept.tasks, "task")].filter(Boolean).join(" and ") + " without a project"] : [] });
    else if (!before) rows.push({ ...row, kind: "add", label: "New project", lines: ["Colour: " + after.colour] });
    else rows.push({ ...row, kind: "edit", label: "Edit project", lines: [before.name !== after.name && "Renamed from “" + before.name + "”",
      before.colour !== after.colour && "Colour: " + before.colour + " → " + after.colour].filter(line => line !== false) });
  }
  rows.push(...noteRows, ...taskRows);
  if (plan.theme) rows.push({ key: "theme", kind: "edit", label: "Settings",
    title: { auto: "Choose the theme automatically", light: "Use light mode", dark: "Use dark mode" }[plan.theme.after],
    lines: plan.theme.after === "auto" ? ["Follows your device and is dark from 18:00 to 08:00"] : [] });
  if (plan.command) {
    const { action, name = "" } = plan.command;
    const contents = [count(data.notes.length, "note"), count(data.tasks.length, "task"), count(data.projects.length, "project")];
    const [title, line, kind = "edit"] = ({
      clear_workspace: ["Clear " + (profile ? profile + "’s" : "this") + " workspace", "Removes " + contents[0] + ", " + contents[1] + " and " + contents[2] + ", also from the saved copy. " + (chats ? "Past chats stay. " : "") + "This cannot be undone.", "delete"],
      add_examples: ["Add the example workspace", "Adds sample projects, notes and tasks. Your own work stays.", "add"],
      enable_sync: ["Save this profile in Firebase", "Keeps its projects, notes, tasks and chats there as you work."],
      delete_sync: ["Stop saving and delete the copy in Firebase", "Your work stays in this browser. The saved copy and its past chats cannot be restored.", "delete"],
      use_cloud_copy: ["Use the version in Firebase", "Replaces what is in this browser. This cannot be undone.", "delete"],
      keep_browser_copy: ["Keep the version in this browser", "Replaces the version in Firebase. This cannot be undone.", "delete"],
      delete_chats: ["Delete all past chats", "Removes every saved chat of this profile, including the messages above. Your notes, tasks and projects stay. This cannot be undone.", "delete"],
      switch_profile: ["Switch to " + name, "Opens that profile’s workspace. This chat ends."],
      create_profile: ["Create the profile " + name, "Opens a new empty workspace. This chat ends and your other profiles stay as they are.", "add"],
    } satisfies Record<Command["action"], [string, string, Row["kind"]?]>)[action] as [string, string, Row["kind"]?];
    rows.push({ key: action, kind, label: "Workspace", title, lines: [line] });
  }
  return rows;
}
