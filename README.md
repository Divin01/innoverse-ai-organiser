# Mira · AI organiser

[Open the hosted app](https://innoverse-ai.divindaniel.com) · [Run locally](#run-locally) · [Example PDF](output/pdf/project-finch.pdf) · [Requirements](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

Mira turns meeting transcripts, chat threads and rough notes into a short summary, decisions and trackable actions. Each proposed task links to the words behind it. A reviewer can check a handoff, correct the deadline and save the whole meeting in one step.

![Mira home with today's work, three projects and recent notes](docs/mira-workspace.png)

## Try the workflow

1. Start in the **Divin Daniel** example profile, or open the avatar and choose **+ Create new profile workspace**. Enter your name, check the initials and choose **Create profile** for an empty dashboard. No sign-in is required.
2. On **Home**, choose **Try an example → Launch handover**. Select **31 December 2026** beside the paperclip so the relative dates are reproducible. Choose **Organise**. Picking another example replaces the first one.
3. Check the source quotes. Thabo owns the login fix. Sarah owns the client deck. Both are due **1 January 2027**. Joost owns the customer quotes, due **31 December 2026** at 16:59. The venue request gives a week without a specific date. The launch hold belongs among the key points.
4. Choose **Save note**. The note box is already empty for the next one. **Discard** drops a draft and can be undone. Repeat with **Design review**. In **My tasks**, mark an item complete and check **Done** after a refresh. **Due** includes overdue work. **Today** also includes pinned items and work completed today.
5. Open a task to see its details and linked note. Choose **Edit task** to change the description, owner, project or deadline. Open the note and select **PDF** for a printable copy. You can also export directly from review.

For a multi-speaker example, try **Team transcript**. Supply a meeting date, or let Mira ask if it matters. The explicit project label preselects **Cedar**. Review the name or cancel the new project. **Save note** creates the project and links all its actions together. Subsequent notes labelled **Project Cedar** reuse the same folder. If the name is ambiguous, choose a project yourself or select **+ Create new project** during review.

To file an older note, open **Edit note** and choose or create a project. Its unfiled tasks and tasks in the original folder follow the note. Tasks filed separately stay where you put them.

[Inspect a chat draft](docs/mira-chat-review.png) · [Read the resulting two-page report](output/pdf/project-finch.pdf)

## Ask Mira

Open the smiling button on **My tasks**, **Notes**, **Calendar** or a project. Home keeps the composer in focus, but an open chat follows you there. The assistant sits beside the page on wide screens and opens as a drawer on smaller ones. The conversation stays when you change page, filter or day.

Every conversation is kept with its profile. The clock icon opens **Past chats**, grouped by day. Open one to read what was asked, answered and confirmed, or go on from where it stopped. **New chat** starts a fresh one. You can delete a single chat or all of them.

Mira is an agent, not a lookup. It can do what you can do in the app, in any language, and combine several steps in one request. You see the whole plan and confirm it before anything is saved.

| Try this | What to check |
| --- | --- |
| “Create a project called Hiking club, move the weekend hike into it and add a task to choose a trail tomorrow at 9:30.” | One plan lists the project, the move and the new task. **Confirm** saves all three together. **Undo** restores the workspace exactly. |
| “Push everything overdue to Monday and give it to Nia.” | Each task shows its old and new deadline and owner. Due times stay. |
| “What did we decide about onboarding?” | The answer cites the note. Select it to read the source. Nothing is planned. |
| “Move it to Friday instead.” | Mira understands the follow-up. A new plan replaces the one that was waiting. |
| “Delete the weekly reset note.” | The button turns red and says **Delete**. The note’s tasks are kept. |
| “Organise this: …” followed by rough notes | Your exact words go to the usual reading screen and review. |

| Mira can | With your confirmation | At once |
| --- | --- | --- |
| Tasks | Add, rename, describe, assign, schedule, file, pin, complete, reopen, delete | Open, filter, sort |
| Notes | Rename, edit the summary, date or project, delete | Read, open, organise pasted text, offer a PDF or copy button |
| Projects | Create, rename, recolour, remove | Open |
| Workspace | Dark mode, profiles, saving, example workspace, clear, delete past chats | Go to any page, search, settings, help, past chats, new chat |

You can also type “yes” to confirm a plan that **Undo** can reverse. Deletions and workspace actions always need the button. Clearing a workspace, replacing a saved version, deleting chats or switching profile cannot be undone from the chat. A plan is refused if one of its items changed in the meantime. **Quick lookup** marks the simpler answers available when the model can’t be reached.

Each message sends the workspace to Mira’s own Python service, which keeps nothing. The AI service receives the question, up to 60 tasks and 20 note summaries, the last six exchanges and whatever Mira looks up, including the full text of a note it opens. In a chat that goes on days later, Mira is told when each earlier message was written, so an old “tomorrow” keeps its meaning.

## Run locally

The tested environment uses Node.js 22.14, npm and Python 3.13. The browser and Python service run together. A model key enables cloud analysis. Firebase is optional.

### 1. Get the repository

```sh
git clone https://github.com/Divin01/innoverse-ai-organiser.git
cd innoverse-ai-organiser
```

Skip this step if you already have a checkout. Run the following commands from its root.

### 2. Install dependencies

**Windows PowerShell**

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

### 3. Configure the services

Edit the root `.env.local` using the [environment template](.env.example). Keep secrets in the server environment and leave the template unfilled.

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | [Create a key at DeepSeek](https://platform.deepseek.com/api_keys) and add credit. DeepSeek V4.1 Flash reads and rereads each note and runs Ask Mira. |
| `OPENROUTER_API_KEY` | Optional backup. [Create a key at OpenRouter](https://openrouter.ai/settings/keys). Without credit it reaches free models. With credit it also reaches DeepSeek at other hosts and Gemini. |
| `GEMINI_API_KEY` | Optional backup on a third account. [Create a key in AI Studio](https://aistudio.google.com/apikey). Leave all three keys blank to test the Python extractive fallback. |
| `GEMINI_MODEL` | Optional override of the Gemini model. By default Gemini 3.8 Flash reads and Gemini Helium rereads. |
| `MIRA_FIRST_MODEL` | Optional. `gemini` asks Gemini first and keeps DeepSeek as its backup. |
| `MIRA_SERVER_URL` | The Next.js server forwards requests to this origin. The local default is `http://127.0.0.1:8010`. |
| `MIRA_INTERNAL_KEY` | Required on both hosted projects. Use the same private value for web and API. |
| `FIRESTORE_PROJECT_ID` | Optional. The Firebase project that saves profiles and chats. Without it, the page says **This browser only**. |
| `GOOGLE_APPLICATION_CREDENTIALS` | The full path of a service account key for that project, stored outside this folder. Create one in the Firebase console under **Project settings → Service accounts**. |
| `FIRESTORE_EMULATOR_HOST` | For tests, `127.0.0.1:8087` with `FIRESTORE_PROJECT_ID=demo-mira`. |

### 4. Start and verify

```sh
npm run dev
```

Open [localhost:3000](http://localhost:3000). The [launcher](scripts/dev.mjs) finds the Python environment and starts Next.js and FastAPI. Restart after changing environment variables.

Run `npm run check:ai` with the virtual environment active. It gives every connected model an invented note and an assistant request, and shows whether the answer was right, how long it took and what it cost. Then check [the service status](http://localhost:3000/api/status). Confirm connectivity by organising a sample and saving it, then reload. The top of the page shows where your work is saved. If Firebase can't be reached, the browser keeps everything and Mira tries again by itself.

To check the production build locally, run `npm run build` followed by `npm start`. In another terminal activate the virtual environment and run `npm run api`.

## Architecture

```mermaid
flowchart LR
    A[Paste or attach] --> B[Next.js workspace]
    B -->|POST /api/organise| C[FastAPI agent]
    C <--> D[Model relay]
    D --> N[DeepSeek]
    D -.->|If it fails| O[Gemini, then free models]
    C <--> E[Calendar and facts]
    C -->|NDJSON events| F[Review draft]
    C -->|Only what the note leaves open| L[Question for you]
    L -->|POST /api/organise/resume| C
    F -->|Save| G[Browser profile]
    G -->|GET and PUT /api/workspace| H[("Firestore: profiles with their work and chats")]
    F -->|POST /api/export| I[PDF renderer]
    G --> I
    G -->|Request and workspace| J[POST /api/assistant]
    J <-->|Function calls| M[Tools on a draft copy]
    J <--> D
    J --> K[Answer or full plan]
    K -->|You confirm| G
    K -->|PUT /api/workspace/chats| H
```

| Layer | Responsibility |
| --- | --- |
| [Composer](components/composer.tsx) and [file reader](lib/attachments.ts) | Extract text in the browser. Long pastes collapse into an editable attachment. The original binary stays on the device. |
| [Next.js routes](app/api/forward.ts) | Check the request origin and body size, forward only known routes, keep service credentials on the server and stream results. |
| [Agent](server/mira/agent.py), [review step](server/mira/review.py) and [schemas](server/mira/extraction.py) | Reason about the note, reread until the draft settles and resume from your answers. Every quote is matched to the source. [Client validation](lib/analysis.ts) checks the response before opening review. |
| [Workspace](lib/organiser.ts) | A task carries its source note ID, optional evidence, owner, deadline, pin and completion state. Project IDs link notes and tasks. Home, Calendar and My tasks read the same records. |
| [Assistant panel](components/assistant.tsx), [agent loop](server/mira/assistant.py) and [tools](server/mira/desk.py) | The model calls functions on a draft copy of the workspace, sees what each step would change, reads its plan back and answers. No tool can save. The browser [applies the plan](lib/assistant.ts) after you confirm, if every record is still the one it was made for. |
| [Saving](components/backup.tsx), [changes](lib/sync.ts) and [storage](server/mira/storage.py) | Send only the records that changed. A Firestore transaction rejects an outdated revision and recognises a retry after a lost answer. Edits from two tabs are brought together, and you only choose if the same record changed in both. |
| [Past chats](components/history.tsx), [recorder](lib/chats.ts) and [chat storage](server/mira/chats.py) | Keep each question with its answer, plan and outcome. Requests go out in order, so the latest outcome wins and a deleted chat stays deleted. |
| [PDF renderer](server/mira/documents.py) | Generate an A4 document in memory with a summary, key points, task status, owner, due date, original text and page numbers. Export performs no model calls or database writes. |

### How a draft is checked

The model makes the decisions. Python supplies a calendar, points out facts that do not add up and applies your answers. It never replaces an owner or a date that the model chose.

1. **Find the day.** “Tomorrow” and “Friday” count from the day people spoke, so [the agent](server/mira/agent.py) works that out first. A heading, message date or “today is the 5th” states it. Otherwise the model collects remarks from every speaker, writes down which days each one leaves possible and keeps the days that survive all of them.
2. **Understand.** It then writes down questions to itself before listing a task. Who finally said yes? Was the deadline moved later? You can watch these on the progress screen.
3. **Reconsider.** A second model rereads the original against the draft and doubts each answer, starting with the day. If an owner, date or question changes, it reads again. This stops when a full pass changes nothing, after three passes or when the 55-second budget runs out. If no reread could finish, review says so.
4. **Point out facts.** [The review step](server/mira/review.py) tells the model about a quote that is not word for word, or a date that a plain calendar count reads differently. The model can correct itself or stand by its reading. If it stands by it, you see a short hint on that task.
5. **Ask last, and once.** You only see what the note leaves open, on one screen with the likely answers. If two days fit the meeting and a deadline depends on it, you pick the day. “Tuesday, 14 January” is another example when the 14th is a Thursday. The model may settle such a contradiction only by quoting other words from the note. Otherwise the question always reaches you. Mira also asks if you picked a meeting date that the note contradicts.
6. **Rethink with your answer.** `POST /api/organise/resume` sends your reply back to the model, which updates that task and any others that depend on it. A corrected meeting day moves every deadline that counts from it. Accepting the suggested day needs no further model call. The browser holds the draft in between. Requests use `store=False` and the Python service keeps nothing between them.
7. **Confirm and save.** Review the summary, actions and project. **How Mira worked this out** shows the reasoning behind each task. If the note date is wrong, change it and choose **Update deadlines**. A saved note and its tasks share one update. The app accepts notes with no action items.

### Keeping a real model available

[The relay](server/mira/relay.py) sends each request to DeepSeek and has other real models ready behind it. They are asked only when DeepSeek fails, so they cost nothing on a normal day.

| Order | Model | Paid from |
| --- | --- | --- |
| 1 | DeepSeek V4.1 Flash, with every answer as a strict function call | DeepSeek credit |
| 2 | The same model in JSON mode, in case the strict call fails | DeepSeek credit |
| 3 | DeepSeek V4 Pro | DeepSeek credit |
| 4 | V4.1 Flash at any other company that hosts it | OpenRouter credit |
| 5 | Gemini 3.8 Flash and Gemini Helium directly from Google | A Google key |
| 6 | The same Gemini models | OpenRouter credit |
| 7 | Three free models | Nothing. They only need an OpenRouter key. |

Only the first three need a DeepSeek key. The others join in when their key is set.

- **Chosen by measuring.** Each setup worked through the five transcripts in [tests](tests) and was scored on every owner, date, time and question. V4.1 Flash was more accurate than V4 Pro, more than twice as fast and under a quarter of the price.
- **Reasoning on the page.** DeepSeek's silent thinking took three times as long and often left no time for the reread. Mira's answers start with written questions and clues instead. The first thought appears after two to five seconds, and a note takes 5 to 27 seconds.
- **Two readers.** A note of 1,200 characters or more is read twice at the same moment. Neither reading sees the other. The reread compares them and settles each difference from the note.
- **Its own words count.** If the days Mira left open don't follow from its own clues, or a reread dropped a task, the next reread is told so. The model decides what to do about it.
- **Strict answers.** DeepSeek has to fill in the exact schema. Pydantic then checks every field. At other companies only hosts that enforce the schema may answer.
- **No blank or broken drafts.** An answer that is empty, cut off or in the wrong shape is thrown away, and the next model reads the note.
- **No long waits.** A model that shows no sign of work within 12 seconds is replaced. One that failed rests for 30 seconds to 5 minutes, so the next request goes straight to a working one.
- **No mixed plans.** If a model fails halfway through an Ask Mira plan, the next one starts from a clean copy.

[Relay tests](server/tests/test_relay.py) break each route in fourteen ways, including blank text, half an answer and a silent connection, and expect a finished draft every time.

If no model can be reached at all, the [Python fallback](server/mira/extractive.py) selects sentences with fixed rules and a [small English classifier](server/mira/intent.py) trained on synthetic sentences. Review labels this an extractive draft. The browser can also prepare a simpler draft when the Python service is unreachable. Indirect assignments and multilingual deadlines need extra care in these modes.

### Token use

The terminal prints one `TOKENS` line for every model call and a total for every request. The counts come from the provider's own usage report. [The log](server/mira/usage.py) holds numbers and model names, never a word of a note.

```text
TOKENS:   deepseek-flash: 7,400 in (1,664 cached), 1,300 out, 0 thinking, $0.0016, 6.2s
TOKENS:   organise total: 3 calls, 23,900 in (4,992 cached), 3,100 out, 0 thinking, $0.0047 | since start (1): …
```

The numbers above are an example. Cached tokens are part of the input and cost a fraction of the rest, so each request puts the parts that stay the same first. Mira avoids paying twice in these cases:

- Organising the same note again before saving it brings back the earlier draft. **Read it again** asks for a fresh one. The draft stays in memory and is gone after a reload.
- Your answer to a question gets a second reread only if it changed another task, added one or raised a new question. A corrected meeting day always does if it moves something.
- Ask Mira can send one change to one record together with its answer. Larger plans and every deletion are still read back first.

### Calendar and import conventions

- The same date and time dialogs appear in the composer, task and note editors, and date questions. Use the calendar arrows to change months, arrow keys to move between days, Page Up or Page Down to change months and Shift with those keys to change years. Press Enter to select the focused day, then **Set date**. Escape cancels the selection.
- Local times use a 24-hour clock. A weekday includes the reference day. “By Friday” includes Friday. “Before Friday” uses Thursday. With minute precision, “before 11:00” becomes 10:59. “Thursday afternoon” retains the qualifier in the quote and leaves the hour blank.
- Month and day without a year use the next occurrence on or after the reference date. Transcript offsets locate speech. A date-only task remains open through the day. Timed tasks become overdue after the specified minute.
- Attach a text-based PDF, DOCX, TXT, Markdown, CSV, TSV, SRT, VTT, JSON or log file. Files are limited to 10 MB and PDFs to 100 pages. The combined note limit is 50,000 characters. Scanned images require text extraction elsewhere. Check imported text before organising.
- **PDF includes the original note.** Check it before sharing. The bundled PDF typeface supports Latin text. Unsupported symbols can appear as bracketed names.

### Profiles and privacy

Each new browser starts with its own example dashboard using Divin Daniel’s public avatar, three projects, three notes and seven tasks. Create a profile from **Settings** or the sidebar avatar. The first and last initials identify each new workspace. Select an existing profile to switch back. Under **Data & storage**, **Clear workspace** requires confirmation and clears the active profile, including its saved records. Past chats stay until you delete them. **Restore example workspace** is explicit.

Profiles are for convenience on one browser. Anyone using that browser can switch between them. When Firebase is configured, every profile is saved there as you work, and the browser keeps a copy so that you can go on without a connection. **Stop saving in Firebase** deletes the saved copy and the chats of that profile and keeps the rest in the browser.

An HttpOnly guest cookie opens the saved work. If the browser's copy is lost, the app restores every profile with it. Clearing all site data removes the cookie too, and with it the access. There is no account recovery or cross-device sign-in.

Use synthetic notes on the public site. Organising sends the current text and date context to the configured model service. Export sends the selected note and actions to the Python service. Saved work and chats are stored as readable records, so whoever manages the Firebase project can read them. The app never trains the local classifier on guest notes.

### What is saved in Firebase

Everything is in Firestore, which is part of Firebase’s free plan. Firebase Storage is not used. **Settings → Data & storage** shows a **Workspace ID**, which is the name to look for in the [Firebase console](https://console.firebase.google.com/).

```text
guests/{workspace ID}                         active profile, its name, last change
  profiles/{default or profile ID}            name, theme, counts, order, revision
    projects/{ID}  notes/{ID}  tasks/{ID}     one document each, with created and updated times
    chats/{chat}                              title, number of questions, when it began and was last used
      messages/{message}                      question, answer, plan and what became of it
```

The browser has no access to the database. [Firestore rules](firestore.rules) refuse everyone, and only the Python service signs in. The workspace ID is made from the cookie with a one-way hash, so knowing it opens nothing.

A save sends only the records that changed. The list of past chats reads titles only, 40 at a time and the latest first, and a conversation is read when someone opens it. Every query runs on the indexes that Firestore creates by itself.

A record that was edited by hand in the console and no longer fits is skipped, not deleted. Earlier versions kept one encrypted copy per profile in `mira_workspaces` and `mira_profiles`. Mira converts it when its owner returns and then removes it.

## Testing and samples

Run these checks from the root with the virtual environment active. Activate it with `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS and Linux.

```sh
npm run typecheck
npm run lint
npm test
python -m pytest server -q
ruff check server
npm run build
```

The [storage tests](server/tests/test_storage.py) and part of the [chat history tests](server/tests/test_chats.py) need the Firestore emulator and skip without it. With Java 21 installed, this starts it, runs everything and stops it again. It never touches a live project:

```sh
npx firebase-tools emulators:exec --project demo-mira "python -m pytest server -q"
```

[Reflection tests](server/tests/test_reflection.py) use a scripted model and fail if anything except the model or your answer changes a decision. [Chat tests](server/tests/test_chat.py) cover two commitments in one reply, a declined assignment, an open vacancy, clipped evidence and unsupported corrections. [PDF tests](server/tests/test_documents.py) check multiple pages, literal text, task details and bounds.

[Assistant tests](server/tests/test_assistant.py) play a scripted model through the real tools. They cover the read-back before larger plans, refused steps, typed confirmation, workspace actions, chats that go on days later and offline requests. [Browser logic tests](tests/assistant.test.mjs) check that a plan applies in one go, reverses exactly, refuses stale records and reads in plain words. The tests for [saving](tests/sync.test.mjs) and [past chats](tests/chats.test.mjs) cover changes from two tabs, a lost connection and a deletion while a save is under way.

With both services running and a cloud key configured, these optional checks consume model quota. They use synthetic inputs.

```sh
npm run test:live
node tests/oryx.mjs
node tests/khanya.mjs
node tests/rollout.mjs
node tests/long-meeting.mjs
node --experimental-strip-types tests/agent.mjs
```

| Example | What to check |
| --- | --- |
| Design review | Amina has a timed deadline and Zoë’s invitations move from Friday to Monday. Two other commands survive without owners. The dark theme and the finished address form are left out. |
| Voice-note transcript | The recap recipient stays separate from its owner. The budget sheet is due on Friday and no longer today. |
| Project catch-up | The tentative colour change is excluded, and so are the blog posts that were taken back. “Next week” stays imprecise. |
| Launch handover | Two named actions cross the year boundary. The login fix is due on Friday, although Thabo first hoped to finish today. The venue request has no exact date. |
| Team transcript | A later message relaxes the poster deadline. The unidentified volunteer stays unnamed. Tumi can’t print the reading packs, so Lwazi does it by Friday. The text for the newspaper is dropped again near the end. |
| [Project Oryx](tests/oryx.txt) | Six open actions with no date supplied. Mira works out the week of 4 January 2027, moves the runbook to Friday and leaves the CyberShield request without an owner. |
| [Project Khanya](tests/khanya.txt) | No date supplied and two that fit. Mira asks whether it was Tuesday 5 or Wednesday 6 January, and which half of “Tuesday, 14 January” is right. It decides the other five tasks alone. |
| [Client rollout](tests/rollout.txt) | Five open actions, a revised deadline and no completed migration, rejected colour change or paused room booking. |
| [Long meeting](tests/long-meeting.mjs) | The 132-turn fixture tests a changed deadline, a budget decision and late requests. A local live run recovered eight tasks from 36,561 characters in 19 seconds. |

Generated wording and grouping can vary. Check the quotes and dates when reviewing an unfamiliar note.

## AI assistance and a correction

Codex assisted with interpreting the brief, implementing the interface and service, writing tests and diagnosing model errors. The application uses generative models for its decisions. Fixed rules and a classifier only step in when none of them can be reached.

In one test the model returned only Amina’s task from an earlier, shorter **Design review**. It mentioned the prototype and testing schedule in the summary while omitting both commands from the task list. The reread now looks for open work that no task covers. A live rerun recovered all three actions.

A chat test exposed a second issue. One reply accepted the test environment for “tomorrow morning before 11:00” and confirmed a report for “Thursday afternoon”. The old validator dropped both dates. Splitting the evidence by deliverable and checking the complete time phrase recovered both. With Monday 4 January 2027 as the reference, the setup is due Tuesday at 10:59 and the report on Thursday with no invented clock time. The [regression fixture](server/tests/test_chat.py) also checks that the person who declined the work does not receive a duplicate task.

The Project Oryx transcript exposed the largest mistake. Its export lost three deadlines and one owner. The model had found them. The validators then erased them. One rule treated “by Friday afternoon instead of Wednesday” as a change to every task that shared a word with it, and another split “Thursday, 7 January” into two conflicting dates. Feeding the old validators a perfect draft still damaged four of six tasks. Claude Code helped trace this and move those decisions to the model. The meeting had also been filed under 26 December, although the note places it in the first full week of January. “We agreed yesterday” rules out Monday and “all day Wednesday” was still ahead, so it was Tuesday 5 January.

Project Khanya then showed the opposite mistake. Tuesday 5 and Wednesday 6 January both fit every remark in it. Mira chose Wednesday without a word, which decided a deadline of “tomorrow morning”. The model now has to list the days that each remark leaves possible, and a day is only settled when one survives. In thirteen later runs it asked every time. The same review found decisions listed twice under Key points, once as an insight and once as a quote.

## Deployment

The web and Python services are separate Vercel projects connected to the same repository. A push to the configured production branch triggers deployment. Local changes appear on the hosted site only after a deployment.

| Project | Root | Configuration |
| --- | --- | --- |
| `innoverse-ai-agent` | `server` | Python 3.13, entry point `mira.api:app`, model key, matching internal key and optional Firestore configuration |
| `innoverse-ai` | Repository root | Next.js, Python HTTPS origin in `MIRA_SERVER_URL` without a trailing slash and matching internal key |

Deploy the Python service first, then the web service, and check `/api/status`. Run `node tests/deployment.mjs` to verify that a real model organises a note and that a guest can save a task and two chats, read them back and remove everything. Add `--no-ai` to leave out the model and spend nothing. Confirm persistence with a sample save and reload.

No Google key is stored on Vercel. `MIRA_WIF_PROVIDER` names a workload identity provider that only trusts the Python project, and Google exchanges Vercel's short-lived token for access to Firestore. Publish the rules with `npx firebase-tools deploy --only firestore:rules --project PROJECT_ID`.

## Author

[Divin Daniel](https://www.divindaniel.com/about) designed and built Mira for The Innoverse Junior Developer project.

## Next improvements

Extend the test set to multilingual meetings, add OCR for scanned documents and define a retention policy for abandoned guest workspaces and chats. Shared request quotas would complement the current per-process limits.
