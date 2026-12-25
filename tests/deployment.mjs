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
const guest = await read("/api/workspace");
assert.ok(guest.revision === 0 && guest.data === null, "Expected a fresh guest workspace");
console.log("Verified Python service, analysis configuration and guest Firestore read at", origin);
