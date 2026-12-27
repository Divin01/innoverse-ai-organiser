// Probe the published routes without application secrets or a real guest cookie.
import assert from "node:assert/strict";

const origin = process.env.MIRA_TEST_ORIGIN || "https://innoverse-ai.divindaniel.com";
async function read(path) {
  const response = await fetch(new URL(path, origin), {
    redirect: "error", cache: "no-store", signal: AbortSignal.timeout(25000),
  });
  assert.equal(response.status, 200, path + " returned HTTP " + response.status);
  assert.match(response.headers.get("content-type") || "", /application\/json/);
  return response.json();
}

const status = await read("/api/status");
assert.equal(status.service, "mira-agent", "Check the backend project root in Vercel");
assert.equal(status.cloudAnalysis, true);
assert.equal(status.firestore, true);
// The status only says what is configured or has failed lately. This asks for real work.
const organised = await fetch(new URL("/api/organise", origin), {
  method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(65000),
  body: JSON.stringify({ text: "Sam: I'll book the room by Friday.", date: "2027-01-05", reference: "confirmed" }),
});
assert.equal(organised.status, 200);
const { draft } = JSON.parse((await organised.text()).trim().split("\n").at(-1));
assert.notEqual(draft?.mode, "extractive", "No AI model answered. Check the keys and credit of the Python project");
assert.deepEqual(draft.tasks.map(t => [t.owner, t.date]), [["Sam", "2027-01-08"]]);
const guest = await read("/api/workspace");
assert.ok(guest.revision === 0 && guest.data === null, "Expected a fresh guest workspace");
console.log("Verified Python service, a draft from a real model and guest Firestore read at", origin);
