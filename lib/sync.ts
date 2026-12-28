import { z } from "zod";
import { colours, type Data } from "./organiser.ts";

const text = z.string();
const day = z.union([z.iso.date(), z.literal("")]);
const time = z.iso.time({ precision: -1 }).optional();
const colour = z.enum(colours);
export const workspaceSchema = z.object({
  starter: z.enum(["added", "cleared"]).optional(),
  name: text, dark: z.boolean(),
  projects: z.array(z.object({ id: text, name: text, colour })),
  notes: z.array(z.object({ id: text, title: text, text, date: day, time, colour, projectId: text, summary: text, highlights: z.array(text).optional(),
    insights: z.array(z.object({ kind: z.enum(["Decision", "Priority", "Risk", "Open question"]), text, excerpt: text })).optional() })),
  tasks: z.array(z.object({
    id: text, title: text, projectId: text, owner: text, date: day, time, completed: day, completedTime: time, pinned: z.boolean(),
    description: text.optional(), noteId: text.optional(), excerpt: text.optional(), speaker: text.optional(), timestamp: text.optional(),
  })),
});
const stored = z.object({
  // False while the server has no Firebase to save to. One that doesn't say is still being
  // updated, so nothing goes there yet and the page tries again.
  enabled: z.boolean(),
  guest: text.default(""),
  profiles: z.array(z.object({ id: z.string().regex(/^[a-f0-9]{32}$/), name: z.string().min(1).max(50) })).default([]),
  data: workspaceSchema.nullable().default(null), revision: z.number().int().nonnegative().default(0),
});
export type Stored = z.infer<typeof stored>;

const lists = ["projects", "notes", "tasks"] as const;
type List = typeof lists[number];
/** What Firebase holds, as a fingerprint of the settings and of every record. */
export type Marks = Record<string, string>;

/** Two different records have a one in 2^53 chance to look the same (cyrb53). */
function mark(value: unknown) {
  let a = 0xdeadbeef, b = 0x41c6ce57;
  for (const letter of new TextEncoder().encode(JSON.stringify(value))) {
    a = Math.imul(a ^ letter, 2654435761);
    b = Math.imul(b ^ letter, 1597334677);
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
  return (4294967296 * (2097151 & b) + (a >>> 0)).toString(36);
}

const settings = ({ name, dark, starter }: Data) => ({ name, dark, starter });

export function marks(data: Data): Marks {
  // Parsing puts every field in the same order, wherever the record came from.
  const clean = workspaceSchema.parse(data);
  return Object.fromEntries([["settings", mark(settings(clean))],
    ...lists.flatMap(list => clean[list].map(row => [list + "/" + row.id, mark(row)]))]);
}

/** The next save: records that are new or different, the ids that went, and the order. Null when
 *  Firebase has it all. A very large workspace goes out in parts, so call it again afterwards. */
export function changes(known: Marks, data: Data, room = 300000) {
  const clean = workspaceSchema.parse(data);
  const now = marks(clean);
  const next: Marks = { settings: now.settings };
  let sent = 0;
  function pick<T extends { id: string }>(list: List, rows: T[]) {
    return rows.filter(row => {
      const key = list + "/" + row.id;
      if (known[key] !== now[key]) {
        const size = new TextEncoder().encode(JSON.stringify(row)).length;
        if (sent && sent + size > room) {
          if (known[key]) next[key] = known[key];
          return false;
        }
        sent += size;
      }
      next[key] = now[key];
      return known[key] !== now[key];
    });
  }
  const rows = { projects: pick("projects", clean.projects), notes: pick("notes", clean.notes), tasks: pick("tasks", clean.tasks) };
  const ids = (list: List, keys: string[]) => keys.filter(key => key.startsWith(list + "/")).map(key => key.slice(list.length + 1));
  const each = (keys: string[]) => ({ projects: ids("projects", keys), notes: ids("notes", keys), tasks: ids("tasks", keys) });
  const removed = Object.keys(known).filter(key => !now[key]);
  if (!sent && !removed.length && known.settings === now.settings) return null;
  return { data: { ...settings(clean), ...rows, order: each(Object.keys(next)), removed: each(removed) }, known: next };
}
export type Change = NonNullable<ReturnType<typeof changes>>["data"];

/** Bring together what changed here and what changed in Firebase since both looked like `known`.
 *  Null when one record was changed in both places, because only the person can settle that. */
export function merge(known: Marks, here: Data, there: Data): Data | null {
  const mine = workspaceSchema.parse(here), theirs = workspaceSchema.parse(there);
  const ours = marks(mine), other = marks(theirs);
  let clash = false;
  function settle<T extends { id: string }>(list: List, a: T[], b: T[]) {
    const local = new Map(a.map(row => [row.id, row])), remote = new Map(b.map(row => [row.id, row]));
    const added = a.filter(row => !remote.has(row.id));
    // New records go where the app puts them: projects last, everything else on top.
    return (list === "projects" ? [...b, ...added] : [...added, ...b]).flatMap(({ id }) => {
      const key = list + "/" + id;
      if (ours[key] === other[key] || other[key] === known[key]) return local.get(id) ?? [];
      if (ours[key] === known[key]) return remote.get(id) ?? [];
      // Deleted in one place and edited in the other. The edit is the safer one to keep.
      if (local.has(id) && remote.has(id)) clash = true;
      return local.get(id) ?? remote.get(id) ?? [];
    });
  }
  const merged = {
    ...settings(ours.settings === known.settings ? theirs : mine),
    projects: settle("projects", mine.projects, theirs.projects),
    notes: settle("notes", mine.notes, theirs.notes),
    tasks: settle("tasks", mine.tasks, theirs.tasks),
  };
  return clash ? null : merged;
}

/** One request to the saved copy. Failures have a short name that the page explains. */
export async function reach(path: string, profile: string, init: RequestInit = {}) {
  const small = typeof init.body !== "string" || init.body.length < 20000;
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (profile) headers.set("x-mira-profile", profile);
  const response = await fetch("/api/workspace" + path, {
    // Lets a last save finish while the page closes. Browsers allow that for small ones only.
    cache: "no-store", keepalive: !!init.method && small, ...init, headers,
  });
  if (response.ok) return response.json();
  throw new Error(({ 401: "denied", 403: "denied", 404: "missing", 409: "conflict", 413: "large", 422: "outdated" } as Record<number, string>)[response.status] ?? "unavailable");
}

// A profile that is saved in the background must not be listed as the open one.
const quietly = (background: boolean): HeadersInit => background ? { "x-mira-background": "true" } : {};

export async function loadWorkspace(profile: string, background = false): Promise<Stored> {
  return stored.parse(await reach("", profile, { headers: quietly(background) }));
}

export async function saveWorkspace(profile: string, change: { revision: number; save: string; data: Change | null }, background = false): Promise<number> {
  const { revision } = await reach("", profile, { method: "PUT", body: JSON.stringify(change), headers: quietly(background) });
  return z.number().int().nonnegative().parse(revision);
}
