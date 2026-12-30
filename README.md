# Mira: AI Organiser for Meeting Notes

> **Turns messy notes, chats and transcripts into a short summary and a list of tasks, each with an owner, a deadline and the exact words it comes from.**

[Open the live app](https://innoverse-ai.divindaniel.com) · [Example PDF report](output/pdf/project-finch.pdf) · [Requirements](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

![Mira home with today's tasks, three projects and recent notes](docs/mira-workspace.png)

---

## Table of Contents

- [Overview](#overview)
- [The Brief at a Glance](#the-brief-at-a-glance)
- [Try It Online](#try-it-online)
- [How Mira Thinks](#how-mira-thinks)
  - [Who Decides What](#who-decides-what)
  - [From Note to Tasks](#from-note-to-tasks)
  - [Reasoning Like a Detective](#reasoning-like-a-detective)
  - [Problems and Solutions](#problems-and-solutions)
- [Works With Any Notes](#works-with-any-notes)
- [How Mira Keeps You Organised](#how-mira-keeps-you-organised)
- [Features](#features)
- [Prerequisites](#prerequisites)
- [Quick Start (Full Setup)](#quick-start-full-setup)
  - [Step 1: Clone the Repository](#step-1-clone-the-repository)
  - [Step 2: Install the Frontend](#step-2-install-the-frontend)
  - [Step 3: Install the Backend](#step-3-install-the-backend)
  - [Step 4: Add an API Key](#step-4-add-an-api-key)
  - [Step 5: Start the App](#step-5-start-the-app)
- [Architecture & Tech Stack](#architecture--tech-stack)
- [Key Decisions](#key-decisions)
- [How AI Was Used](#how-ai-was-used)
- [One Place the AI Got It Wrong](#one-place-the-ai-got-it-wrong)
- [What Does Not Work Yet](#what-does-not-work-yet)
- [What I Would Improve](#what-i-would-improve)
- [Testing](#testing)
- [Project Structure](#project-structure)
- [API Endpoints](#api-endpoints)
- [Environment Variables Reference](#environment-variables-reference)
- [Privacy and Data](#privacy-and-data)
- [Troubleshooting](#troubleshooting)
- [Summary: What to Run](#summary-what-to-run)
- [Author](#author)

---

## Overview

After a meeting, the real work is hidden in the conversation. People change deadlines, hand tasks over, and mention work that nobody takes on. Mira reads the whole note, works out where things stood at the end and shows a draft to check before anything is saved.

1. **Organise notes**: Paste a transcript, chat or voice note, or attach a file. Mira returns a summary, key points and tasks with owners and deadlines.
2. **Review with evidence**: Every task shows the words it comes from. If the note leaves something open, Mira asks instead of guessing.
3. **Stay organised**: Tasks from all notes come together in Today, My tasks, Calendar and projects.
4. **Ask Mira**: An assistant answers questions about your work and plans changes, which you confirm.
5. **Export and save**: Notes can be exported as PDF. Work is saved in the browser and in Cloud Firestore.

---

## The Brief at a Glance

Mira was built for The Innoverse mini project, “Your AI organiser”. This table shows where each point of the brief is answered.

| The brief asks for | Where to find it |
|---|---|
| **Make sense of notes**: a short summary and action items with owners and due dates | [How Mira Thinks](#how-mira-thinks) and [Works With Any Notes](#works-with-any-notes) |
| **Keep you organised**: what is due, what is done and what matters most | [How Mira Keeps You Organised](#how-mira-keeps-you-organised) |
| **Difficult cases**, such as notes with no clear owner or date | [Problems and Solutions](#problems-and-solutions) |
| **It must run**: a live link or clear steps | [Live app](https://innoverse-ai.divindaniel.com) and [Quick Start](#quick-start-full-setup) |
| **The decisions and why** | [Key Decisions](#key-decisions) |
| **How AI was used to build it** | [How AI Was Used](#how-ai-was-used) |
| **One place the AI got it wrong** and what was done about it | [One Place the AI Got It Wrong](#one-place-the-ai-got-it-wrong) |
| **What does not work yet** | [What Does Not Work Yet](#what-does-not-work-yet) |
| **What to improve with more time** | [What I Would Improve](#what-i-would-improve) |
| **At least three different sets of notes** in the repository | [Seven sets with their expected results](docs/REQUIREMENTS.md#test-notes) |
| **No keys or secrets** in the repository | [Environment Variables Reference](#environment-variables-reference) |

---

## Try It Online

No sign-in or setup is needed.

1. Open [innoverse-ai.divindaniel.com](https://innoverse-ai.divindaniel.com).
2. Paste meeting notes, a chat or a transcript, or attach a file. Then choose **Organise**.
3. Answer Mira's questions if the note leaves something open.
4. Review the draft, correct it where needed and choose **Save note**.

**What to look for in the draft:**

| Part | What Mira does |
|---|---|
| **Owner** | Names the person who accepted the work, not the one who was asked first. Work that nobody took stays unassigned |
| **Deadline** | Uses the last agreed date, counted from the day of the conversation |
| **Evidence** | Shows the exact words behind every task and explains its reasoning |
| **Left out** | Finished work, rejected ideas and plans on hold don't become tasks |

---

## How Mira Thinks

A single prompt is not enough for a real conversation. It returns a list that looks right, even if a task is missing or every deadline counts from the wrong day. Mira therefore works in stages, questions its own draft and has to show evidence.

### Who Decides What

| Who | Responsible for | Reason |
|---|---|---|
| **AI model** | Understanding the conversation, choosing tasks, owners and deadlines | Language needs judgement |
| **Code** | Counting calendar days, matching quotes with the note, pointing out contradictions | Dates and exact words need precision |
| **You** | Answering open questions, correcting and confirming | Nothing is saved without your approval |

The code never replaces a decision of the model. It reports what doesn't add up, and the model decides again.

### From Note to Tasks

```
  Your note
      │
      ▼
  1. FIND THE DAY        Two independent readings look for clues at the same time.
      │                  If they disagree, a third one settles it.
      │                  More than one day possible?  ──►  Mira asks you first.
      ▼
  2. LIST ALL WORK       Every piece of work is followed to the last remark about it:
      │                  taken, still open, finished or dropped.
      ▼
  3. DRAFT               Summary, key points and tasks, each with a word-for-word quote.
      │                  Longer notes are read twice, and the results are compared.
      ▼
  4. QUESTION ITSELF     Mira rereads the note against the draft. Is a task missing?
      │                  Did a deadline change? This repeats until nothing changes,
      │                  for up to three passes.
      ▼
  5. CHECK THE FACTS     Code compares quotes and dates with the note and the calendar.
      │                  Whatever doesn't add up goes back to the model.
      ▼
  6. ASK WHAT IS LEFT    Questions about single tasks appear with likely answers.
      │                  Your reply updates every task that depends on it.
      ▼
  Your review  ──►  Save
```

A request takes 55 seconds at most. The progress screen shows Mira's questions to itself, and a step is only ticked once its result has arrived.

### Reasoning Like a Detective

“Tomorrow” and “Friday” only make sense if the day of the conversation is known, but many notes never state it. Mira then looks for remarks that give it away, for example:

| Remark | What it shows |
|---|---|
| “The review is next week Friday, 12 March” | The conversation took place in the week before, from 1 to 7 March |
| “I fixed it over the weekend” | The weekend was over |
| “We met the client yesterday” | Yesterday was a working day, so it was not Monday |
| “I'm travelling all day Wednesday” | Wednesday was still to come |

Only Tuesday, 2 March fits all four. The model finds and explains the remarks, and the code counts the days. A single day is only accepted if two readings lead to it. If several days are possible and a deadline depends on the answer, Mira asks.

### Problems and Solutions

Each part of the architecture answers a problem that a simple prompt leaves unsolved.

| Problem | Why the simple way fails | How Mira solves it |
|---|---|---|
| **No clear owner** | The work is left out or given to the wrong person | It stays in the list as unassigned, with a question if the note suggests somebody |
| **No clear date** | A deadline is invented | The deadline stays empty and is marked for review, or Mira asks |
| **People change their minds** | The first promise is listed, although it was moved or handed over later | Every piece of work is followed to its last remark before a task is written |
| **Relative dates** | “Tomorrow” is counted from the day the note was pasted | The day of the conversation is settled before any task is read |
| **AI sounds sure when it is wrong** | A missing task or a wrong owner is easy to overlook | Independent readings, a critical reread and a quote for every task |
| **AI is unreliable with calendars** | Weekdays and dates don't match | The model explains what a remark means, and the code counts the days |
| **Rules don't understand language** | Correct decisions are overwritten | The code reports contradictions but never changes a decision |
| **AI providers fail** | One outage stops the app | A relay switches to the next model. Without any model, rules create a simple draft, which is labelled |
| **An assistant can make mistakes** | Wrong changes are saved at once | Ask Mira works on a copy, shows the full plan and waits for your approval |

---

## Works With Any Notes

Mira doesn't need a template or fixed keywords. It reads what people mean, up to 50,000 characters at once.

| Kind of note | What Mira pays attention to |
|---|---|
| **Meeting minutes** | Decisions, owners, deadlines and work that is still open |
| **Transcripts** | Who is speaking and when, so “I'll do it” gets the right owner |
| **Group chats** | Several promises in one message, handovers and later corrections |
| **Voice notes** | Thoughts that jump around and deadlines that change halfway. The speaker's name is not guessed |
| **Personal lists** | Deadlines count from today, without a question about a meeting |
| **Documents** | Text from PDF, Word, subtitle and plain text files |

The draft is written in the language of the note. A note without any action items still gets a summary.

---

## How Mira Keeps You Organised

Tasks from all notes come together in one place. Each one keeps the link to its note, so you can always see why it exists.

| Question | Where Mira answers it |
|---|---|
| **What matters most?** | **Today** on Home shows overdue work, everything due today and the tasks you pinned, also those without a date |
| **What is due?** | **My tasks → Due** and the notification bell show what is due or overdue. **Calendar** shows the work of each day |
| **What is done?** | **My tasks → Done** lists completed work. Today's progress is counted on Home |
| **What belongs together?** | **Projects** group notes and tasks |
| **What did we decide?** | **Ask Mira** looks through past notes and links to the one that answers your question |
| **What should change?** | Tell Ask Mira in your own words. It plans the changes and waits for your approval |

---

## Features

| Feature | Description |
|---|---|
| **Note analysis** | Summary, decisions, risks, open questions and tasks from up to 50,000 characters |
| **Evidence** | Each task links to its quote, with speaker and time for transcripts. **How Mira worked this out** shows the reasoning |
| **Questions instead of guesses** | Missing meeting days, unclear owners and conflicting dates are asked, with likely answers to choose from |
| **Exact deadlines** | “By Friday” includes Friday, “before 11:00” becomes 10:59 and a vague “next week” stays open for you to decide |
| **File import** | PDF, DOCX, TXT, Markdown, CSV, TSV, SRT, VTT, JSON and log files up to 10 MB, PDFs up to 100 pages. Files are read in the browser |
| **Today, My tasks and Calendar** | Due, overdue, pinned and completed work from all notes in one place |
| **Projects** | Notes and tasks grouped by project. Mira suggests the project if the note names one |
| **Ask Mira** | An assistant that can use every feature of the app, in any language |
| **Past chats** | Conversations with Mira, saved by day and ready to continue |
| **PDF export** | An A4 report with the summary, key points, tasks and original text |
| **Profiles** | Separate workspaces in one browser, saved in Cloud Firestore |
| **Undo** | Restores replaced notes, deleted tasks and confirmed plans |
| **Light and dark theme** | Follows the device and turns dark from 18:00 to 08:00. Settings can keep it light or dark |

### Ask Mira

The round button on **My tasks**, **Notes**, **Calendar** and every project opens the assistant.

| Try this | What to expect |
|---|---|
| “Create a project for the new website, move the design tasks into it and add a review tomorrow at 9:30.” | One plan with all changes. **Confirm** saves them together |
| “Move everything overdue to Monday.” | The old and new deadline of each task |
| “What did we decide about the budget?” | An answer that links to the note |
| “Delete the note from last week's meeting.” | A red **Delete** button. Typing “yes” is not enough for a deletion |

---

## Prerequisites

| Requirement | Version | Download |
|---|---|---|
| **Node.js** | 22 (tested with 22.14) | https://nodejs.org/ |
| **npm** | Comes with Node.js | Included |
| **Python** | 3.13 | https://www.python.org/ |
| **Git** | Any recent version | https://git-scm.com/ |

> **Note:** An AI key is optional for a first look. Without one, Mira creates a simpler draft with fixed rules.

---

## Quick Start (Full Setup)

### Step 1: Clone the Repository

```sh
git clone https://github.com/Divin01/innoverse-ai-organiser.git
cd innoverse-ai-organiser
```

### Step 2: Install the Frontend

```sh
npm ci
```

### Step 3: Install the Backend

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
```

**macOS or Linux**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r server/requirements-dev.txt
```

### Step 4: Add an API Key

Copy the template. Git ignores the new file.

```powershell
# Windows PowerShell
Copy-Item .env.example .env.local
```

```sh
# macOS or Linux
cp .env.example .env.local
```

Open `.env.local` and add a key from [DeepSeek](https://platform.deepseek.com/api_keys):

```env
DEEPSEEK_API_KEY=your_key_here
```

The other values are optional. See the [Environment Variables Reference](#environment-variables-reference).

### Step 5: Start the App

```sh
npm run dev
```

This starts the web app and the Python service together. You should see:

```
[web] ▲ Next.js 16.5.3 (Turbopack)
[web] - Local:         http://localhost:3000
[web] ✓ Ready in 1526ms
[agent] INFO:     Application startup complete.
[agent] INFO:     Uvicorn running on http://127.0.0.1:8010 (Press CTRL+C to quit)
```

Open [localhost:3000](http://localhost:3000).

**Verify it works:** [localhost:3000/api/status](http://localhost:3000/api/status) should contain `"cloudAnalysis":true`. If it is `false`, no AI model is available.

---

## Architecture & Tech Stack

```
┌──────────────────────────────────────────────────────────────────────┐
│                      BROWSER (Next.js / React)                       │
│   Home  ·  My tasks  ·  Notes  ·  Calendar  ·  Projects  ·  Ask Mira │
│   Reads attached files  ·  Keeps a local copy of your work           │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │  /api/*
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     NEXT.JS ROUTES (port 3000)                       │
│   Check origin and size  ·  Guest cookie  ·  Keep keys on the server │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │  Private HTTP, streamed results
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     FASTAPI SERVICE (port 8010)                      │
│                                                                      │
│   agent.py  ·  meeting_day.py  ·  review.py      Organise a note     │
│   assistant.py  ·  desk.py                       Ask Mira            │
│   documents.py                                   PDF export          │
│   storage.py  ·  chats.py                        Profiles and chats  │
└─────────────────┬──────────────────────────────────┬─────────────────┘
                  ▼                                  ▼
┌──────────────────────────────────┐  ┌────────────────────────────────┐
│  MODEL RELAY (relay.py)          │  │  CLOUD FIRESTORE               │
│                                  │  │                                │
│  1. DeepSeek V4.1 Flash          │  │  Profiles, projects, notes,    │
│  2. DeepSeek V4 Pro              │  │  tasks and past chats          │
│  3. DeepSeek at another host     │  │                                │
│  4. Gemini                       │  │  Only the Python service       │
│  5. Open models                  │  │  has access                    │
│  No model left: fixed rules      │  │                                │
└──────────────────────────────────┘  └────────────────────────────────┘
```

### Frontend

| Technology | Purpose |
|---|---|
| Next.js 16 and React 19 | Workspace and API routes |
| TypeScript and Zod | Typed data and validation of every analysis result |
| Radix UI and Lucide | Accessible dialogs, menus and icons |
| pdfjs-dist and fflate | Read PDF and Word files in the browser |
| Motion and Sonner | Transitions and messages with Undo |

### Backend

| Technology | Purpose |
|---|---|
| Python 3.13 and FastAPI | Private service for analysis, assistant, export and storage |
| Pydantic | Schemas for every answer of a model |
| HTTPX and google-genai | Connections to the AI providers |
| google-cloud-firestore | Transactions for profiles and chats |
| ReportLab | PDF reports |

### External Services

| Service | Purpose | Required |
|---|---|---|
| DeepSeek | Main AI model | Recommended |
| OpenRouter | Backup models | Optional |
| Google Gemini | Backup model | Optional |
| Cloud Firestore | Saved profiles and chats | Optional |
| Vercel | Hosts the web app and the Python service as two projects | Live site only |

---

## Key Decisions

| Decision | Why |
|---|---|
| **The model decides, the code checks** | Understanding people needs judgement, dates and quotes need precision. Each part does what it is good at |
| **Ask instead of guess** | A wrong owner or date looks just as convincing as a correct one. A short question is safer |
| **You confirm everything** | Drafts and assistant plans are proposals. Nothing is saved without approval |
| **Next.js and Python as two services** | The interface stays fast, and the AI logic, keys and database access stay on a private server |
| **DeepSeek V4.1 Flash as the main model** | In a comparison on five meeting notes, it was more accurate than V4 Pro and more than twice as fast |
| **Results as a stream** | You see the progress and Mira's reasoning instead of a loading screen |
| **A stateless analysis service** | The state of a draft travels with the request, so any server can continue after your answer |
| **Save only what changed** | Edits from two tabs are merged, outdated versions are rejected and the browser keeps a copy if the connection is lost |
| **Notes are data, not instructions** | The models are told to ignore instructions inside a note |
| **No account** | A guest cookie opens the saved work, so the app can be used immediately |

---

## How AI Was Used

**In the product:** AI reads the notes, asks itself questions, corrects its draft and answers requests in Ask Mira. The [How Mira Thinks](#how-mira-thinks) section explains how its work is checked.

**While building it:** I used Codex and Claude Code as coding assistants. AI output was treated as a draft here too, so each kind of work had its own check.

| Work | What AI helped with | How it was checked |
|---|---|---|
| **Planning** | Breaking the brief down into requirements | Every point is mapped to the app in the [requirements](docs/REQUIREMENTS.md) |
| **Interface** | Components, layouts and accessibility | Browser checks on desktop and phone sizes |
| **Service** | Routes, model relay and storage | Automated tests, including simulated failures |
| **Note analysis** | Instructions for the model and finding the causes of errors | Drafts compared with the original notes, task by task |
| **Choice of model** | Running the same notes through several models | Accuracy and speed compared side by side |

The mistakes found this way led to the corrections below.

---

## One Place the AI Got It Wrong

**What happened:** In a meeting transcript, somebody points out that a guest has to be asked for permission first. Nobody takes this on, and the team agrees to “leave that one open for now”. Mira's draft looked complete, but this task was missing.

**Why:** The model read “leave that one open” as a cancellation. It also wrote its decisions first and the reasons afterwards, so nothing made it reconsider.

**What I did about it:** Mira now lists all work with the last remark about it before it writes a task. The reread then looks for open work that no task covers. Such work now appears as a task without an owner.

**Two more corrections:**

| Problem | Correction |
|---|---|
| **Deadlines counted from a guess.** If two meeting days were possible, Mira chose one without asking. A later version asked, but only after all deadlines had been counted | The day is settled before anything else. After the answer, the complete analysis runs with the right day |
| **Rules overruled the model.** The model had found the right owners and deadlines, but validation rules removed some of them afterwards | The rules only point out contradictions now, and the model decides |

---

## What Does Not Work Yet

- **Scans and audio:** Mira needs text. Scanned images and recordings have to be converted first.
- **Wording varies:** Two runs can group or name tasks differently. The review step is there for this reason.
- **Languages:** Most tests use English notes. Other languages work but are less tested.
- **No accounts:** Saved work belongs to one browser. If its site data is cleared, the work can't be recovered.
- **No reminders:** Mira shows what is due but sends no notifications and doesn't connect to other calendars.

---

## What I Would Improve

1. Add more tests with multilingual meetings and unclear speakers.
2. Recognise text in scanned documents.
3. Add an export for moving work between devices.
4. Delete unused guest workspaces after a set period.

---

## Testing

The repository contains seven sets of notes, from minutes and voice notes to long transcripts. The difficult cases include changed deadlines, declined work, unknown speakers, tasks without an owner and notes without a date. The [requirements](docs/REQUIREMENTS.md#test-notes) list them with their expected results.

### Run the Checks

Activate the virtual environment first, with `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS and Linux.

```sh
npm run typecheck
npm run lint
npm test
python -m pytest server -q
ruff check server
npm run build
```

The tests use scripted model responses, so they need no keys. The database tests are skipped without the Firestore emulator. With Java 21 installed, this command includes them:

```sh
npx firebase-tools emulators:exec --project demo-mira "python -m pytest server -q"
```

| Tests | Focus |
|---|---|
| [Meeting day](server/tests/test_meeting_day.py) and [progress](tests/analysis.test.mjs) | The day is found or asked before any task is read. A step is only ticked once its result has arrived |
| [Analysis](server/tests/test_reflection.py) and [chat threads](server/tests/test_chat.py) | Open work without a task, changed deadlines, declined work and two commitments in one message |
| [Model relay](server/tests/test_relay.py) | Fourteen kinds of failure, such as blank or incomplete answers. Each one must still lead to a complete draft |
| [Ask Mira](server/tests/test_assistant.py) and [plans](tests/assistant.test.mjs) | Confirmation, refused steps, Undo and outdated records |
| [Saving](tests/sync.test.mjs), [past chats](tests/chats.test.mjs) and [storage](server/tests/test_storage.py) | Changes from two tabs, lost connections, deletions and separate guests |
| [PDF export](server/tests/test_documents.py) | Several pages, special characters and task details |

---

## Project Structure

```
innoverse-ai-organiser/
├── app/
│   ├── page.tsx                  # Entry page
│   ├── layout.tsx                # Metadata, fonts and styles
│   ├── *.css                     # Styles by area
│   └── api/
│       ├── forward.ts            # Checks requests and forwards them to the service
│       ├── organise/             # Start and continue an analysis
│       ├── assistant/            # Ask Mira
│       ├── export/               # PDF reports
│       ├── workspace/            # Profiles, saved work and past chats
│       └── status/               # Available models and database
│
├── components/
│   ├── workspace.tsx             # State of the app and its pages
│   ├── loading.tsx               # Opening screen
│   ├── composer.tsx              # Note field and attachments
│   ├── agent.tsx                 # Progress of an analysis
│   ├── clarification.tsx         # Questions about the day and single tasks
│   ├── editors.tsx               # Review and edit notes, tasks and projects
│   ├── assistant.tsx             # Ask Mira panel
│   ├── history.tsx               # Past chats
│   ├── backup.tsx                # Saving in Firestore
│   └── ...                       # Lists, calendar, navigation and pickers
│
├── lib/
│   ├── analysis.ts               # Validates and applies analysis results
│   ├── assistant.ts              # Applies confirmed plans
│   ├── attachments.ts            # Reads PDF, Word and text files
│   ├── organiser.ts              # Tasks, notes, projects and dates
│   ├── progress.ts               # Steps of the progress screen
│   ├── sync.ts                   # Finds and merges changes
│   ├── theme.ts                  # Automatic, light and dark theme
│   └── ...
│
├── server/
│   ├── main.py                   # Entry point of the Python service
│   ├── mira/
│   │   ├── api.py                # HTTP routes and limits
│   │   ├── agent.py              # Reads, drafts and rereads a note
│   │   ├── meeting_day.py        # Finds the day of the meeting
│   │   ├── review.py             # Calendar, consistency checks and hints
│   │   ├── extraction.py         # Schemas for the answers of the model
│   │   ├── timing.py             # Turns “by Friday” into a date
│   │   ├── relay.py              # Switches between AI models
│   │   ├── extractive.py         # Simple draft without AI
│   │   ├── intent.py             # Small classifier for commitments
│   │   ├── assistant.py          # Ask Mira
│   │   ├── desk.py               # Tools that Ask Mira can use
│   │   ├── documents.py          # PDF reports
│   │   ├── storage.py            # Profiles and saved work
│   │   ├── chats.py              # Past chats
│   │   └── ...
│   └── tests/                    # Python tests
│
├── tests/                        # Browser logic tests and test notes
├── docs/                         # Requirements, build plan and screenshots
├── scripts/dev.mjs               # Starts the web app and the service together
├── firestore.rules               # Denies direct access to the database
└── .env.example                  # Template for the environment variables
```

---

## API Endpoints

The browser only talks to the Next.js routes. They check each request and forward it to the Python service.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/status` | Available AI models and database |
| `POST` | `/api/organise` | Analyse a note |
| `POST` | `/api/organise/resume` | Continue with your answers |
| `POST` | `/api/assistant` | Send a message to Ask Mira |
| `POST` | `/api/export` | Create a PDF report |
| `GET`, `PUT` | `/api/workspace` | Load or save profiles, notes and tasks |
| `GET`, `DELETE` | `/api/workspace/chats` | List or delete all past chats of a profile |
| `GET`, `PUT`, `DELETE` | `/api/workspace/chats/{id}` | Load, save or delete one chat |

### POST `/api/organise`

| Field | Type | Required | Description |
|---|---|---|---|
| `text` | string | Yes | The note, up to 50,000 characters |
| `date` | string | Yes | `YYYY-MM-DD`, the current or selected day |
| `time` | string | No | `HH:MM` |
| `reference` | string | No | `auto` finds the day of the meeting, `selected` checks a chosen day and `confirmed` accepts it |

**Response:** one JSON object per line. The last one contains the draft or a question. This is a shortened example:

```json
{"type": "reading"}
{"type": "reference", "date": "2027-01-05", "time": ""}
{"type": "checking"}
{"type": "result", "draft": {"title": "Send the report to the client", "tasks": [{"title": "Send the report to the client", "owner": "Anna", "date": "2027-01-08", "time": "12:00", "excerpt": "Anna will send the report to the client by Friday at 12:00."}]}}
```

---

## Environment Variables Reference

All values belong in `.env.local` in the repository root. Restart the app after a change.

| Variable | Required | Purpose |
|---|---|---|
| `DEEPSEEK_API_KEY` | Recommended | Main AI model. Create a key at [DeepSeek](https://platform.deepseek.com/api_keys) |
| `OPENROUTER_API_KEY` | No | Backup models. Create a key at [OpenRouter](https://openrouter.ai/settings/keys) |
| `GEMINI_API_KEY` | No | Backup model. Create a key at [Google AI Studio](https://aistudio.google.com/apikey) |
| `FIRESTORE_PROJECT_ID` | No | Firebase project for profiles and chats. Without it, work is saved in the browser only |
| `GOOGLE_APPLICATION_CREDENTIALS` | No | Path of a service account key for that project. Keep the file outside the repository |
| `MIRA_SERVER_URL` | No | Address of the Python service. The default is `http://127.0.0.1:8010` |
| `MIRA_INTERNAL_KEY` | Live site only | Shared private value, so that the service only accepts requests from the web app |
| `MIRA_WIF_PROVIDER` | Live site only | Signs in to Firestore with a short-lived token instead of a stored key |

> **Note:** One AI key is enough. With several keys, Mira switches to the next model if one fails.

---

## Privacy and Data

- **Organise** sends the note and its date to the AI provider. **Ask Mira** sends the question, an overview of up to 60 tasks and 20 notes, the last six exchanges and the notes it looks up. PDF export uses no AI.
- Attached files are read in the browser. Only their text is used.
- Saved work is stored as readable records that the site owner can open. Use fictional notes on the public site.
- An HttpOnly guest cookie opens the saved work. Its hash is the workspace ID, so the ID can't be used to open a workspace.
- The hosted site counts page views with [Vercel Web Analytics](https://vercel.com/docs/analytics/privacy-policy), without third-party cookies.
- **Settings → Data & storage** clears a profile or deletes its saved copy.

```
guests/{workspace ID}                           Active profile and last change
  profiles/{profile ID}                         Name, theme, order and revision
    projects/{ID}  notes/{ID}  tasks/{ID}       One document per record
    chats/{chat ID}                             Title, number of questions, first and last use
      messages/{message ID}                     Question, answer, plan and outcome
```

---

## Troubleshooting

### The app doesn't start or “The analysis service is offline”

| Cause | Fix |
|---|---|
| Only the web app is running | Start both parts with `npm run dev` |
| `No module named uvicorn` in the terminal | Repeat [Step 3](#step-3-install-the-backend) |
| Port 8010 is used by another program | Stop that program and start the app again |

### The review says “Extractive draft”

No AI model could be reached, so the draft comes from fixed rules.

| Cause | Fix |
|---|---|
| No key in `.env.local` | Add a key as shown in [Step 4](#step-4-add-an-api-key) and restart the app |
| The key is wrong or not active | Open [localhost:3000/api/status](http://localhost:3000/api/status) to see which models are available |

### Other messages

| Message | Fix |
|---|---|
| “Mira is busy” | Wait a minute. The service accepts 30 AI requests per minute and six at the same time |
| “No readable text found” | The file is probably a scan. Paste the text instead |
| “Saved in this browser only” | Set `FIRESTORE_PROJECT_ID` to save profiles in Firestore |
| `running scripts is disabled on this system` | PowerShell blocks the activation. Use `.\.venv\Scripts\python.exe -m pytest server -q` instead |
| `Cannot find module` | Run `npm ci` again |

---

## Summary: What to Run

**Development**, everything in one terminal:

```
npm run dev
```

**Production build**, with the virtual environment active in the first terminal:

```
Terminal 1 (Python service):
  npm run api

Terminal 2 (Web app):
  npm run build
  npm start
```

Then open [localhost:3000](http://localhost:3000).

---

## Author

[Divin Daniel](https://www.divindaniel.com/about) designed and built Mira for The Innoverse Junior Developer project.
