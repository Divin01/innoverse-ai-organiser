# Mira build plan

The workflow follows one note from capture to a saved, verifiable set of actions. The [README](../README.md) covers setup, live results and limitations.

## Implementation

| Step | Approach | Verification |
| --- | --- | --- |
| Capture a note | Next.js composer, text file import, sample notes and a visible reference date | Empty input stays in the editor. Historical notes use the selected day. |
| Analyse | A private FastAPI service streams a structured Gemini response. The full-screen view reports actual stages and supports cancellation. | Three live samples checked through the same Next.js route used by the app. |
| Validate | Check shape, field limits, quotations and explicit timing. Retry invalid structure or evidence once. | Unit tests for unsupported owners, ambiguous dates, bad excerpts, invalid JSON, timeout and zero actions. |
| Review | Edit the title, summary and action items, select a project and flag important work. | Browser checks at phone, landscape, tablet and desktop widths. |
| Save | Write the note and all linked actions in one workspace update. Keep a local copy. Offer an optional encrypted Firestore backup. | Browser reload, emulator restore, conflict and isolation tests. Live Firestore requires a server identity. |
| Find the work | Today, My tasks, Calendar, projects, source links and search share the same records. | Edited titles, dates and links verified after save and reload. |

## Evidence for the assessment

| Criterion | Demonstration |
| --- | --- |
| Problem solving | Show an undated action, a clear relative deadline and a cancelled request that preserves the original text. |
| Creativity | Flag an important undated task and show how it appears in Today. |
| Use of AI | Compare a live extraction with the original text and explain the missed commands and correction in the README. |
| Communication | Walk through the source quotations, validation, privacy boundaries and limitations. |
| Working software | Start from a fresh checkout. Save two samples and reopen their source notes after reload. |

## Before sharing a hosted link

Keep the Python service private. Use HTTPS, gateway quotas, spending controls and a dedicated Firestore identity. Confirm direct client access is denied, verify writes and recovery against the configured database, and choose how long to retain abandoned backups. Repeat the live sample checks after changing the model or prompt.

The brief also accepts local setup instructions. See the [submission requirements](REQUIREMENTS.md).
