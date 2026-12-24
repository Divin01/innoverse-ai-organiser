# Requirements

Status: planning only, prepared on 24 December 2026. Nothing below is implemented yet. Language, framework, storage technology and AI model will be decided later; the requirements do not depend on a specific stack.

## Source and deadline

The source is The Innoverse's [Junior Developer job specification](https://drive.google.com/file/d/19c9WmmrszBCQUftDWaZ2lfkShlERLypU/view), section 6 on page 3, with assessment criteria on page 4.

The supplied recruitment email asks for a new application by **Friday 8 January 2027**, using the same email address as the previous application. It does not specify a closing time. The application requires a CV PDF, GitHub profile link and completed project link. Resubmitting the application is a later step, outside the current repository setup.

## Required by the brief

| ID | Requirement | Evidence needed before submission |
| --- | --- | --- |
| R1 | Accept pasted messy notes, including meeting notes and voice-note transcripts. | A reviewer can paste text and process it. Audio recording or transcription is not required. |
| R2 | Use AI to produce a short summary and action items. Include owners and due dates when the notes provide them. | Real model output is checked against the source notes, including missing information. |
| R3 | Keep action items from multiple notes together, showing deadlines, completion and importance. | Tasks from different saved notes appear in one organiser with clear status and priority. |
| R4 | Deliver running software through a live link or clear local setup instructions. | Another person can follow the README and run the finished app. |
| R5 | Test at least three different note sets and include the samples in the repository. | Committed samples plus recorded outcomes from actual runs. |
| R6 | Keep keys and other secrets out of the repository. | Inspect tracked files and commit history before submission. |
| R7 | Submit a public GitHub repository containing the completed code. | Public repository link works without signing in. |
| R8 | Explain setup, decisions, AI assistance, one actual AI mistake and its correction, and future improvements in the README. | Each topic reflects what happened during implementation. |

Any language, framework and AI model are allowed. Free options are acceptable. The suggested effort is six to eight hours. A demo video of up to three minutes is optional.

## Proposed product scope

These are our design choices, rather than additional requirements from the employer.

| ID | Proposed behaviour | Acceptance check |
| --- | --- | --- |
| P1 | Add a note with text and a visible note date; review the summary and editable tasks before saving. | Corrections survive saving; processing alone does not create tasks. |
| P2 | Store original notes, summaries and related tasks persistently. | Save two notes, restart the app and recover both sets of tasks and their source notes. |
| P3 | Offer a Today view alongside All tasks and Done. Today includes overdue, due-today and manually pinned open tasks. All tasks includes undated work. | No task is lost because its due date is missing. Completed tasks leave the open views. |
| P4 | Let the user pin important tasks, mark tasks done and reopen them. | Importance and completion survive a restart. |
| P5 | Keep missing owners and dates empty; display them as Unassigned and No due date. | The model does not manufacture names or deadlines. |
| P6 | Use a confirmed note date for clear relative dates; flag ambiguous wording for review. | A historical note saying tomorrow is interpreted from its note date, not the processing date. |
| P7 | Preserve the user's input when the model fails. Prevent duplicate saves from repeated clicks or UI reruns. | Timeout, invalid output and repeated-save checks do not lose text or create partial/duplicate records. |

The proposed initial app is a single-user organiser run locally. Use Africa/Johannesburg for the Today boundary and date-only deadlines. A summary with zero actions is a valid result. Before implementation, choose a real personal workflow to guide the examples and interface.

## Planned sample coverage

| Sample to create during the build | What to check |
| --- | --- |
| Meeting notes with explicit names and calendar dates | Correct summary, action count, owners and dates. |
| Messy voice-note transcript with a fixed note date and clear relative deadlines | Correct relative dates; filler and discussion do not become extra tasks. |
| Informal project notes with missing owners, missing dates and ambiguous commitments | Unknown values stay empty; uncertainty is visible; nothing is invented. |

Also check empty input, a note with no actions, an invalid calendar date, model failure, task persistence and completion changes. Use synthetic notes rather than private correspondence. Expected outcomes and observed results are still to be written and tested.

## Scope limits and assessment

Audio capture, accounts, team collaboration, calendar integrations, reminders, document upload and chat over past notes are deferred. They are not needed to meet the brief. Local execution is the initial delivery route; hosting can follow if time remains.

The reviewer assesses problem solving, useful creativity, checked use of AI, clear and honest communication, and working software. The proposed Today view supplies a small creative feature while leaving time for reliable extraction and persistence.

Prepare evidence against each criterion and practise explaining the actual implementation and tradeoffs. See the [README assessment table](../README.md#evidence-for-the-assessment). Decisions, tests and AI-error examples should describe observed work; do not invent achievements or claim incomplete features.
