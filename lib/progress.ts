import type { Progress, Reply, RequestDraft } from "./analysis.ts";

/** The progress of an analysis. A step is only done once its result has arrived. */
export type Steps = {
  /** 0: day of the meeting, 1: reading, 2: action items, 3: checks. */
  current: number;
  /** Pieces of work the note mentions, including finished and rejected ones. */
  found: number;
  summary: string;
  /** Action items in the draft. */
  count: number;
  /** What the current step is doing, if it has no result to show yet. */
  doing: string;
};

export function begin(request: RequestDraft, reply?: Reply): Steps {
  const steps = { current: 0, found: 0, summary: "", count: 0, doing: "" };
  if (reply) return { ...steps, current: 3, doing: reply.answers.length ? "Rethinking the draft with your answers" : "Counting the deadlines from the new day" };
  // The day is settled if the reviewer confirmed it.
  return { ...steps, current: request.reference === "confirmed" ? 1 : 0 };
}

export function advance(steps: Steps, event: Progress): Steps {
  const step = (current: number, doing = "") => ({ ...steps, current, doing });
  switch (event.type) {
    case "reference": return step(Math.max(1, steps.current));
    case "reading": return { ...steps, found: event.found ?? steps.found };
    // Mira questions its reading once the whole note is read.
    case "thinking": return steps.current === 1 && steps.found ? step(2) : steps;
    case "actions": return { ...step(2), summary: event.summary, count: event.count };
    case "checking": return step(3);
    case "reconciling": return step(3, "Comparing the draft with the note");
    case "resolving": return step(3, "Checking the corrections again");
    case "applying": return steps;
    case "retry": return { current: 1, found: 0, summary: "", count: 0, doing: "The last answer was incomplete, so I’m reading it again" };
  }
}
