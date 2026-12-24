export const colours = ["violet", "blue", "amber", "mint", "rose"] as const;
export type Colour = typeof colours[number];
export type Project = { id: string; name: string; colour: Colour };
export type Task = {
  id: string;
  title: string;
  noteId?: string;
  excerpt?: string;
  owner: string;
  date: string;
  projectId: string;
  pinned: boolean;
  completed: string;
};
export type Note = {
  id: string;
  title: string;
  text: string;
  summary: string;
  highlights?: string[];
  date: string;
  projectId: string;
  colour: Colour;
};
export type Data = {
  name: string;
  projects: Project[];
  tasks: Task[];
  notes: Note[];
  dark: boolean;
};
export type Screen = "Home" | "My tasks" | "Notes" | "Calendar" | "Project";
export type Editor =
  | { kind: "task"; task: Task }
  | { kind: "note"; note: Note }
  | { kind: "compose" }
  | { kind: "organise"; text: string; date: string; projectId: string; fromHome: boolean }
  | { kind: "review"; note: Note; tasks: Task[]; fromHome: boolean; source: "Gemini" | "Local"; checks?: Record<string, string> }
  | { kind: "project"; project: Project }
  | { kind: "settings" | "search" | "help" | "notifications" | "navigation" };

export function dateKey(d: Date) {
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
}
export const dateOf = (key: string) => new Date(key + "T12:00:00");
export function shift(key: string, days: number) {
  const d = dateOf(key);
  d.setDate(d.getDate() + days);
  return dateKey(d);
}
export function pretty(key: string, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) {
  return key ? dateOf(key).toLocaleDateString("en-GB", options) : "No due date";
}
export function relative(key: string, today: string) {
  if (key === today) return "Today";
  if (key === shift(today, -1)) return "Yesterday";
  if (key === shift(today, 1)) return "Tomorrow";
  return pretty(key, key.slice(0, 4) === today.slice(0, 4) ? undefined : { day: "numeric", month: "short", year: "numeric" });
}
export function focusTasks(tasks: Task[], today: string) {
  return tasks.filter(t => t.completed ? t.completed === today : t.pinned || (t.date && t.date <= today))
    .sort((a, b) => Number(!!a.completed) - Number(!!b.completed)
      || (a.date || "9999").localeCompare(b.date || "9999")
      || Number(b.pinned) - Number(a.pinned));
}

// A phone accessing a LAN dev server over HTTP may not expose randomUUID.
export function recordId() {
  return crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");
}
export function newTask(projectId = "", date = ""): Task {
  return { id: recordId(), title: "", projectId, date, owner: "", pinned: false, completed: "" };
}

export const samples = [
  { title: "Design review", text: "We agreed to simplify the mobile checkout and test it with three users.\n- Amina will update the checkout screens by tomorrow.\n- Send the prototype to the team today.\n- Confirm the testing schedule." },
  { title: "Voice-note transcript", text: "Okay, quick thought after the launch call. The new landing page is live and the signup form looks good. I need to check the analytics tomorrow. Also, send the launch recap to Leo." },
  { title: "Project catch-up", text: "The project is on track. We might change the colour palette at some point.\nTODO: Review the accessibility feedback.\n- Organise a planning session next week." },
  { title: "Launch handover", text: "Quick sync with Thabo, he needs to fix the login bug by Friday and Sarah is sending the client deck tomorrow. Oh, also remind me to book the venue next week. Important: the launch is on hold until the login works." },
];

// Explicit offline option. Keep this separate from the Gemini request.
export function draftNote(text: string, date: string, projectId = "") {
  const parts = text.trim().split(/\n+|(?<=[.!?])\s+/).map(s => s.trim()).filter(Boolean);
  const id = recordId();
  const tasks: Task[] = [];
  const context: string[] = [];
  for (const part of parts) {
    const marker = /^(?:[-*•]|\d+[.)]|(?:todo|action|task)\s*:)\s*/i;
    const sentence = part.replace(marker, "").replace(/^(?:also,? |please )/i, "");
    const assigned = sentence.match(/^([A-Z][\p{L}'-]+(?: [A-Z][\p{L}'-]+)?) (?:will|needs to) (.+)$/u);
    const firstPerson = /^I (?:need to|will|have to) /i;
    const action = /^(?:send|follow up|draft|create|book|finish|schedule|confirm|update|prepare|share|review|call|check|test|submit|email|fix|write|organise|plan|design|buy|meet|add|pay|remind|complete|build)\b/i;
    if (!(marker.test(part) || assigned || firstPerson.test(sentence) || action.test(sentence))
      || /^(we|they|it|he|she|you) will\b|\b(maybe|might|could|possibly)\b/i.test(sentence)) {
      context.push(part);
      continue;
    }
    const raw = (assigned?.[2] ?? sentence).replace(firstPerson, "").replace(/[.!]$/, "");
    const due = raw.match(/\s+(?:(?:by|on|due)\s+)?(today|tomorrow|\d{4}-\d{2}-\d{2})$/i);
    let deadline = "";
    if (due) {
      const value = due[1].toLowerCase();
      if (value === "today") deadline = date;
      else if (value === "tomorrow") deadline = shift(date, 1);
      else if (dateKey(dateOf(value)) === value) deadline = value;
    }
    const title = (deadline && due ? raw.slice(0, due.index) : raw).trim();
    if (!title) continue;
    tasks.push({ ...newTask(projectId, deadline), noteId: id, excerpt: part, title: title[0].toUpperCase() + title.slice(1),
      owner: assigned?.[1] || "" });
  }
  const title = samples.find(s => s.text === text.trim())?.title || parts[0]?.replace(/^[-*• ]+/, "").replace(/[.!]$/, "").split(/\s+/).slice(0, 7).join(" ").slice(0, 72) || "Untitled note";
  const summary = (context.length ? context : parts).slice(0, 2).join(" ");
  const note: Note = { id, text: text.trim(), date, title, summary: summary.length > 260 ? summary.slice(0, 257).trimEnd() + "…" : summary, projectId, colour: "violet" };
  return { note, tasks };
}
