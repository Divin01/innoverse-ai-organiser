# Mira build plan

The goal is to turn a rough note into work that can be checked, saved and found again. The [README](../README.md) covers setup, design and tests. The [requirements](REQUIREMENTS.md) map the brief to the app.

## Implementation and verification

| Step | Approach | Verification |
| --- | --- | --- |
| Capture | Build a Next.js composer with long-paste previews, PDF, DOCX and text imports, examples and a shared date and time picker. | Check an empty note and a note anchored to the last day of the year. |
| Analyse | Stream a structured draft from DeepSeek through FastAPI, with other models ready to take over. Keep progress inside the workspace and support cancellation. | Organise the five examples in the app. Check that cancelling preserves the text. Simulate failures of a model and expect a complete draft from the next one. |
| Check | Settle the day of the meeting first and ask if the note leaves it open. Let the model follow every piece of work to the last remark about it and question itself, then reread the note until the draft stops changing within a fixed time budget. Python counts calendar days and points out facts without overruling the model. Ask only what the note leaves open and send the answer back to the model. Retry a brief outage or malformed output once. | Cover missing commands, work without an owner, clipped quotations, ambiguous dates, recipients, invalid JSON and a note without actions. |
| Review | Show sources and important points. Support edits, removals, additions, project selection and pinning. | Inspect phone, landscape, tablet and desktop layouts. Check project suggestions, the read-only note view, edit and return. |
| Save | Commit the note and linked tasks together locally. Send what changed to Firestore, where each profile has its own projects, notes and tasks. | Seed examples once, save two notes, reload and recover the saved profile. Confirm that clearing persists. Test separate guests, edits from two tabs, stale writes and deletion. |
| Export | Render the reviewed draft or saved note to an A4 report in memory. | Inspect the downloaded pages and verify that the source text, owners, deadlines and completion states survive. |
| Retrieve | Use the same records for Today, My tasks, Notes, Calendar, projects and search. | Open the source through a task, click across a recent note card, and test the separate actions menu. |
| Ask Mira | Give the model a function for every action in the app, working on a draft copy. Show the full plan and save it through the active profile only after confirmation. Keep every conversation in Firestore, inside the profile it belongs to. | Follow a note citation. Confirm and undo a plan with several steps. Reject stale plans, typed approval of a deletion and instructions hidden in a note. Reopen a past chat, continue it and delete it. |
| Deploy | Host the Next.js root and the Python server as two Vercel projects. Expose a single custom domain to visitors. | Check the public app, service access controls and a real guest save and restore over HTTPS. |

## Evidence for the assessment

| Criterion | Demonstration |
| --- | --- |
| Problem solving | Set a historical note date, resolve a relative deadline and show how an ambiguous one is handled. |
| Creativity | Pin an important undated action to Today. Follow its source back to the decision that prompted it. |
| Use of AI | Compare the model’s suggested owners and quotes with the original. Explain how missed actions were identified and tested. |
| Communication | Explain the review step, guest cookie, saved records and the limits of automated extraction. |
| Working software | Start from a fresh browser, save two examples and reopen their tasks after reload. |

## Release checks

Run lint, type checking, unit and emulator tests and the production build. Organise the five examples again whenever the prompt, schema or model changes. Verify the custom domain and use a fresh guest for browser checks. Delete the test workspace after verification.

## Next priorities

1. Expand regression cases with corrections, multilingual deadlines and ambiguous speakers.
2. Add a portable export for moving work between devices.
3. Set a retention period for unused guest workspaces and chats, and add request limits per client.
