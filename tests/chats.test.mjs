import assert from "node:assert/strict";
import test from "node:test";
import { byDay, chatKey, listChats, moment, readChat, recorder } from "../lib/chats.ts";

const say = (id, question, extra) => ({ id, at: "2026-12-28T09:00:00Z", page: "Notes", question, answer: "Ready.", status: "", local: false, items: [], changes: [], files: [], ...extra });
const wait = ms => new Promise(done => setTimeout(done, ms));

/** Answers each save when the test says so. */
function server(t) {
  const calls = [];
  t.mock.method(globalThis, "fetch", (url, init) => new Promise((done, fail) => {
    calls.push({ url, ...init, body: init.body && JSON.parse(init.body), ok: () => done(Response.json({})), lose: () => fail(new TypeError("offline")) });
  }));
  return calls;
}

test("names sort by age and read as a time", () => {
  const early = chatKey(new Date("2026-12-28T09:05:11.123Z")), late = chatKey(new Date("2026-12-28T14:05:11.004Z"));
  assert.match(early, /^20261228-090511123-[0-9a-f]{6}$/);
  assert.ok(early < late);
  assert.equal(moment(new Date("2026-12-28T09:05:11.123Z")), "2026-12-28T09:05:11Z");
});

test("a conversation is saved in order, one request at a time", async t => {
  const calls = server(t);
  const book = recorder("");
  const first = say("a", "Organise this for me please:\nSecond line", { status: "waiting", choices: ["Only on the open page"] });
  const saved = book.keep([first]);
  await wait(5);
  // The person confirms and asks on while the first save is still under way.
  void book.keep([{ ...first, status: "applied" }]);
  void book.keep([{ ...first, status: "applied" }, say("b", "And now?")]);
  await wait(5);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/workspace/chats/a");
  assert.deepEqual([calls[0].method, calls[0].body.title, calls[0].body.created, calls[0].body.total], ["PUT", "Organise this for me please:", "2026-12-28T09:00:00Z", 1]);
  assert.deepEqual([calls[0].body.messages.a.status, calls[0].body.messages.a.id, calls[0].body.messages.a.choices], ["waiting", undefined, undefined]);
  calls[0].ok();
  await wait(5);
  assert.equal(calls.length, 2);
  assert.deepEqual(Object.keys(calls[1].body.messages), ["a", "b"]);
  assert.deepEqual([calls[1].body.messages.a.status, calls[1].body.total], ["applied", 2]);
  calls[1].ok();
  await saved;
  await book.keep([{ ...first, status: "applied" }, say("b", "And now?")]);
  assert.equal(calls.length, 2, "nothing new, nothing sent");
});

test("nothing is lost while Firebase is out of reach", async t => {
  const calls = server(t);
  const book = recorder("");
  const lost = book.keep([say("a", "First")]);
  await wait(5);
  calls[0].lose();
  await assert.rejects(lost, TypeError);
  // Meanwhile a new chat was started. The next save brings the one before it as well.
  const again = book.keep([say("b", "Second")]);
  await wait(5);
  calls[1].ok();
  await wait(5);
  calls[2].ok();
  await again;
  assert.deepEqual(calls.map(call => call.url.split("/").at(-1)), ["a", "a", "b"]);
});

test("an opened chat goes on under its own name", async t => {
  const calls = server(t);
  const past = [say("a", "First"), say("b", "Second")];
  const book = recorder("c".repeat(32));
  book.known(past);
  const going = book.keep([...past, say("c", "Third")]);
  await wait(5);
  assert.equal(calls[0].url, "/api/workspace/chats/a");
  assert.deepEqual(Object.keys(calls[0].body.messages), ["c"]);
  assert.deepEqual([calls[0].body.title, calls[0].body.total], ["First", 3]);
  assert.equal(calls[0].headers.get("x-mira-profile"), "c".repeat(32));
  calls[0].ok();
  await going;
});

test("a deleted chat never comes back", async t => {
  const calls = server(t);
  const book = recorder("");
  void book.keep([say("a", "First")]);
  const gone = book.forget("a");
  await wait(5);
  // The deletion waits for the save before it.
  assert.deepEqual(calls.map(call => call.method), ["PUT"]);
  calls[0].ok();
  await wait(5);
  assert.deepEqual([calls[1].method, calls[1].url], ["DELETE", "/api/workspace/chats/a"]);
  const late = book.keep([say("a", "First", { status: "applied" })]);
  calls[1].ok();
  await gone;
  await late;
  assert.equal(calls.length, 2);

  // After deleting everything, a conversation that goes on is saved again as a whole.
  const all = book.forget();
  await wait(5);
  assert.equal(calls[2].url, "/api/workspace/chats");
  calls[2].ok();
  await all;
  const rest = book.keep([say("a", "First", { status: "applied" })]);
  await wait(5);
  assert.deepEqual(Object.keys(calls[3].body.messages), ["a"]);
  calls[3].ok();
  await rest;
});

test("a very long conversation goes out in parts", async t => {
  const sizes = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    sizes.push([Object.keys(JSON.parse(init.body).messages).length, init.body.length]);
    return Response.json({});
  });
  await recorder("").keep(Array.from({ length: 130 }, (_, i) => say("m" + i, "Short question")));
  await recorder("").keep(Array.from({ length: 20 }, (_, i) => say("m" + i, "x".repeat(20000))));
  assert.deepEqual(sizes.map(([messages]) => messages), [100, 30, 7, 7, 6]);
  assert.ok(sizes.every(([, length]) => length < 200000));
});

test("the list keeps its order, is grouped by day and goes on where it ended", async t => {
  const calls = [];
  const chat = (id, updated) => ({ id, title: "Chat " + id, created: updated, updated, total: 1 });
  // Local noon, so the test reads the same in every time zone.
  const at = day => new Date(2026, 11, day, 12).toISOString();
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push([init.method ?? "GET", url]);
    if (url.endsWith("/a")) return Response.json({ messages: [say("a", "First")] });
    return Response.json({ more: true, chats: [chat("b", at(28)), chat("d", at(28)), chat("c", at(27)), chat("a", at(20))] });
  });
  const { chats, more } = await listChats("", "2026-12-28T09:00:00.123456Z");
  assert.ok(more);
  assert.deepEqual(byDay(chats, "2026-12-28").map(([day, rows]) => [day, rows.map(r => r.id)]), [["Today", ["b", "d"]], ["Yesterday", ["c"]], ["20 Dec", ["a"]]]);
  assert.equal((await readChat("", "a"))[0].question, "First");
  assert.deepEqual(calls, [["GET", "/api/workspace/chats?before=2026-12-28T09:00:00.123456Z"], ["GET", "/api/workspace/chats/a"]]);
});
