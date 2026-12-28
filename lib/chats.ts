import { z } from "zod";
import type { Status } from "./assistant.ts";
import { dateKey, recordId, relative } from "./organiser.ts";
import { reach } from "./sync.ts";

const text = z.string();
const status = z.enum(["", "waiting", "applied", "dismissed", "undone", "stale", "replaced"]) satisfies z.ZodType<Status | "">;
const chat = z.object({ id: text, title: text, created: text, updated: text, total: z.number().int().positive() });
/** One question as it is kept: what was asked, answered, planned and confirmed. */
const message = z.object({
  id: text, at: text, page: text, question: text, answer: text, status, local: z.boolean(),
  items: z.array(z.object({ kind: z.enum(["task", "note"]), id: text, title: text })),
  changes: z.array(z.object({ kind: z.enum(["add", "edit", "delete"]), label: text, title: text, lines: z.array(text) })),
  files: z.array(z.object({ note: text, format: z.enum(["pdf", "copy"]) })),
});
export type Chat = z.infer<typeof chat>;
export type Kept = z.infer<typeof message>;

/** A name that sorts by age and reads as a time, such as 20261228-140511123-3fa4b2. */
export function chatKey(now: Date) {
  const digits = now.toISOString().replace(/\D/g, "");
  return digits.slice(0, 8) + "-" + digits.slice(8) + "-" + recordId().slice(0, 6);
}
export const moment = (now: Date) => now.toISOString().slice(0, 19) + "Z";

/** The chats that were used last, or last before the time another one was used. */
export async function listChats(profile: string, before = "") {
  return z.object({ chats: z.array(chat), more: z.boolean() }).parse(await reach("/chats" + (before && "?before=" + before), profile));
}

export async function readChat(profile: string, id: string): Promise<Kept[]> {
  return z.object({ messages: z.array(message) }).parse(await reach("/chats/" + id, profile)).messages;
}

function heading(question: string) {
  const line = question.trim().split("\n", 1)[0].trim();
  return line.length > 90 ? line.slice(0, 89).trimEnd() + "…" : line;
}

/** Keeps the conversations of one profile in Firebase. Requests go out one after the other, so the
 *  newest outcome always wins and nothing arrives after its chat was deleted. */
export function recorder(profile: string) {
  // Every message as Firebase has it, and the conversations with something left to save.
  const kept = new Map<string, string>(), left = new Map<string, Kept[]>();
  let last: Promise<void> = Promise.resolve();
  const queue = (work: () => Promise<void>) => last = last.then(work, work);

  async function send(): Promise<void> {
    const [all] = left.values();
    if (!all) return;
    const part: Kept[] = [];
    let size = 0;
    for (const m of all) {
      const length = JSON.stringify(m).length;
      if (kept.get(m.id) === JSON.stringify(m)) continue;
      if (part.length === 100 || (size && size + length > 150000)) break;
      size += length;
      part.push(m);
    }
    if (part.length) {
      await reach("/chats/" + all[0].id, profile, { method: "PUT", body: JSON.stringify({
        title: heading(all[0].question), created: all[0].at, total: all.length,
        messages: Object.fromEntries(part.map(({ id, ...rest }) => [id, rest])),
      }) });
      for (const m of part) kept.set(m.id, JSON.stringify(m));
    } else left.delete(all[0].id);
    return send();
  }

  return {
    /** Fails when Firebase can't be reached. The next call sends all that is still missing. */
    keep(now: Kept[]) {
      // Parsing leaves out what only the open page needs, such as buttons that still work.
      if (now.length) left.set(now[0].id, now.map(m => message.parse(m)));
      return queue(send);
    },
    /** A conversation that came from Firebase. Only what is added to it has to be saved. */
    known(past: Kept[]) {
      for (const m of past) kept.set(m.id, JSON.stringify(message.parse(m)));
    },
    /** Delete one chat, or all of them. */
    forget(id = "") {
      return queue(async () => {
        await reach("/chats" + (id && "/" + id), profile, { method: "DELETE" });
        if (id) left.delete(id);
        else { left.clear(); kept.clear(); }
      });
    },
  };
}

/** In the same order, under the day each was last used. */
export function byDay(chats: Chat[], today: string) {
  const days = new Map<string, Chat[]>();
  for (const item of chats) {
    const day = relative(dateKey(new Date(item.updated)), today);
    days.set(day, [...days.get(day) ?? [], item]);
  }
  return [...days];
}
