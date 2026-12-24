# Mira · Innoverse AI Organiser

Paste meeting notes, a voice-note transcript or a rough list. Mira creates a short summary and editable tasks, each with a quotation from the original note. Check the suggested names and dates, then save the note and its actions together. No account is required.

![Mira showing the note composer, today's tasks and recent notes](docs/mira-production-desktop.png)

[Mobile](docs/mira-production-mobile.png) · [Analysis screen](docs/mira-analysis.png) · [Review screen](docs/mira-review.png) · [Requirements](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

## Run locally

Tested with Node.js 22.14, npm and Python 3.13. Use a [Gemini API key from AI Studio](https://aistudio.google.com/apikey). Firestore is optional.

**Windows PowerShell** — run from the repository root.

```powershell
npm ci
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

**macOS or Linux**

```sh
npm ci
python3.13 -m venv .venv
.venv/bin/python -m pip install -r server/requirements-dev.txt
test -f .env.local || cp .env.example .env.local
```

Set `GEMINI_API_KEY` in the root `.env.local` file. Keep that file private. Start both services with **`npm run dev`**, then open [localhost:3000](http://localhost:3000). The launcher finds the project’s Python environment. Restart after changing server settings.

With no key, Organise offers an explicit **Use local rules** option. That path only matches a small set of phrases. A Gemini key is required to evaluate AI output.

## Try the workflow

1. Choose **Try an example → Design review**. The paperclip also accepts small plain text and Markdown files. Set the note date beside it to **31 December 2026** to try a year boundary.
2. Choose **Organise** or press **Ctrl / Cmd + Enter**. Progress follows the server response, including the summary and incoming action count. Cancel returns to the original text.
3. Compare each suggestion with the quotation underneath. Change the project, edit a task, remove one or flag it for Today. Nothing enters the organiser until **Save note**.
4. Open **My tasks** to see actions from all saved notes, including those with no date. A task links to its source note and the note links back to its tasks. Dated tasks also appear in **Calendar**. Today combines overdue, due-today and pinned work, plus tasks completed today.
5. Try another example. **Settings** lets you clear the example records, change your display name and switch themes. Press **Ctrl / Cmd + K** to search.

![Reviewing a generated note and its evidence before saving](docs/mira-review.png)

## How the agent works

- Next.js serves the UI and forwards bounded requests to a private FastAPI service. Only the current note and its date are submitted for analysis. Use synthetic examples when evaluating the app.
- [The Python agent](server/agent.py) uses the official Google Gen AI SDK, [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) and the [Interactions API](https://aistudio.google.com/docs/interactions-overview) with `store=False`. The task needs fast summarisation and extraction. It requires no web search, chat history or external actions.
- [Structured output](https://aistudio.google.com/docs/structured-output) supplies a title, summary and actions with literal source excerpts and timing phrases. [Streaming](https://aistudio.google.com/docs/streaming) provides progress. Partial results are never saved. Pydantic validates the completed response. A malformed draft or unmatched quotation triggers one correction attempt.
- [Validation](server/extraction.py) checks each quotation against the original, clears unsupported owners, and resolves supported English date phrases from the chosen day. Unknown dates stay empty. Ambiguous timing is flagged for review. The browser checks the response again and creates the IDs linking each new task to its note.
- The agent cannot change the workspace. A person reviews the result first. A matching quote establishes where a suggestion came from, but a model can still miss an action or misunderstand who is responsible.

## Storage and operation

The browser keeps the working copy. **Settings → Enable backup** appears when Firestore is configured. A backup contains the whole workspace. Each browser has a random HttpOnly cookie that the private service uses to locate and encrypt its snapshot. Firestore transactions check the previous revision, so stale writes are rejected. Conflicting copies require a choice in Settings. You can delete the cloud copy there.

Cloud access depends on retaining the cookie. Clearing all site data removes the local copy and the means to recover the backup. There is no account recovery or cross-device sync. The current encrypted snapshot design limits the unencrypted workspace to 700 KB for backup. Local editing remains available after a backup failure.

For Firestore, configure [Application Default Credentials](https://cloud.google.com/docs/authentication/provide-credentials-adc) and set `FIRESTORE_PROJECT_ID` in `.env.local`. Use a server identity with permission to read and write the intended database. Keep any credential file outside the repository. The browser needs no Firebase credentials. Keep direct browser access to `mira_workspaces` denied. See [Firestore server access](https://firebase.google.com/docs/firestore/security/overview) and [transactions](https://firebase.google.com/docs/firestore/manage-data/transactions). Analysis progress already travels on the response stream, so a second database is unnecessary.

For a production build, run `npm run build` and `npm start`. Run the private worker separately with `.venv/bin/python -m uvicorn server.main:app --host 127.0.0.1 --port 8010` or the Windows interpreter above. With an activated environment, `npm run api` runs the same worker. Set `MIRA_SERVER_URL` if using a different private origin. Before exposing the service publicly, configure HTTPS, per-client quotas at the gateway, provider spending limits and a backup retention policy. The service currently has a per-process analysis limit and a concurrency cap.

## Testing and samples

Run `npm run lint`, `npm run typecheck`, `npm test` and `.venv/bin/python -m pytest server -q` (Windows uses `.\.venv\Scripts\python.exe`). The Python suite covers validation, calendar boundaries, evidence, streamed responses, retries and error handling. The [Firestore test](server/test_storage.py) runs only with a local Firestore emulator and `FIRESTORE_EMULATOR_HOST` set to a loopback address such as `127.0.0.1:8087`. It checks guest isolation, encrypted storage, concurrent changes, size limits and deletion.

With both services running, **`npm run test:live`** sends the [three synthetic samples](lib/organiser.ts) through the app to Gemini. It uses API quota. These were the observed results on 24 December 2026 with a fixed note date of 31 December 2026. Wording can vary.

| Sample | Actions | Observed result |
| --- | ---: | --- |
| Design review | 3 | Amina’s task was due 1 January 2027. Sending the prototype was due 31 December. Schedule confirmation had no deadline. |
| Voice-note transcript | 2 | Analytics was due 1 January. The recap was undated. Leo remained a recipient. |
| Project catch-up | 2 | Both tasks remained unassigned and undated. “Next week” was flagged. The tentative colour change produced no task. |

The production build was exercised in Chromium from 320 px through desktop, including landscape. Checks covered review, saved edits, source links, projects, calendar and reload. Chromium and WebKit checks also covered cancellation, invalid evidence, retry and zero actions. Firestore backup was exercised against the emulator.

## AI assistance and a correction

Codex helped interpret the brief, review earlier interfaces, implement the Next.js and Python code, and run browser and model tests. Gemini performs note analysis at runtime.

In an early live run, Gemini returned only Amina’s task for the design review. Its summary mentioned the prototype and testing schedule, yet both commands were missing from the action list. The instructions now include a worked example of commands without named owners and ask the model to check every bullet. The rerun returned all three actions. The [live check](tests/live.mjs) tests the count, owners, dates and source excerpts to catch a recurrence.

Future improvements include a larger evaluation set with corrections and multilingual deadlines, undo during review, and portable exports for users who want to move devices.
