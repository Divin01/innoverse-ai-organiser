import type { Details, Reply } from "./analysis";

/** `date` is the day of the meeting, which may differ from the one the draft counts from. */
export function answerQuestions(prompt: Details, answers: Record<number, string>, date = prompt.review.note.date): Reply {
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
    state: prompt.state, round: prompt.round, date, time: date === prompt.review.note.date ? prompt.review.note.time : undefined,
    fallback: { ...prompt.review, tasks, checks },
    answers: prompt.fields.map(({ task, field, question }, i) => ({ task, field, question, answer: answers[i]?.trim() ?? "" })),
  };
}
