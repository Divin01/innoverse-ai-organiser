# Mira · Innoverse AI Organiser

**[Open Mira](https://innoverse-ai.divindaniel.com)** · [Run locally](#run-locally) · [Test results](#testing-and-samples) · [Requirements](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

Mira turns rough meeting notes and voice-note transcripts into a short summary, key decisions and editable tasks. Each suggested task shows the words it came from. Save two notes and you can track their actions together, then open any task’s source when you need context.

## Try it without an account

1. On **Home**, choose **Try an example → Launch handover**. Use the calendar beside the paperclip to set the note date to **31 December 2026**. This makes the example reproducible across the new year.
2. Choose **Organise** or press **Ctrl / Cmd + Enter**. The sidebar stays available while Mira analyses the note. You can cancel without losing the text.
3. Check the owners, quotes and dates. Thabo owns the login fix and Sarah owns the client deck. Both are due on 1 January 2027. The venue request says “next week”, so Mira asks you to check it. The launch hold belongs in **Key points**.
4. Pin the venue request to **Today** and choose **Save note**. Repeat with **Design review**. Open **My tasks** to see both sets of actions, mark one complete and switch to **Done**. Reload to check that the change persisted.
5. Open a recent note from anywhere on its card, follow the links between notes and tasks, or browse dated actions in **Calendar**. Press **Ctrl / Cmd + K** to search.

**For a meeting with several speakers**, choose **Team transcript**. If there’s no meeting date, answer the date question or skip it to use the displayed day. An unnamed speaker’s commitment may prompt a short follow-up. Pick a person, type a name or skip it. No data is added to the task list until you choose **Save note**. Look at the speaker and timestamp beside each quote. Expand a decision or open question to see its source. Use **Create** to accept the suggested Cedar project, change its name if needed, or dismiss the suggestion. A new project, its note and the actions are saved together. Repeat the example to see **Link** for the existing project.

Mira shows local time in 24-hour format. The calendar beside the paperclip lets you set a note’s date and time or switch back to **Use now**. Try **Design review** to see a timed deadline alongside a date-only task. A time such as “14:30” without a day needs a date before saving. Day-only tasks stay open through the end of that day. Timed tasks become overdue after the due minute, and checking off a task records the completion time. Existing dates keep their original precision. Times stay on the local clock as entered when you move between time zones.

New guests start with three example projects, three notes and seven tasks. The dates are set once. In **Settings**, **Clear workspace** removes all notes, tasks and projects after confirmation, including your own work. The workspace stays empty until you add something or choose **Restore example workspace**. Existing workspaces can add the examples from Settings without losing their work.

Use synthetic notes on the public demo. Organise sends the current note, date and time to an external model. The live app backs up saved work to Firestore.

![Home with the three example projects, their notes and tasks](docs/mira-production-desktop.png)

[Mobile view](docs/mira-production-mobile.png) · [Analysis in progress](docs/mira-analysis.png) · [Draft review](docs/mira-review.png) · [Reading a saved note](docs/mira-saved-note.png)

## How the agent works

- **Capture.** Paste text or attach a small `.txt` or `.md` file. Next.js forwards the current note, reference date and time to [FastAPI](server/mira/api.py) over a same-origin route. The maximum note length is 50,000 characters.
- **Set the meeting date.** [Reference handling](server/mira/reference.py) distinguishes a date in a meeting heading from a task deadline or launch milestone. A date in the heading takes precedence over the device clock. A manually selected date that conflicts with the heading, or a meeting with relative deadlines and no date, prompts one question. The stream closes while the user decides. The browser resumes analysis with the original text and confirmed date. Waiting never ties up an inference request.
- **Find candidate actions.** A [small English classifier](server/mira/intent.py) scores individual clauses using wording, speaker context and signals such as completed work or speculation. It was [trained on synthetic sentences](server/train_intent.py) using logistic regression. Its predictions help direct the second pass to possible omissions. Rebuild its weights with `python -m server.train_intent`. The model uses no guest notes for training.
- **Extract.** The [Python agent](server/mira/agent.py) uses the Google Gen AI SDK. By default, short notes use Gemini 3.5 Flash-Lite. Multi-speaker meetings and long notes use Gemini 3.8 Flash for extraction and audit, then [Gemini Helium](https://aistudio.google.com/docs/models/gemini-helium) for the final review. The [Interactions API](https://aistudio.google.com/docs/interactions-overview) runs with `store=False`. [Structured output](https://aistudio.google.com/docs/structured-output) gives each task a title, optional owner, deadline phrase and verbatim excerpt. The response stream drives the progress display.
- **Review.** A second structured Gemini request compares the draft with the original. It can correct or remove tasks, recover omissions and highlight up to three decisions or risks. A malformed result or invalid task quotation triggers one retry.
- **Reconcile meetings.** Two or more detected speaker turns or 3,500 characters trigger a third pass over the original and the revised task list. It checks for later handovers, changed priorities, omitted deliverables, decisions, risks and open questions. The [speaker parser](server/mira/meeting.py) uses the exact quote’s location to distinguish “I’ll do it” from a request addressed to someone else. An ambiguous name or unidentifiable speaker can stay unassigned. Timecodes locate evidence, while the note date anchors deadlines.
- **Verify.** [Python checks](server/mira/extraction.py) validate quotations, remove unsupported owners, catch duplicates and look for overlooked direct requests. Recovered commands are flagged for review. [Calendar code](server/mira/timing.py) resolves supported English timing phrases against the note date and time, including explicit clocks and relative durations such as “in two hours”. A bare weekday includes the same day. “By Friday” includes Friday. “Before Friday” uses Thursday as the last full calendar day. A month and day without a year use their next occurrence on or after the reference day. A qualifying weekday must agree with a relative date. “Afternoon” stays in the source quotation without a fabricated hour.
- **Ask only where needed.** After verification, the [clarification card](components/clarification.tsx) shows up to two unresolved names or deadlines with direct quotes. An explicitly unassigned task stays unassigned. Human answers apply to the specific task ID in the browser, without rewriting the transcript or sending the chosen names for another model pass. Skipped fields remain editable in review.
- **Save.** The [browser](lib/analysis.ts) validates the response. The user can edit tasks, title, summary and project before saving. The original is preserved. Project matching happens in the browser, so the cloud model never needs the existing project list. Only **Save note** adds the note and its tasks to the workspace together. A note with zero tasks is valid. AI can still miss context, which is why the original text stays available.

Saved notes open in reading mode. Choose **Edit** to update a note. **Save changes** returns to the reading view and retains the linked actions.

![A reviewed transcript with speaker evidence and a suggested project](docs/mira-review.png)

## Tracking and storage

Each task extracted from a note carries its `noteId`. Projects, Calendar and the task list use the same records. **Due** shows overdue work and work due today. **Open** includes future and undated work. **Today** also includes pinned work and tasks completed today, using the device’s calendar day. **Done** lets you review completed work and reopen it.

The browser keeps a local working copy. New workspaces on the hosted app automatically back up to Firestore. Existing local workspaces can opt in under **Settings**. A random HttpOnly cookie identifies each guest. The [Python service](server/mira/storage.py) encrypts the workspace as one snapshot and uses a [Firestore transaction](https://firebase.google.com/docs/firestore/manage-data/transactions) to reject stale updates. This keeps a note and all its tasks together in one write. Conflicts require choosing a copy in Settings. Analysis progress already streams over HTTP, so the app uses only one database.

**Limits.** Keep the guest cookie to recover a backup in this browser. Clearing all site data loses both the local copy and access to the backup. There is no account recovery or cross-device sync. Settings lets you turn off and delete the cloud copy. The backup limit is 700 KB before encryption. If a write fails, local editing can continue.

## Run locally

Tested with Node.js 22.14, npm and Python 3.13. Use a [Gemini API key from AI Studio](https://aistudio.google.com/apikey). Firestore is optional.

**Windows PowerShell** - run from the repository root.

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

With no key or during a service outage, the Python [extractive fallback](server/mira/extractive.py) can build a labelled draft using the classifier, sentence selection and calendar rules. It can miss nuance, especially indirect requests, multi-speaker handovers and non-English text. A separate on-device option uses simple text rules if the server is unreachable. A key is required for cloud review.

To enable Firestore locally, configure [Application Default Credentials](https://cloud.google.com/docs/authentication/provide-credentials-adc) and set `FIRESTORE_PROJECT_ID` in `.env.local`. Keep credentials outside the repository. The browser needs no Firebase secret or direct access to `mira_workspaces`. For a local production build, run `npm run build` and `npm start`, then run `npm run api` in another terminal with the Python environment activated.

## Deployment

Both Vercel projects are connected directly to this GitHub repository. A push to `main` deploys production. Keep the [project root directories](https://vercel.com/docs/monorepos) distinct in Vercel settings. The frontend builds from the repository root. The Python project must build from `server` so it reads the Python project files and its own Vercel configuration. The public URL serves Next.js and the routes under `/api`. The Python service requires an internal key. The browser never receives this key or the Gemini API key.

| Vercel project | Root | Server-side configuration |
| --- | --- | --- |
| `innoverse-ai` · Next.js | Repository root | `MIRA_SERVER_URL` set to the Python HTTPS origin without a trailing slash, plus `MIRA_INTERNAL_KEY` |
| `innoverse-ai-agent` · [FastAPI](https://vercel.com/docs/frameworks/backend/fastapi) | [server](server/pyproject.toml) | `GEMINI_API_KEY`, matching `MIRA_INTERNAL_KEY`, optional `GEMINI_MODEL`, `FIRESTORE_PROJECT_ID` and `MIRA_WIF_PROVIDER` for backup |

Deploy the Python project first. Its entry point is `mira.api:app`. For Firestore, the hosted service uses [Vercel OIDC and Google Cloud Workload Identity Federation](https://vercel.com/docs/oidc/gcp) restricted to the production Python project. The server needs document read, create, update and delete permissions. Keep direct client access denied. Deploy the web project with the Python origin, then check `/api/status` and test a real save and reload. The status endpoint reports configuration only. Run `node tests/deployment.mjs` to verify that the public web origin reaches the intended service and can read an isolated guest workspace. Set `MIRA_TEST_ORIGIN` to check a different deployment. The check never sends a note or changes saved data.

## Testing and samples

Run `npm run lint`, `npm run typecheck`, `npm test` and `python -m pytest server -q` with the Python environment active. Run `ruff check server` for Python linting. The [storage integration test](server/test_storage.py) requires a local Firestore emulator, `FIRESTORE_EMULATOR_HOST=127.0.0.1:8087` and a demo project ID. The verified run passed 36 Python tests including the emulator and 7 JavaScript tests.

Run **`npm run test:live`** with both services running. Optionally set `MIRA_TEST_ORIGIN` to the deployed web origin. This uses Gemini quota. The [live checks](tests/live.mjs) process the [five examples](lib/organiser.ts) through the same route as the UI. These results were observed on 25 December 2026 with the note date fixed at 31 December 2026. Generated wording can vary.

| Sample | Actions | Observed result |
| --- | ---: | --- |
| Launch handover | 3 | Thabo and Sarah each had a 1 January 2027 deadline. The venue request had no exact date. The launch hold was highlighted. |
| Design review | 3 | Amina’s task was due 1 January at 14:30. The prototype was due 31 December. Schedule confirmation had no deadline. |
| Voice-note transcript | 2 | Analytics was due 1 January. The recap was undated. Leo remained a recipient. |
| Project catch-up | 2 | Both tasks stayed unassigned and undated. “Next week” was flagged. The tentative colour change produced no task. |
| Team transcript | 5 | The poster deadline was flagged after a later change. Evan owned the poster, Nandi owned the budget check and the unnamed speaker’s booking remained unassigned. Related deliverables can be grouped differently between runs. |

The [rollout check](tests/rollout.mjs) exercises the [Q1 client portal example](tests/rollout.txt). Run `node tests/rollout.mjs` with both local services running to check the cloud model. It uses the configured model quota. [Offline tests](server/test_rollout.py) also cover missing and conflicting dates, cancelled work and numbered speakers.

The [long meeting check](tests/long-meeting.mjs) builds a synthetic transcript with 132 speaker turns and 36,561 characters, including interruptions, a changed deadline and late requests. Run `node tests/long-meeting.mjs` with the same origin setting. A hosted run recovered eight actions and preserved the numeric goal and budget decision. These examples test specific cases and cannot establish a general accuracy rate.

Live browser checks covered guest setup, viewing and editing a note, creating a project, linking another note, completion, clearing, reload and restoring an encrypted Firestore copy with the guest cookie intact. Guest isolation and deletion were tested separately. Layout checks covered 320 to 1440 pixels including landscape. Additional tests covered cancellation, invalid evidence, retry and a note with no commitments.

## AI assistance and a correction

Codex helped interpret the brief, review existing interfaces, implement the Next.js and Python code, configure deployment and run tests. The custom classifier and Gemini work together during cloud analysis.

In one live run, Gemini returned only Amina’s task for **Design review**. The summary mentioned the prototype and testing schedule, but both commands were missing from the action list. The prompt now demonstrates commands without named owners. The second pass checks for omitted work, and Python flags uncovered direct requests for review. The rerun returned all three actions.

A separate run clipped Thabo’s evidence at “he needs”, so the owner check discarded his name. The validator now looks immediately before a unique quotation for a clear named antecedent. Ambiguous references remain unassigned. The [regression tests](server/test_agent.py) and live examples cover these cases.

The rollout example reproduced a separate failure. The parser found zero of ten turns because it expected a timed speaker heading on its own line. That skipped the meeting review and detached “I’ll” from its speaker. The calendar used the paste date, 25 December 2026. In one run the phrase “by Friday to confirm” even assigned a task to Friday. The parser now recognises inline headings such as `[02:10] Lerato:`, screens calendar words out of assignee matching and uses the heading’s 4 January 2027 date. In the rerun, Lerato’s “tomorrow afternoon, Tuesday” resolved to 5 January. Keagan’s Safari fix fell on 6 January and his later “before Friday” commitment on 7 January. Sipho’s revised rate limit was due 29 January. The fifth action, the privacy update, remained unassigned and undated. The completed migration, rejected colour change and paused booking stayed out of the task list.

The first meeting test missed an anonymous volunteer and kept a deadline that had been relaxed. The additional review checks later turns, and the [meeting tests](server/test_meeting.py) exercise first-person commitments, duplicate names and changed timing. Missing or incorrect speaker labels can still cause mistakes. Check the quotes before accepting the draft.

## Next improvements

Expand the evaluation set with multilingual dates and changes of plan, add portable exports for moving devices, and define a retention period for abandoned backups. The API currently limits requests and concurrency per process. Wider public use would benefit from shared per-client quotas and spending alerts.
