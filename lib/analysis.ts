import { z } from "zod";
import { newTask, recordId, type Editor, type Note } from "./organiser.ts";
import { events } from "./stream.ts";

export type RequestDraft = Extract<Editor, { kind: "organise" }>;
export type Review = Extract<Editor, { kind: "review" }>;

const day = z.iso.date();
const clock = z.union([z.iso.time({ precision: -1 }), z.literal("")]);
const reference = z.object({ type: z.literal("reference"), date: day, time: clock });
const clarification = z.object({ type: z.literal("clarify"), dates: z.array(day).max(3), excerpt: z.string().max(240), reason: z.string().max(500).optional() });
const thought = z.object({ type: z.literal("thinking"), question: z.string().min(1).max(240), answer: z.string().min(1).max(600) });
const question = z.object({
  field: z.enum(["owner", "deadline", "detail"]),
  question: z.string().min(1).max(240), why: z.string().max(400),
  options: z.array(z.string().max(80)).max(4),
});
// How Mira worked out the day. With options, only the reader can say which one it was.
const meeting = z.object({
  why: z.string().max(700), options: z.array(day).max(4).optional(), decides: z.string().max(200).optional(),
});
const item = z.object({
  ask: z.array(question).max(3).default([]),
  why: z.string().max(400).optional(),
  title: z.string().trim().min(1).max(300),
  // Empty when Mira could not quote the exact words. The check then says so.
  excerpt: z.string().max(900),
  speaker: z.string().max(80).optional(), timestamp: z.string().max(12).optional(),
  owner: z.string().max(80),
  date: z.union([z.iso.date(), z.literal("")]),
  time: z.iso.time({ precision: -1 }).optional(),
  check: z.string().max(240),
});
const result = z.object({
  referenceDate: day.optional(), referenceTime: clock.optional(),
  meeting: meeting.optional(), unchecked: z.boolean().optional(),
  people: z.array(z.string().max(80)).max(24).default([]),
  title: z.string().trim().min(1).max(120),
  summary: z.string().trim().min(1).max(900),
  tasks: z.array(item).max(60),
  mode: z.enum(["extractive", "cloud"]).optional(),
  project: z.string().max(40).optional(),
  insights: z.array(z.object({ kind: z.enum(["Decision", "Priority", "Risk", "Open question"]),
    text: z.string().min(1).max(200), excerpt: z.string().min(1).max(400) })).max(6).optional(),
  highlights: z.array(z.string().min(1).max(220)).max(3).default([]),
  // Returned untouched with the answers. The server keeps nothing between requests.
  state: z.unknown().optional(),
});
const event = z.discriminatedUnion("type", [
  reference, clarification, thought,
  z.object({ type: z.literal("reading") }),
  z.object({ type: z.literal("actions"), summary: z.string().max(900), count: z.number().int().min(0).max(60) }),
  z.object({ type: z.literal("checking") }),
  z.object({ type: z.literal("reconciling") }),
  z.object({ type: z.literal("resolving") }),
  z.object({ type: z.literal("applying") }),
  z.object({ type: z.literal("retry") }),
  z.object({ type: z.literal("result"), draft: result }),
  z.object({ type: z.literal("error"), code: z.string() }),
]);
export type Progress = Exclude<z.infer<typeof event>, { type: "result" | "error" | "clarify" }>;
export type Thought = z.infer<typeof thought>;

export type Details = {
  type: "details"; review: Review; people: string[]; state: unknown; round: number;
  day?: { why: string; options: string[]; decides?: string };
  fields: (z.infer<typeof question> & { taskId: string; task: number })[];
};
export type Questions = z.infer<typeof clarification> | Details;

/** The human's side of the conversation. A new `date` corrects the day of the meeting.
 * `fallback` keeps the answers if the model can't be reached. */
export type Reply = {
  state: unknown; round: number; date: string; time?: string; fallback: Review;
  answers: { task: number; field: "owner" | "deadline" | "detail"; question: string; answer: string }[];
};

function review(request: RequestDraft, draft: z.infer<typeof result>, round: number): Review | Questions {
  const { text, projectId, fromHome } = request;
  const date = draft.referenceDate ?? request.date;
  const note: Note = { id: recordId(), title: draft.title, summary: draft.summary, text, date, time: (draft.referenceTime ?? request.time) || undefined, projectId, colour: "violet" };
  note.highlights = draft.highlights.filter(quote => text.includes(quote));
  note.insights = draft.insights?.filter(item => text.includes(item.excerpt));
  const checks: Record<string, string> = {};
  const reasons: Record<string, string> = {};
  const tasks = draft.tasks.map(({ title, date, time, owner, excerpt, check, timestamp, speaker, why }) => {
    if (!text.includes(excerpt)) throw new Error("invalid");
    const task = { ...newTask(projectId, date), time, title, owner, excerpt, timestamp, speaker, noteId: note.id };
    if (check) checks[task.id] = check;
    if (why) reasons[task.id] = why;
    return task;
  });
  const fields = draft.tasks.flatMap((item, i) =>
    item.ask.map(ask => ({ ...ask, task: i, taskId: tasks[i].id })));
  const { why, options, decides } = draft.meeting ?? {};
  const ready: Review = { kind: "review", note, tasks, checks, reasons, source: draft.mode === "extractive" ? "Extractive" : "Mira", suggestedProject: draft.project, fromHome,
    day: why, unchecked: draft.unchecked, state: draft.state, round };
  if (!draft.state || (!fields.length && !options)) return ready;
  return { type: "details", review: ready, people: draft.people, fields, state: draft.state, round, ...(why && options && { day: { why, options, decides } }) };
}

// The last finished reading, in memory only. Closing a review by accident and pressing Organise
// again would otherwise pay for the same answer twice.
let latest: { key: string; next: Review | Details } | undefined;
const keyOf = ({ text, date, time, reference, projectId }: RequestDraft) =>
  JSON.stringify([text, date, reference === "auto" ? "" : time, reference, projectId]);
const draftOf = (next: Review | Details) => "kind" in next ? next : next.review;

export function remember(request: RequestDraft, next?: Review | Questions) {
  latest = undefined;
  if (!next || "type" in next && next.type === "clarify") return;
  const { source, unchecked } = draftOf(next);
  // A draft the model couldn't finish deserves another try.
  if (source === "Mira" && !unchecked) latest = { key: keyOf(request), next };
}

/** The same note again, unchanged. Once saved, it is read afresh. */
export function recall(request: RequestDraft, notes: Note[]): Review | Details | undefined {
  if (request.reply || latest?.key !== keyOf(request)) return;
  const { next } = latest;
  const draft = draftOf(next);
  if (notes.some(n => n.id === draft.note.id)) return;
  const review = { ...draft, fromHome: request.fromHome };
  return "kind" in next ? review : { ...next, review };
}

export async function analyse(request: RequestDraft, signal: AbortSignal, onProgress: (value: Progress) => void, reply?: Reply): Promise<Review | Questions> {
  const response = await fetch(reply ? "/api/organise/resume" : "/api/organise", {
    method: "POST", headers: { "Content-Type": "application/json" }, signal,
    body: JSON.stringify(reply ? {
      note: { text: request.text, date: reply.date, time: reply.time || undefined, reference: "confirmed" },
      state: reply.state, answers: reply.answers, round: reply.round,
    } : { text: request.text, date: request.date, time: request.time || undefined, reference: request.reference }),
  });
  if (response.status === 429) throw new Error("busy");
  if (response.status === 413 || response.status === 422) throw new Error("input");
  if (!response.ok || !response.body) throw new Error("offline");
  for await (const line of events(response.body)) {
    const parsed = event.safeParse(line);
    if (!parsed.success) throw new Error("invalid");
    const message = parsed.data;
    if (message.type === "error") throw new Error(message.code);
    if (message.type === "clarify") return message;
    if (message.type === "result") return review(request, message.draft, (reply?.round ?? 0) + 1);
    onProgress(message);
  }
  throw new Error("interrupted");
}
