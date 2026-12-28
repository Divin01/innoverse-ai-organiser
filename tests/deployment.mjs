// Probe the published routes without application secrets, as a guest of its own.
// The model costs a little credit. --no-ai leaves it out.
import assert from "node:assert/strict";

const origin = process.env.MIRA_TEST_ORIGIN || "https://innoverse-ai.divindaniel.com";
let cookie = "";
async function read(path, method = "GET", body) {
  const response = await fetch(new URL(path, origin), {
    method, body: body && JSON.stringify(body), headers: { "Content-Type": "application/json", cookie },
    redirect: "error", cache: "no-store", signal: AbortSignal.timeout(25000),
  });
  assert.equal(response.status, 200, method + " " + path + " returned HTTP " + response.status);
  assert.match(response.headers.get("content-type") || "", /application\/json/);
  cookie ||= response.headers.get("set-cookie")?.split(";")[0] ?? "";
  return response.json();
}

const status = await read("/api/status");
assert.equal(status.service, "mira-agent", "Check the backend project root in Vercel");
assert.equal(status.cloudAnalysis, true);
assert.equal(status.firestore, true);
// The status only says what is configured or has failed lately. The rest asks for real work.
if (!process.argv.includes("--no-ai")) {
  const organised = await fetch(new URL("/api/organise", origin), {
    method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(65000),
    body: JSON.stringify({ text: "Sam: I'll book the room by Friday.", date: "2027-01-05", reference: "confirmed" }),
  });
  assert.equal(organised.status, 200);
  const { draft } = JSON.parse((await organised.text()).trim().split("\n").at(-1));
  assert.notEqual(draft?.mode, "extractive", "No AI model answered. Check the keys and credit of the Python project");
  assert.deepEqual(draft.tasks.map(t => [t.owner, t.date]), [["Sam", "2027-01-08"]]);
  console.log("ok  a real model organised a note");
}
const guest = await read("/api/workspace");
assert.ok(guest.enabled && guest.revision === 0 && guest.data === null, "Expected a fresh guest workspace");
const save = (revision, data) => read("/api/workspace", "PUT", { revision, save: crypto.randomUUID(), data });
const { revision } = await save(0, { name: "Deployment check", dark: false, tasks: [{ id: "check", title: "Check the deployment" }], order: { tasks: ["check"] } });
const at = "2026-01-01T09:00:00Z", [first, second] = ["aaaaaa", "bbbbbb"].map(end => "20260101-090000000-" + end);
for (const id of [first, second]) await read("/api/workspace/chats/" + id, "PUT", { title: "Chat " + id, created: at, total: 1, messages: { [id]: { at, question: "Are chats kept?", answer: "Yes." } } });
assert.equal((await read("/api/workspace")).data.tasks[0].title, "Check the deployment");
const { chats } = await read("/api/workspace/chats");
assert.deepEqual(chats.map(chat => chat.id), [second, first], "The chat used last comes first");
assert.deepEqual((await read("/api/workspace/chats?before=" + chats[0].updated)).chats.map(chat => chat.id), [first]);
assert.equal((await read("/api/workspace/chats/" + first)).messages[0].question, "Are chats kept?");
console.log("ok  Firestore kept a task and two chats");
await read("/api/workspace/chats/" + second, "DELETE");
assert.equal((await read("/api/workspace/chats")).chats.length, 1);
// Removing the profile takes its last chat along, so nothing of this check stays behind.
await save(revision, null);
assert.equal((await read("/api/workspace")).data, null);
assert.deepEqual((await read("/api/workspace/chats")).chats, []);
console.log("ok  and removed all of it again");
console.log("Verified", origin);
