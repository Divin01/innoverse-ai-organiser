export const colours = ["violet", "blue", "amber", "mint", "rose"] as const;
export type Colour = typeof colours[number];
export type Project = { id: string; name: string; colour: Colour };
export type Task = {
  id: string;
  title: string;
  noteId?: string;
  excerpt?: string;
  timestamp?: string;
  speaker?: string;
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
  insights?: { kind: "Decision" | "Priority" | "Risk" | "Open question"; text: string; excerpt: string }[];
  date: string;
  projectId: string;
  colour: Colour;
};
export type Data = {
  starter?: "added" | "cleared";
  name: string;
  projects: Project[];
  tasks: Task[];
  notes: Note[];
  dark: boolean;
};
export type Screen = "Home" | "My tasks" | "Notes" | "Calendar" | "Project";
export type Editor =
  | { kind: "task"; task: Task }
  | { kind: "note"; note: Note; editing?: boolean }
  | { kind: "compose" }
  | { kind: "organise"; text: string; date: string; projectId: string; fromHome: boolean }
  | { kind: "review"; note: Note; tasks: Task[]; fromHome: boolean; source: "Mira" | "Extractive" | "Local"; suggestedProject?: string; checks?: Record<string, string> }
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
  { title: "Team transcript", text: "02:10 - Nandi Khumalo\nProject: Cedar. We agreed to invite 24 readers, six per person. Can everyone hear me?\n\n02:28 - Evan de Vries\nI'll design the event poster by tonight and share it in the group. Nandi, can you check the budget?\n\n02:44 - Nandi Khumalo\nYes, I'll check the budget tomorrow and send the totals to Evan. No rush on the poster, we haven't confirmed its deadline yet.\n\n03:01 - Unidentified Speaker\nI'll book the room.\n\n03:10 - Evan de Vries\nThe welcome email has already gone out. We might change the colour scheme." },
];

// Dates are fixed on the day this guest first opens the workspace.
export function exampleData(today: string): Data {
  const yesterday = shift(today, -1);
  return {
    name: "", starter: "added",
    dark: false,
    projects: [
      { id: "design", name: "Design", colour: "violet" },
      { id: "dev", name: "Development", colour: "blue" },
      { id: "personal", name: "Personal", colour: "amber" },
    ],
    tasks: [
      { id: "a", title: "Review the onboarding wireframes", projectId: "design", date: yesterday, owner: "Divin", noteId: "sync", excerpt: "Divin to review the onboarding wireframes today", pinned: true, completed: "" },
      { id: "b", title: "Finalise the API documentation", projectId: "dev", date: today, owner: "Divin", noteId: "sprint", excerpt: "Divin will finalise the API documentation tomorrow", pinned: true, completed: "" },
      { id: "c", title: "Book a dentist appointment", projectId: "personal", date: today, owner: "", noteId: "week", excerpt: "book a dentist appointment in three days", pinned: false, completed: "" },
      { id: "d", title: "Share design assets with the team", projectId: "design", date: today, owner: "Divin", noteId: "sync", excerpt: "Divin to review the onboarding wireframes today and share design assets with the team tomorrow.", pinned: false, completed: today },
      { id: "e", title: "Test the new authentication flow", projectId: "dev", date: shift(today, 1), owner: "Divin", noteId: "sprint", excerpt: "Divin will finalise the API documentation tomorrow and test the new authentication flow the day after.", pinned: false, completed: "" },
      { id: "f", title: "Plan a weekend hike", projectId: "personal", date: "", owner: "", noteId: "week", excerpt: "Plan a weekend hike.", pinned: false, completed: "" },
      { id: "g", title: "Schedule the usability sessions", projectId: "design", date: shift(today, 2), owner: "Nia", noteId: "sync", excerpt: "Nia will schedule the usability sessions in three days.", pinned: false, completed: "" },
    ],
    notes: [
      { id: "sync", title: "Design team sync", projectId: "design", colour: "violet", date: yesterday,
        highlights: ["We agreed on a simpler first step."],
        summary: "We reviewed the onboarding flow and agreed on a simpler first step for new users.",
        text: "Design sync - reduce sign-up friction. We agreed on a simpler first step. Divin to review the onboarding wireframes today and share design assets with the team tomorrow. Nia will schedule the usability sessions in three days." },
      { id: "sprint", title: "Sprint planning", projectId: "dev", colour: "blue", date: yesterday,
        highlights: ["Priority for the next release is authentication."],
        summary: "This sprint focuses on API documentation, authentication and the next release.",
        text: "Priority for the next release is authentication. Divin will finalise the API documentation tomorrow and test the new authentication flow the day after." },
      { id: "week", title: "Weekly reset", projectId: "personal", colour: "amber", date: shift(today, -3),
        summary: "A few personal errands to take care of and ideas for getting outdoors this weekend.",
        text: "Personal errands - book a dentist appointment in three days. Make time to get outdoors, maybe with friends. Plan a weekend hike." },
    ],
  };
}

export function isBlank(data: Data) {
  return !data.tasks.length && !data.notes.length && !data.projects.length;
}

export function initialiseWorkspace(data: Data, today: string) {
  if (data.starter || !isBlank(data)) return data;
  return { ...exampleData(today), name: data.name, dark: data.dark };
}

// Explicit import for people who already have notes. Reuse matching project
// names and retain the original IDs of every existing workspace record.
export function addExamples(data: Data, today: string): Data {
  if (data.starter === "added") return data;
  const examples = exampleData(today);
  const projects = [...data.projects];
  const links = new Map(examples.projects.map(sample => {
    const match = projects.find(p => p.name.trim().toLowerCase() === sample.name.toLowerCase() || p.id === sample.id);
    if (!match) projects.push(sample);
    return [sample.id, match || sample];
  }));
  const notes = examples.notes.filter(n => !data.notes.some(current => current.id === n.id)).map(n => {
    const project = links.get(n.projectId)!;
    return { ...n, projectId: project.id, colour: project.colour };
  });
  const tasks = examples.tasks.filter(t => !data.tasks.some(current => current.id === t.id))
    .map(t => ({ ...t, projectId: links.get(t.projectId)!.id }));
  return { ...data, starter: "added", projects, notes: [...data.notes, ...notes], tasks: [...data.tasks, ...tasks] };
}

export function clearWorkspace(data: Data): Data {
  return { name: data.name, dark: data.dark, starter: "cleared", tasks: [], notes: [], projects: [] };
}

// Browser-only fallback when the analysis service cannot be reached.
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

export function projectSuggestion(text: string, proposed: string | undefined, projects: Project[]) {
  const normal = (value: string) => value.trim().replace(/\s+/g, " ").toLowerCase();
  const explicit = text.match(/(?:^|\n)\s*project\s*[:=-]\s*([^\n,;.!?]{1,40})(?=[\n,;.!?]|$)/i)?.[1]?.trim();
  const name = explicit || proposed?.trim();
  if (name && name.length <= 40 && normal(text).includes(normal(name))) {
    const match = projects.find(p => normal(p.name) === normal(name));
    return { name: match?.name || name, existing: match };
  }
  // Keep the workspace catalogue in the browser. Avoid matching fragments of names.
  const words = (value: string) => " " + normal(value).replace(/[^\p{L}\p{N}]+/gu, " ").trim() + " ";
  const source = words(text);
  const matches = projects.filter(p => {
    const phrase = words(p.name);
    return phrase.trim().length >= 3 && source.includes(phrase);
  });
  if (matches.length === 1) return { name: matches[0].name, existing: matches[0] };
}

export function saveReview(data: Data, note: Note, tasks: Task[], proposed?: Project): Data {
  if (data.notes.some(n => n.id === note.id)) return data;
  const existing = proposed && data.projects.find(p => p.name.toLowerCase() === proposed.name.toLowerCase());
  const project = existing || proposed || data.projects.find(p => p.id === note.projectId);
  const saved = { ...note, projectId: project?.id || "", colour: project?.colour || note.colour };
  const actions = tasks.map(t => ({ ...t, projectId: saved.projectId, noteId: saved.id }));
  return { ...data, projects: proposed && !existing ? [...data.projects, proposed] : data.projects,
    notes: [saved, ...data.notes], tasks: [...actions, ...data.tasks] };
}
