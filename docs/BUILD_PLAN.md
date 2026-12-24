# Build plan

Status: proposed on 24 December 2026. Implementation has not started. The current repository setup contains Markdown documents only.

## Goal and boundaries

Build a small single-user organiser that meets the [requirements](REQUIREMENTS.md) and can be explained in a project walkthrough. Aim for 7.5 hours of implementation, testing and submission documentation. Planning and repository setup are preparatory work; record actual time honestly rather than treating this estimate as time already spent.

Local execution is the initial release route. A live deployment and the optional demo video are stretch work. Aim to finish by 6 January 2027, leaving a buffer before the 8 January deadline.

## Proposed stack

| Part | Recommendation | Reason |
| --- | --- | --- |
| Language | Python 3.13 | Already available locally; one language for UI, model calls and storage. |
| Interface | Streamlit | Forms and task views with limited interface work; see [installation guidance](https://docs.streamlit.io/get-started/installation/command-line). |
| Storage | SQLite through Python's sqlite3 module | Persistent local data without a separate database service; see [official documentation](https://docs.python.org/3.13/library/sqlite3.html). |
| AI | Google Gemini API through its official Python SDK | Select an available free-tier model with [structured output support](https://ai.google.dev/gemini-api/docs/structured-output) during setup. |
| Validation | Pydantic | Validate response fields and dates before displaying or saving them; see [model validation documentation](https://docs.pydantic.dev/latest/concepts/models/). |
| Verification | Focused Python tests and manual app checks | Check extraction rules, storage and user-visible behaviour. |

The framework and model are design choices, not employer requirements. Check the selected account's [model rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) before committing to a model. Record its tested identifier and dependency versions during implementation. Do not enable paid usage as part of this setup.

## Workflow and responsibilities

1. The user pastes text, optionally titles it and confirms the note date. Show which date anchors relative phrases.
2. A server-side model request treats the note as data and requests a short summary, action items and supporting source excerpts. The model has no tools and cannot execute instructions embedded in notes.
3. Validate the response shape, calendar dates and presence of supporting excerpts in the source. Schema validity does not establish factual accuracy; compare extracted fields with the text and present uncertainty for review.
4. Display an editable draft. Unknown owner or due date stays empty. Resolve clear relative dates against the confirmed note date; ambiguous phrases remain undated until clarified.
5. Save the reviewed note and its actions in one database transaction. Generate record IDs in the application, and guard the draft against repeated saves. Model failure never saves partial records.
6. Query the database for task views. Use UI session state only for temporary drafts; durable notes and task status belong in SQLite. Streamlit documents session state as [state for a user session](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state).

Model calls happen only when requested. Task lists, pinning and completion changes work with saved data without additional model calls. If a request times out or fails validation, retain the input and allow the user to retry.

## Minimal data design

| Record | Planned fields |
| --- | --- |
| Note | ID, title, original text, confirmed note date, summary, creation timestamp. |
| Action item | ID, source note ID, action text, optional owner, optional due date, original date wording, supporting excerpt, needs-review flag, open/done status, manual pin, creation timestamp, optional completion timestamp. |

Keep due dates as calendar dates and use Africa/Johannesburg for the current-day boundary. Initially leave owner and due date empty when absent or unclear. Pinning is a user decision, rather than an importance claim invented by the model.

Persist the reviewed draft. Keep a synthetic before/after example when a correction is useful for the required AI mistake write-up. Do not commit personal notes or the local database.

## Implementation sequence

These tasks are future work. No app scaffolding or source files are part of the current commit.

| Step | Budget | Deliverable and completion check |
| --- | --- | --- |
| 1. Set up the app | 0.5 h | Create a virtual environment, dependency list, secret exclusions and placeholder configuration example. Confirm a minimal local launch and available model access. |
| 2. Extract and validate | 1.5 h | Implement one model-call path and response validation. Verify explicit, missing and relative date cases; preserve input on failure. |
| 3. Persist notes and tasks | 1 h | Create the two related tables and transactional save. Confirm restart persistence and duplicate-save protection. |
| 4. Build the core interface | 1.5 h | Add note entry, editable preview, save, All tasks, source-note viewing and persisted done/reopen controls. |
| 5. Add the Today view | 1 h | Combine overdue, due-today and pinned open tasks without duplicates. Include pin controls and a separate Done view. |
| 6. Verify the product | 1 h | Commit three synthetic note samples and expected results; run real model checks plus focused storage/date/error tests. Record actual results and fix failures. |
| 7. Finish documentation | 1 h | Verify setup from a fresh environment, finish README explanations and the real AI error example, inspect tracked files/history for secrets, and check public repository access. |

Total planned effort: **7.5 hours**. If time runs short, remove optional polish and hosting work; retain the required workflow, three samples and clear local instructions.

Keep interface, extraction/validation and persistence responsibilities separate with a few small modules. Add a samples directory and a small focused test suite during implementation. Avoid introducing a separate frontend service or background worker for this scope.

## Verification and release gate

- Compare all three real model runs against manually defined expected actions, owners and dates. Check accuracy rather than identical summary wording.
- Test fixed-date relative deadlines, unknown values, invalid dates and notes with no actions. An empty action list is valid.
- Confirm two notes appear in one task list, survive restart, retain source links and preserve done/reopen and pin changes.
- Check empty input, API failure, malformed output, duplicate save and transaction rollback without making live API calls for every automated test.
- Follow the finished README from a fresh environment with the documented model. State the key requirement and known limitations clearly.
- Add ignore rules before creating local secrets or data; inspect the tracked files and history before pushing implementation.
- Fill every required README topic with observed work. Include one actual AI mistake and its verified correction, rather than a made-up anecdote.
- Submit the completed public repository through the supplied application form using the previous application email. This plan does not submit the form or contact recruitment.

An unauthenticated hosted version with one shared database is outside the initial design. If hosting is added, first decide how to preserve data and isolate users; do not assume local SQLite files provide those properties on a hosting service.
