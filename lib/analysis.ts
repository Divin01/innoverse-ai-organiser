import { z } from "zod";
import { newTask, recordId, type Editor, type Note } from "./organiser";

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
const item = z.object({
  ask: z.array(question).max(3).default([]),
  why: z.string().max(400).optional(),
  title: z.string().trim().min(1).max(300),
  excerpt: z.string().min(1).max(900),
  speaker: z.string().max(80).optional(), timestamp: z.string().max(12).optional(),
  owner: z.string().max(80),
  date: z.union([z.iso.date(), z.literal("")]),
  time: z.iso.time({ precision: -1 }).optional(),
  check: z.string().max(240),
});
const result = z.object({
  referenceDate: day.optional(), referenceTime: clock.optional(),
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
  fields: (z.infer<typeof question> & { taskId: string; task: number })[];
};
export type Questions = z.infer<typeof clarification> | Details;

/** The human's side of the conversation. `fallback` keeps the answers if the model can't be reached. */
export type Reply = {
  state: unknown; round: number; date: string; time?: string; fallback: Review;
  answers: { task: number; field: "owner" | "deadline" | "detail"; question: string; answer: string }[];
};

export function answerQuestions(prompt: Details, answers: Record<number, string>): Reply {
  // Bind each correction to its verified source and task id, never to a similar title.
  const checks = { ...prompt.review.checks };
  const tasks = prompt.review.tasks.map(task => {
    const patch = { ...task };
    prompt.fields.forEach(({ taskId, field }, i) => {
      const answer = answers[i]?.trim();
      if (task.id !== taskId || !answer) return;
      if (field === "owner") patch.owner = answer;
      if (field === "deadline") patch.date = answer;
      if (field === "detail") checks[task.id] = ("Your answer: " + answer).slice(0, 240);
    });
    const answered = prompt.fields.every(({ taskId, field }, i) => taskId !== task.id || (field !== "detail" && answers[i]?.trim()));
    if (answered && (patch.owner !== task.owner || patch.date !== task.date)) delete checks[task.id];
    return patch;
  });
  return {
    state: prompt.state, round: prompt.round, date: prompt.review.note.date, time: prompt.review.note.time,
    fallback: { ...prompt.review, tasks, checks },
    answers: prompt.fields.map(({ task, field, question }, i) => ({ task, field, question, answer: answers[i]?.trim() ?? "" })),
  };
}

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
  const ready: Review = { kind: "review", note, tasks, checks, reasons, source: draft.mode === "extractive" ? "Extractive" : "Mira", suggestedProject: draft.project, fromHome };
  return fields.length && draft.state ? { type: "details", review: ready, people: draft.people, fields, state: draft.state, round } : ready;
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
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("interrupted");
      buffer += value;
      if (buffer.length > 512000) throw new Error("invalid");
      const lines = buffer.split("\n");
      buffer = lines.pop()!;
      for (const line of lines) {
        if (!line.trim()) continue;
        const parsed = event.safeParse(JSON.parse(line));
        if (!parsed.success) throw new Error("invalid");
        const message = parsed.data;
        if (message.type === "error") throw new Error(message.code);
        if (message.type === "clarify") return message;
        if (message.type === "result") return review(request, message.draft, (reply?.round ?? 0) + 1);
        onProgress(message);
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
