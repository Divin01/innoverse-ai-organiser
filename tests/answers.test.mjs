import assert from "node:assert/strict";
import test from "node:test";
import { answerQuestions } from "../lib/answers.ts";

const task = (id, owner = "", date = "") => ({ id, title: id, owner, date, projectId: "", pinned: false, completed: "", excerpt: id });
const prompt = {
  type: "details", round: 1, people: ["Sam"], state: { opaque: true },
  review: {
    kind: "review", source: "Mira", fromHome: true, note: { date: "2027-01-08", time: undefined },
    tasks: [task("demo", "Sam"), task("slides", "Priya"), task("room")],
    checks: { demo: "The weekday and date don’t match.", slides: "Check this.", room: "Who?" },
  },
  fields: [
    { taskId: "demo", task: 0, field: "deadline", question: "Which day?", why: "", options: [] },
    { taskId: "slides", task: 1, field: "detail", question: "Which slides?", why: "", options: [] },
    { taskId: "room", task: 2, field: "owner", question: "Who books it?", why: "", options: [] },
  ],
};

test("all answers are sent, with skipped questions left blank", () => {
  const reply = answerQuestions(prompt, { 0: "2027-01-14", 1: "  The short deck " });
  assert.deepEqual(reply.answers, [
    { task: 0, field: "deadline", question: "Which day?", answer: "2027-01-14" },
    { task: 1, field: "detail", question: "Which slides?", answer: "The short deck" },
    { task: 2, field: "owner", question: "Who books it?", answer: "" },
  ]);
  assert.equal(reply.state, prompt.state);
  assert.equal(reply.round, 1);
  assert.equal(reply.date, "2027-01-08");
});

test("the answers keep the day and time of the draft", () => {
  const timed = { ...prompt, review: { ...prompt.review, note: { date: "2027-01-08", time: "09:00" } } };
  const { date, time } = answerQuestions(timed, {});
  assert.deepEqual([date, time], ["2027-01-08", "09:00"]);
});

test("the fallback draft contains every answer", () => {
  const { tasks, checks } = answerQuestions(prompt, { 0: "2027-01-14", 1: "The short deck" }).fallback;
  assert.equal(tasks[0].date, "2027-01-14");
  assert.equal(checks.demo, undefined);
  assert.equal(checks.slides, "Your answer: The short deck");
  assert.equal(tasks[2].owner, "");
  assert.equal(checks.room, "Who?");
  assert.equal(prompt.review.tasks[0].date, "", "the original draft is unchanged");
});
