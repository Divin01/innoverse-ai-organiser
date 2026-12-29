# Mira · AI organiser

[Open the app](https://innoverse-ai.divindaniel.com) · [Run locally](#run-locally) · [Example PDF](output/pdf/project-finch.pdf) · [Requirements](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

Mira turns meeting transcripts, chat threads and rough notes into a short summary, key points and trackable tasks. Each suggested task shows the words it comes from. You check the draft, correct it where needed and save the note with its tasks in one step.

Built with Next.js, React, FastAPI, DeepSeek and Cloud Firestore, and hosted on Vercel.

![Mira home with today's tasks, three projects and recent notes](docs/mira-workspace.png)

## Try the workflow

For a quick look, open the app, pick any meeting under **Try an example** and choose **Organise**. The AI model reads the examples in the same way as your own notes. They carry no date, so Mira first asks when the meeting was. No sign-in is needed.

This walkthrough covers the main features:

1. On **Home**, choose **Try an example → Launch handover**. Set the note date to **31 December 2026** with the calendar button, so that the deadlines match this guide. Then choose **Organise**.
2. Compare the draft with its quotes. Thabo fixes the login bug and Sarah sends the client deck, both by **1 January 2027**. Joost sends the customer quotes before 17:00 on **31 December 2026**. The venue task has no deadline, because the note only says “next week”. The launch hold is one of the key points.
3. Choose **Save note**. Open **My tasks**, complete a task and reload the page to check that everything was saved.
4. Open a task to see its details and the linked note. Open the note and choose **PDF** for a printable copy.
5. Organise **Team transcript**, a conversation with several speakers, without selecting a date. Several deadlines count from the day of the meeting, so Mira asks for it first. It reads the note for tasks after your answer. The label “Project: Cedar” preselects a new project for the note and its tasks.

To start with an empty workspace, open the avatar and choose **+ Create new profile workspace**.

## Ask Mira

The round button on **My tasks**, **Notes**, **Calendar** and every project opens the assistant. It answers questions about your work and carries out requests in any language, also several steps at once. You see the complete plan and confirm it before anything is saved.

| Try this | What to expect |
| --- | --- |
| “Create a project called Hiking club, move the weekend hike into it and add a task to choose a trail tomorrow at 9:30.” | One plan with the project, the move and the new task. **Confirm** saves all three. **Undo** restores the workspace. |
| “Push everything overdue to Monday and give it to Nia.” | Each task shows its old and new deadline and owner. Due times stay the same. |
| “What did we decide about onboarding?” | An answer that cites the note. Select the note to read the source. |
| “Move it to Friday instead.” | A follow-up. The new plan replaces the one that was waiting. |
| “Delete the weekly reset note.” | A red **Delete** button. The tasks of the note are kept. |
| “Organise this: …” followed by rough notes | The usual analysis and review of the exact text. |

Mira can add, edit, assign, schedule, complete and delete tasks, manage notes and projects, open and filter pages, and change profiles and settings. Typing “yes” confirms a plan that can be undone. Deletions and workspace actions always need the button. A plan is refused if one of its items has changed in the meantime.

Conversations are saved with the profile. **Past chats** lists them by day, so you can read, continue or delete them.

## Run locally

Tested with Node.js 22.14 and Python 3.13.

**Windows PowerShell**

```powershell
git clone https://github.com/Divin01/innoverse-ai-organiser.git
cd innoverse-ai-organiser
npm ci
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

**macOS or Linux**

```sh
git clone https://github.com/Divin01/innoverse-ai-organiser.git
cd innoverse-ai-organiser
npm ci
python3.13 -m venv .venv
.venv/bin/python -m pip install -r server/requirements-dev.txt
test -f .env.local || cp .env.example .env.local
```

Add the keys to `.env.local`, which Git ignores:

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | The main AI model. Create a key at [DeepSeek](https://platform.deepseek.com/api_keys). |
| `OPENROUTER_API_KEY` | Optional backup models from [OpenRouter](https://openrouter.ai/settings/keys). |
| `GEMINI_API_KEY` | Optional backup models from [Google AI Studio](https://aistudio.google.com/apikey). |
| `FIRESTORE_PROJECT_ID` | Optional Firebase project for profiles and chats. Without it, work is saved in the browser only. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path of a service account key for that project. Keep the file outside the repository. |

Start the app and open [localhost:3000](http://localhost:3000):

```sh
npm run dev
```

The [launcher](scripts/dev.mjs) runs Next.js and the Python service together. [The service status](http://localhost:3000/api/status) lists the available models. Without an AI key, Mira creates a simpler draft with fixed rules.

For a production build, run `npm run build` and `npm start`. Run `npm run api` in a second terminal with the virtual environment active.

## Architecture

```mermaid
flowchart LR
    A[Paste or attach] --> B[Next.js workspace]
    B -->|POST /api/organise| C[FastAPI agent]
    C <--> D[Model relay]
    D --> N[DeepSeek]
    D -.->|If it fails| O[Backup models]
    C <--> E[Calendar and checks]
    C -->|NDJSON events| F[Review draft]
    C -->|If something is unclear| L[Questions for you]
    L -->|Your answers| C
    F -->|Save| G[Browser profile]
    G -->|GET and PUT /api/workspace| H[("Firestore: profiles, work and chats")]
    F -->|POST /api/export| I[PDF renderer]
    G --> I
    G -->|POST /api/assistant| J[Ask Mira]
    J <-->|Function calls| M[Tools on a draft copy]
    J <--> D
    J --> K[Answer or plan]
    K -->|You confirm| G
    K -->|PUT /api/workspace/chats| H
```

| Part | Responsibility |
| --- | --- |
| [Composer](components/composer.tsx) and [file reader](lib/attachments.ts) | Extract text from files in the browser. The original file stays on the device. |
| [Next.js routes](app/api/forward.ts) | Check the origin and size of a request, forward known routes only and keep credentials on the server. |
| [Agent](server/mira/agent.py), [meeting day](server/mira/meeting_day.py), [review step](server/mira/review.py) and [schemas](server/mira/extraction.py) | Settle the day of the meeting, read and reread the note, match every quote to the source and continue with your answers. |
| [Workspace](lib/organiser.ts) | Link tasks, notes and projects. Home, Calendar and My tasks show the same records. |
| [Assistant panel](components/assistant.tsx), [agent loop](server/mira/assistant.py) and [tools](server/mira/desk.py) | Let the model call functions on a draft copy of the workspace. The browser [applies the plan](lib/assistant.ts) after you confirm it. |
| [Saving](components/backup.tsx), [changes](lib/sync.ts) and [storage](server/mira/storage.py) | Send only changed records. Firestore transactions reject outdated versions, and edits from two tabs are merged. |
| [Past chats](components/history.tsx), [recorder](lib/chats.ts) and [chat storage](server/mira/chats.py) | Save each question with its answer, plan and outcome. |
| [PDF renderer](server/mira/documents.py) | Create an A4 report with the summary, key points, tasks and original text. |

### Key decisions

- **The model decides, the code checks.** Python provides a calendar and points out inconsistencies. It never replaces an owner or a deadline that the model chose. Only the day of the meeting is counted in code, from the remarks that the model found, because language models are unreliable with calendars.
- **You confirm.** Drafts and assistant plans are proposals. Nothing is saved before you agree.
- **Questions instead of guesses.** If a note allows more than one answer, Mira asks. The question about the day comes before everything else, because the deadlines count from it.
- **One main model with backups.** In a comparison on five meeting notes, DeepSeek V4.1 Flash was more accurate than V4 Pro and more than twice as fast. If its response is missing, incomplete or late, [the relay](server/mira/relay.py) switches to V4 Pro, another host, Gemini or an open model.
- **A draft in every case.** If no model can be reached, [fixed rules](server/mira/extractive.py) and a [small classifier](server/mira/intent.py) create a simpler draft. The review labels it as extractive.
- **No account.** A guest cookie opens the saved work, so the app can be used immediately.

### How a draft is checked

1. **Settle the day first.** “Tomorrow” and “Friday” count from the day of the conversation. The model quotes the words that tell something about it, such as a message date, “next week Friday, 15 January” or “workshops all day Wednesday”. The code ignores quotes that are not in the note and counts the days that fit. Two readings have to agree on a single day. If several are left and a deadline depends on it, Mira asks at this point and then continues with your answer.
2. **Follow every piece of work to its end.** Before the model writes a task, it lists all work that the note mentions, with the last remark about it, and decides whether it is taken, still open, finished or dropped. It then questions the difficult cases, such as who accepted a task and whether a deadline changed. The progress screen shows these thoughts. Longer notes are read twice independently, and the results are compared.
3. **Reconsider.** Another pass rereads the note and questions the draft, beginning with open work that no task covers. This repeats until nothing changes, for up to three passes and 55 seconds in total.
4. **Check the facts.** Quotes that are not word for word and dates that don’t match the calendar are reported to the model. It corrects them or keeps its decision, and the task then shows a hint.
5. **Ask what is left.** Open questions about single tasks appear together with the likely answers. Your reply goes back to the model, which updates every task that depends on it.
6. **Confirm and save.** **How Mira worked this out** shows the reasoning behind a task. If you correct the note date, **Update deadlines** recalculates the tasks.

### Dates and files

- “By Friday” includes Friday, “before Friday” means Thursday and “before 11:00” becomes 10:59. A vague time such as “next week” leaves the deadline empty and is marked for review.
- A day and month without a year use the next matching date. A task without a time is due all day.
- PDF, DOCX, TXT, Markdown, CSV, TSV, SRT, VTT, JSON and log files can be up to 10 MB, and PDFs up to 100 pages. A note can have up to 50,000 characters. Scanned images are not supported.

### Profiles and privacy

- Each browser starts with its own example workspace. Profiles keep work separate, but anyone who uses the browser can open them.
- An HttpOnly guest cookie opens the saved work. Clearing all site data removes this access. There is no account recovery and no sign-in on other devices.
- With Firestore connected, profiles and chats are saved as you work. The browser keeps a copy, so you can continue without a connection. **Settings → Data & storage** clears a profile or deletes its saved copy.
- **Organise** sends the note and its date to the AI provider. **Ask Mira** sends the question, an overview of up to 60 tasks and 20 notes, the last six exchanges and the notes it looks up. PDF export uses no AI.
- Saved work is stored as readable records that the site owner can open. Use fictional notes on the public site.
- The hosted site counts page views with [Vercel Web Analytics](https://vercel.com/docs/analytics/privacy-policy), without third-party cookies.

### Data in Firestore

```text
guests/{workspace ID}                           active profile and last change
  profiles/{profile ID}                         name, theme, order and revision
    projects/{ID}  notes/{ID}  tasks/{ID}       one document per record
    chats/{chat ID}                             title, number of questions, first and last use
      messages/{message ID}                     question, answer, plan and outcome
```

The browser has no access to the database. [Firestore rules](firestore.rules) deny every request, and only the Python service signs in. The workspace ID is a one-way hash of the guest cookie, so it can’t be used to open a workspace.

## Testing and samples

Run the checks from the repository root with the virtual environment active. Activate it with `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS and Linux.

```sh
npm run typecheck
npm run lint
npm test
python -m pytest server -q
ruff check server
npm run build
```

The tests use scripted model responses, so they run without keys. The database tests need the Firestore emulator and are skipped without it. With Java 21 installed, this command starts the emulator and runs everything:

```sh
npx firebase-tools emulators:exec --project demo-mira "python -m pytest server -q"
```

| Tests | Focus |
| --- | --- |
| [Meeting day](server/tests/test_meeting_day.py) and [progress](tests/analysis.test.mjs) | The day is found or asked before any task is read, and the answer starts the complete analysis. A step is only ticked once its result has arrived. |
| [Analysis](server/tests/test_reflection.py) and [chat threads](server/tests/test_chat.py) | Only the model or the reviewer can change a decision. Open work without a task, two commitments in one message and declined work. |
| [Model relay](server/tests/test_relay.py) | Fourteen kinds of failure, such as blank, incomplete and silent responses. Each one must still lead to a complete draft. |
| [Ask Mira](server/tests/test_assistant.py) and [plans](tests/assistant.test.mjs) | Confirmation, refused steps, undo and outdated records. |
| [Saving](tests/sync.test.mjs), [past chats](tests/chats.test.mjs) and [storage](server/tests/test_storage.py) | Changes from two tabs, lost connections, deletions and separate guests. |
| [PDF export](server/tests/test_documents.py) | Several pages, literal text and task details. |

The first five meetings are available under **Try an example**. The other three are longer transcripts to paste.

| Meeting | What to check |
| --- | --- |
| Design review | Amina’s deadline has a time, and Zoë’s invitations move from Friday to Monday. Two tasks have no owner. The dark theme and the finished address form are not tasks. |
| Voice-note transcript | The recipient of the recap is not its owner. The budget sheet is due on Friday instead of today. |
| Project catch-up | The tentative colour change and the withdrawn blog posts are not tasks. “Next week” has no exact date. |
| Launch handover | Two deadlines cross the year boundary. The login fix is due on Friday, although Thabo first hoped to finish today. The venue task has no exact date. |
| Team transcript | The poster has no confirmed deadline, and the unidentified volunteer stays unnamed. Lwazi prints the reading packs by Friday instead of Tumi. Asking the author for permission is a task without an owner. |
| [Project Oryx](tests/oryx.txt) | Six open tasks and no meeting date. Mira dates it to Tuesday 5 January 2027 without asking, moves the runbook to Friday and leaves the CyberShield request without an owner. |
| [Project Khanya](tests/khanya.txt) | Two possible meeting days. Mira asks whether it was Tuesday 5 or Wednesday 6 January, and which part of “Tuesday, 14 January” is correct. |
| [Client rollout](tests/rollout.txt) | Five open tasks and a changed deadline. The completed migration, the rejected colour change and the paused room booking are not tasks. |

The wording and grouping of a draft can vary between runs.

## AI assistance and a correction

Codex and Claude Code assisted with interpreting the brief, implementing the interface and the service, writing tests and diagnosing model errors. Checking the drafts against the original notes led to these corrections:

- **Omitted tasks.** In an early version of **Design review**, the model listed one of three tasks and mentioned the other two only in the summary. In **Team transcript**, it lost a request that nobody had taken on, because “leave that one open for now” sounded like a cancellation. The model now lists all work with the last remark about it before it writes a task, and the reread looks for open work that no task covers.
- **Rules that overruled the model.** This was the largest mistake. The export of the [Project Oryx](tests/oryx.txt) transcript lost three deadlines and one owner. The model had found them, but validation rules removed them afterwards. One rule read “by Friday afternoon instead of Wednesday” as a change to every task that shared a word with it. Another split “Thursday, 7 January” into two conflicting dates. Even a perfect draft was damaged in four of six tasks. The model now makes these decisions, and the code only points out inconsistencies.
- **A silent guess.** Two days fit every remark in [Project Khanya](tests/khanya.txt). Mira chose one without asking, although a deadline depended on it. A later version did ask, but only after it had counted every deadline from its guess. The model also understood the remarks and still miscounted the calendar. The day is now settled before anything else, and the code counts it from the remarks that the model quotes.

## Deployment

Two Vercel projects host the app: Next.js from the repository root and the Python service from `server`. A push to `main` deploys both. The Python service only accepts requests with a private key from the web project. It signs in to Firestore with a short-lived identity token, so no Google key is stored.

## Next improvements

- Extend the tests to multilingual meetings and more ambiguous speakers.
- Add text recognition for scanned documents.
- Set a retention period for unused guest workspaces and chats.

## Author

[Divin Daniel](https://www.divindaniel.com/about) designed and built Mira for The Innoverse Junior Developer project.
