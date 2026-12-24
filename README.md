# Innoverse AI Organiser

A planned personal organiser that turns messy notes into a short summary and action items, then brings tasks from all notes into one place. It is intended to help someone move from scattered meeting, study or project notes to a clear view of what needs doing.

**Status: planning only.** This repository contains requirements and a build plan. Application code, dependencies, sample datasets and tests have not been created. There is no running app or live demo yet.

**Technology decisions are deferred.** The language, framework, database, AI provider and model will be chosen later. The recommendations below describe how to build the product without committing to a stack.

## Project brief

This project is being prepared for The Innoverse's Junior Developer application. The [official brief](https://drive.google.com/file/d/19c9WmmrszBCQUftDWaZ2lfkShlERLypU/view) appears on page 3, with assessment criteria on page 4. The submission deadline is Friday 8 January 2027.

The brief recommends six to eight hours of work. The initial goal is a small, reliable app that is useful in a real personal workflow and straightforward to explain in a project walkthrough.

## Required product behaviour

| Requirement | What the finished app must demonstrate |
| --- | --- |
| Accept messy text | A user can paste meeting notes, a voice-note transcript or other informal notes. Recording or transcribing audio is not required. |
| Summarise with AI | Return a short summary that reflects the supplied text. |
| Extract action items | Identify actions, with owners and due dates when the text supplies them. Missing information should remain unknown. |
| Organise across notes | Keep tasks from multiple notes together and show what is due, completed and important. |
| Run successfully | Provide either a live link or clear, verified local setup instructions. |

## Required submission material

- A public GitHub repository containing the finished code.
- At least three different note samples included in the repository and tested with the app.
- A README explaining how to run the app, decisions and reasons, how AI helped during development, one real AI mistake and its correction, and improvements with more time.
- API keys and other secrets kept out of the repository.
- Optionally, a demo video of up to three minutes.

The recruitment email asks for the application form to be submitted again by **8 January 2027**, using the same email address as before. Have the CV PDF, GitHub profile and completed project link ready. Application submission is a later step; the current work is documentation and repository preparation.

Detailed supporting documents:

- [Requirements and acceptance checks](docs/REQUIREMENTS.md)
- [Build plan, architecture and effort estimate](docs/BUILD_PLAN.md)

## Recommended MVP

Before implementation, choose one genuine personal use case, such as organising study notes or project meetings. Use it to guide the interface and examples rather than adding unrelated features.

1. Paste a note and confirm the date it was written or recorded.
2. Generate a short summary and action items.
3. Review and correct the draft before saving. Keep missing owners or dates empty; flag ambiguous wording.
4. Save the original note, summary and related tasks together.
5. Review All tasks, mark work done or reopen it, and open the source note when needed.
6. Use a small Today view for overdue, due-today and manually pinned open tasks. Keep undated work visible in All tasks.

Today is the proposed creative feature. It gives the app a useful organising behaviour while keeping the scope manageable. Manual pinning lets the user express importance without relying on unsupported AI guesses.

## Recommended way to build

Keep the architecture small: an interface for notes and tasks, a server-side extraction and validation layer, and persistent storage. A few small modules should be sufficient; a separate frontend service, background workers and agent frameworks are unnecessary for the initial scope.

- Build one complete path first: paste a note, extract, review, save and find the task again after restarting.
- Request structured model output, then validate its fields and check them against the source. A correctly shaped response can still contain wrong information.
- Retain supporting text for each action. Keep original date wording and use the confirmed note date to interpret clear relative deadlines. Leave ambiguous dates unresolved for review.
- Save a note and its actions in one transaction. Guard against duplicate saves and preserve the input when a model request fails.
- Keep model calls on the server and keys in local secret configuration. Saving, listing and completing existing tasks should not require another AI call.
- Use durable storage for notes and tasks; temporary interface state alone is insufficient.
- Deliver verified local instructions first. Add hosting only if the required workflow is complete and the storage/user-access approach is suitable.

### Technology selection later

| Decision | Selection criteria |
| --- | --- |
| Language and interface | Prefer tools the developer can understand, debug and explain, with a simple route to a working interface. |
| Database | Persistent notes and tasks, related records, reliable saves and easy local setup. |
| AI provider and model | Affordable access, structured output, acceptable results on all three samples and clear failure handling. Free options are allowed. |
| Validation and testing tools | Clear field/date validation and focused tests for the difficult behaviour. |
| Delivery | Reproducible local execution; hosting is optional under the brief. |

Select specific tools before implementation starts, verify their current documentation and access requirements, and record the reasons and tested versions here. No choice has been made yet.

## Build sequence and estimate

| Step | Budget | Outcome |
| --- | --- | --- |
| 1. Choose tools and set up | 0.5 h | Agree the stack, verify model access, protect secrets and confirm a minimal local launch. |
| 2. Extract and validate | 1.5 h | Produce summaries and actions; handle missing information, dates and model errors. |
| 3. Add persistent storage | 1 h | Save notes and tasks together; verify restart persistence and duplicate-save protection. |
| 4. Complete the main workflow | 1.5 h | Note entry, editable review, save, task list, source viewing and done/reopen controls. |
| 5. Add the Today view | 1 h | Show overdue, due-today and pinned open tasks, plus a separate completed view. |
| 6. Test and correct | 1 h | Run all three note samples, check expected results and fix failures. |
| 7. Prepare the handover | 1 h | Verify clean setup, finish the README, check public access and prepare a project walkthrough. |

Estimated build effort: **7.5 hours**, to be updated with actual time. Aim to finish by 6 January 2027 to leave a buffer before submission. If time is tight, defer extra features and visual polish while preserving the required workflow and evidence.

## Evidence for the assessment

The brief assesses problem solving, creativity, use of AI, communication and working software. The strongest presentation is evidence of those qualities in the finished app.

| Criterion | Evidence to prepare |
| --- | --- |
| Problem solving | Show how missing owners, unclear dates, failed model calls and repeated saves are handled. Explain the tradeoffs. |
| Creativity | Demonstrate the Today view in the chosen personal use case and explain why it helps. |
| Use of AI | Show a real extraction, how it was checked, and one actual AI error followed by a correction and verification. |
| Communication | Provide accurate setup steps, concise decision explanations, sample outcomes and known limitations. |
| Working software | Run from a fresh environment and demonstrate tasks surviving restart and completion changes. |

For the project walkthrough, be ready to explain the note-to-task flow, data storage, extraction instructions, date rules, AI limitations and the checks performed. Keep commits understandable and ensure the developer can explain the code they submit, including AI-assisted work. Use the optional short video only after the app and documentation are ready.

## How to run

The app is not implemented, so there are no executable setup steps yet. During the build, replace this section with verified prerequisites, dependency installation, any local API-key configuration, launch instructions, sample loading and test commands. Record the exact model tested and any access the reviewer needs. Never include credentials in the repository.

## Testing and samples

Testing has not started. Create synthetic samples and define expected actions before checking model output.

| Sample | Expected coverage |
| --- | --- |
| Meeting notes | Explicit owners, calendar deadlines and multiple actions. |
| Messy voice-note transcript | Filler, clear relative dates and a fixed note date for interpretation. |
| Informal project notes | Missing owners, missing deadlines and ambiguous commitments. |

Also check empty input, notes with no actions, invalid dates, model failure, duplicate saves and persistence of task status. Commit samples with expected and observed results, rather than claiming tests that were not run. See the [coverage plan](docs/REQUIREMENTS.md#planned-sample-coverage).

## How AI has been used

At this planning stage, ChatGPT/Codex helped review the brief, organise requirements, propose the architecture and prepare the repository. No application code has been generated or implemented. During the build, record which implementation tasks AI helped with and how its output was checked.

## One place AI got it wrong

No product AI output has been tested yet, so there is no observed product mistake to report. During implementation, document a real failure, the correction and the check that confirmed it. Do not present a hypothetical example as a completed fix.

## Improvements with more time

Possible additions after the required workflow works: project grouping, editing saved notes, task export, and hosted access with appropriate persistent storage and user isolation. These are deferred ideas, not implemented features.
