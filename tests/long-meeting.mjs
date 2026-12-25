// Opt in with node tests/long-meeting.mjs. Sends only synthetic dialogue.
import assert from "node:assert/strict";

const fragments = [
  'We talked about the old plans, and spent most of that week comparing what attendees said. The old charts and opening slides were already ready. This was background for the conversation, with a little bit of interruption and a lot of calls to check if we could hear.',
  'No new commitments from last week. Maybe we could use a different visual style, um perhaps later. Most of us liked the current design and considered those examples on the old sign-up form. Do you see the results from the earlier tests on the right of my screen?',
];
const speakers = ["David King", "Zanele Ngoma", "Unknown Speaker"];
const lines = Array.from({ length: 132 }, (_, i) => {
  const minute = Math.floor(i / 3) + 10;
  const second = String(i % 3 * 20).padStart(2, "0");
  return `${minute}:${second} - ${speakers[i % 3]}\n${fragments[i % 2]}`;
});

lines[0] = '10:00 - David King\nProject: Maple. Important: we want 80 library members, 20 per branch. I will draft the event invitation by Friday and send the venue map to Zanele.';
lines[61] = '30:20 - Zanele Ngoma\nActually, David, no rush on the invitation. We still need to confirm its deadline. I will confirm the venue tomorrow.';
lines[87] = '39:00 - David King\nWe agreed to keep the budget below R3500. Zanele, could you check the parking permit?';
lines[89] = '39:40 - Zanele Ngoma\nYes, I will check the parking permit next week.';
lines[126] = '52:00 - David King\nI will send a copy of the signed contract to Zanele and share the registration link with all the branches.';
lines[129] = '53:00 - Unidentified Speaker\nI will book the van.';
lines[131] = '53:40 - Zanele Ngoma\nThe welcome kits were posted already. Could someone check wheelchair access?';

const text = lines.join("\n\n");
const now = Date.now();
const origin = process.env.MIRA_TEST_ORIGIN || "http://localhost:3000";
const res = await fetch(new URL("/api/organise", origin), {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ text, date: "2026-12-31" }),
});
assert.ok(res.ok, "Unexpected HTTP status " + res.status);
const events = (await res.text()).trim().split("\n").map(line => JSON.parse(line));
const { draft, code } = events.at(-1);
assert.ok(draft, code);
assert.notEqual(draft.mode, "extractive");
assert.equal(draft.project, "Maple");
assert.ok(events.some(e => e.type === "reconciling"));
const includes = (pattern, owner) => draft.tasks.find(t => pattern.test(t.title) && t.owner === owner);
const invitation = includes(/invitation/i, "David King");
assert.ok(invitation && !invitation.date && invitation.check);
assert.ok(includes(/venue map/i, "David King"));
assert.equal(includes(/confirm.*venue/i, "Zanele Ngoma")?.date, "2027-01-01");
assert.ok(includes(/parking/i, "Zanele Ngoma"));
assert.ok(includes(/contract/i, "David King"));
assert.ok(includes(/registration/i, "David King"));
assert.ok(includes(/van/i, ""));
assert.ok(includes(/access/i, ""));
assert.ok(draft.tasks.every(t => text.includes(t.excerpt)));
assert.ok(draft.insights.every(i => text.includes(i.excerpt)));
console.log(text.length, "characters", draft.tasks.length, "tasks", Date.now() - now, "ms");
