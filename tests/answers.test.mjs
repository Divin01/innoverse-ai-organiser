import assert from "node:assert/strict";
import test from "node:test";
import { recall, remember } from "../lib/analysis.ts";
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

test("answers go back to Mira in full, with skipped questions left blank", () => {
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

test("a corrected meeting day goes along with the answers and drops the old time", () => {
  const timed = { ...prompt, review: { ...prompt.review, note: { date: "2027-01-08", time: "09:00" } } };
  assert.deepEqual([answerQuestions(timed, {}).date, answerQuestions(timed, {}).time], ["2027-01-08", "09:00"]);
  const reply = answerQuestions(timed, {}, "2027-01-07");
  assert.deepEqual([reply.date, reply.time], ["2027-01-07", undefined]);
  // The untouched draft still says which day its deadlines count from.
  assert.equal(reply.fallback.note.date, "2027-01-08");
});

test("the fallback draft keeps every answer if Mira can’t be reached", () => {
  const { tasks, checks } = answerQuestions(prompt, { 0: "2027-01-14", 1: "The short deck" }).fallback;
  assert.equal(tasks[0].date, "2027-01-14");
  assert.equal(checks.demo, undefined);
  assert.equal(checks.slides, "Your answer: The short deck");
  assert.equal(tasks[2].owner, "");
  assert.equal(checks.room, "Who?");
  assert.equal(prompt.review.tasks[0].date, "", "the original draft is untouched");
});

test("the same note is not read twice until something changes or it is saved", () => {
  const request = { kind: "organise", text: "Sam books the room.", date: "2027-01-08", time: "09:00", reference: "auto", projectId: "", fromHome: false };
  const review = { ...prompt.review, note: { ...prompt.review.note, id: "n1" } };
  const questions = { ...prompt, review };
  remember(request, questions);
  // Only the clock moved on. Where the person started from does not change the answer either.
  const again = recall({ ...request, time: "09:05", fromHome: true }, []);
  assert.deepEqual(again.fields, prompt.fields);
  assert.equal(again.review.fromHome, true);
  for (const change of [{ text: "Sam books it." }, { date: "2027-01-09" }, { projectId: "p" }, { reference: "selected" }, { reply: {} }])
    assert.equal(recall({ ...request, ...change }, []), undefined);
  // A chosen meeting time is part of the note.
  const timed = { ...request, reference: "selected" };
  remember(timed, review);
  assert.equal(recall(timed, []).note.id, "n1");
  assert.equal(recall({ ...timed, time: "10:00" }, []), undefined);
  assert.equal(recall(timed, [{ id: "n1" }]), undefined);
  // Drafts made without the model, or not checked by it, always get another try.
  for (const next of [{ ...review, source: "Extractive" }, { ...review, unchecked: true }, { type: "clarify", dates: [], excerpt: "" }, undefined]) {
    remember(timed, review);
    remember(timed, next);
    assert.equal(recall(timed, []), undefined);
  }
});
