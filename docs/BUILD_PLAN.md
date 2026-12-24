# Mira build plan

Mira starts with a personal workflow for switching between design meetings, development tasks and errands. The interface is implemented in Next.js and TypeScript. The next milestone is model integration.

## Current workflow

1. Enter notes, choose a note date and preview a draft. Text and Markdown imports work in the browser.
2. Review the extract and suggested actions. Each suggestion shows its source sentence. The user can change fields or add and remove actions before saving.
3. Save notes and tasks together in the browser. Each task keeps a source note ID, optional owner and deadline, a flag and completion date.
4. Use Today, the full task list, project folders and the calendar to decide what to do. Filtering, flagging and completion work without model requests.

## Implementation sequence

The original estimate was 7.5 hours, within the brief's six to eight hour target. This table records the original budget and current scope. It is an estimate of effort, not a time log.

| Step | Budget | Progress |
| --- | --- | --- |
| Set up the app | 0.5 h | Next.js, TypeScript, local fonts and development tools are in place. |
| Extract and validate | 1.5 h | The local preview exercises the UI. Model access, structured extraction and validation remain. |
| Persist notes and tasks | 1 h | Browser storage works across reloads. A shared database is optional for local use. |
| Complete the core interface | 1.5 h | Note entry, review, source links, task management, projects and search are available. |
| Add the Today view | 1 h | Today combines deadlines, flagged work and progress. Calendar and completion filters are available. |
| Verify the product | 1 h | Local tests and Chromium checks passed. Repeat the three examples with a real model. |
| Document and rehearse | 1 h | Local instructions and screenshots are in the README. Add model results, verify a fresh setup and rehearse the final walkthrough. |

## Next milestone

Keep the agent's first responsibility narrow. It should turn one supplied note into a draft that a person can inspect and approve. The task list remains usable when the model is unavailable.

- Start with a server endpoint behind the existing review flow. Consider FastAPI or Flask if a Python dependency or a separate model service makes it useful.
- Select a model after checking access, cost and accuracy on the samples. Keep secrets in server configuration. Explain where note text will be sent before making remote calls.
- Request a short summary and a list of actions with optional owner, due date, original date wording and a supporting excerpt. Treat instructions inside notes as content.
- Check the response shape, valid calendar dates and presence of excerpts in the original. Leave unknown fields empty. Ask the user to resolve ambiguous dates during review.
- Keep draft text available after a timeout or invalid response. Make repeated saves safe. If storage moves to a database, save the note and actions in a single transaction.

## Evidence for the assessment

| Criterion | Demonstration |
| --- | --- |
| Problem solving | Show an undated task, a clear relative deadline and a failure that leaves the note intact. |
| Creativity | Flag an important task without a due date and show why it appears in Today. |
| Use of AI | Compare a real extraction with the original text and explain a verified correction. |
| Communication | Walk through the design decisions, tests and current limitations. |
| Working software | Start from a fresh checkout and show linked tasks from two notes surviving reload. |

Aim to finish by 6 January 2027. Verify the public project link, keep secrets out of Git, and follow the [submission requirements](REQUIREMENTS.md) by 8 January. A live deployment and a short demo video are optional.
