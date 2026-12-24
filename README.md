# Innoverse AI Organiser

A planned personal organiser that turns messy notes into a short summary and action items, then brings tasks from all notes into one place.

**Status: planning only.** This repository contains requirements and a build plan. Application code, dependencies, sample datasets and tests have not been created. There is no running app or live demo yet.

## Project brief

This project is being prepared for The Innoverse's Junior Developer application. The [official brief](https://drive.google.com/file/d/19c9WmmrszBCQUftDWaZ2lfkShlERLypU/view) appears on page 3, with assessment criteria on page 4. The submission deadline is Friday 8 January 2027.

The finished app must summarise pasted notes using AI, extract actions with owners and deadlines when supplied, and collect those actions across notes. Submission also requires three tested note samples and documentation that explains the work honestly.

- [Requirements and acceptance checks](docs/REQUIREMENTS.md)
- [Build plan, architecture and effort estimate](docs/BUILD_PLAN.md)

## Proposed experience

Paste a note, confirm its date, generate a summary and review the extracted actions before saving. Use Today to see overdue, due-today and pinned tasks, All tasks to find everything including undated work, and Done to review completed work. Each task keeps a link to its original note.

## Proposed decisions and reasons

The recommended stack is Python 3.13, Streamlit, SQLite, Pydantic and the Google Gemini API. This remains a proposal until implementation starts.

- Streamlit keeps the interface small enough for the brief's six-to-eight-hour target. See its [installation guidance](https://docs.streamlit.io/get-started/installation/command-line).
- SQLite provides local persistent storage without a separate database server. See the [Python SQLite documentation](https://docs.python.org/3.13/library/sqlite3.html).
- A model with [structured output support](https://ai.google.dev/gemini-api/docs/structured-output) makes extracted fields easier to validate. Model choice and account quota still need checking during setup.
- Unknown owners and dates stay empty. Users confirm AI output before it becomes saved work.
- A local app with clear setup instructions is the initial delivery target allowed by the brief.

## How to run

The app is not implemented, so there are no executable setup steps yet. During the build, replace this section with verified prerequisites, dependency installation, local API-key configuration, launch instructions, sample loading and test commands. Record the exact model tested. A reviewer will need their own model API key for local extraction; never include one in the repository.

## Testing and samples

Testing has not started. The plan covers a meeting, a messy voice-note transcript and informal project notes with missing information. The build will commit those synthetic samples, expected outcomes and actual results. See the [coverage plan](docs/REQUIREMENTS.md#planned-sample-coverage).

## How AI has been used

At this planning stage, ChatGPT/Codex helped review the brief, organise requirements, propose the architecture and prepare the repository. No application code has been generated or implemented. During the build, record which implementation tasks AI helped with and how its output was checked.

## One place AI got it wrong

No product AI output has been tested yet, so there is no observed product mistake to report. During implementation, document a real failure, the correction and the check that confirmed it. Do not present a hypothetical example as a completed fix.

## Improvements with more time

Possible additions after the required workflow works: project grouping, editing saved notes, task export, and hosted access with appropriate persistent storage and user isolation. These are deferred ideas, not implemented features.
